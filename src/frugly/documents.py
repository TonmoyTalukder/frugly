"""PDF and Word files, images and videos: only those that someone added with `frugly graph --add`.

An agent that opens a PDF or an image pays for all of it, each time. So frugly reads an added file once and keeps its
text in `.frugly/text`, one Markdown file for each, with a heading for each page, chapter or minute. An answer names
the lines of one section, and the agent opens only those.

Word files and subtitles need nothing but Python. For the others frugly uses a program when it is installed:
pdftotext, tesseract, ffmpeg, whisper. It installs none of them. Without one, the agent looks at the file once and
gives a description with `--text`.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .findings import folder_for
from .graph import SKIPPED, stem, subwords

KINDS = {end: kind for kind, ends in {
    "pdf": "pdf", "word": "docx docm", "image": "png jpg jpeg gif webp bmp tif tiff svg",
    "video": "mp4 m4v mov mkv webm avi",
}.items() for end in (f".{e}" for e in ends.split())}
OLD_WORD = "save it as .docx first"
MOST_XML = 60_000_000    # characters of one part of a Word file, unpacked
MOST_TEXT = 3_000_000    # characters that are kept from one file
MOST_READ = 6_000_000    # characters of all added files that one question reads
SLOW = ("image", "video")  # read again only when someone asks
PAGES = 200              # of a scanned PDF
MINUTES = 2              # of a video, in one section

_HEAD = re.compile(r"<!-- frugly: (\w+) (\d+) (\d+) -->")
_TITLE = re.compile(r"^#{2,5} (.+)$")
_APART = re.compile(r"[\s!-/:-@\[-`{-~\u0964\u0965\u2010-\u2027\u3000-\u303f]+")
_CUE = re.compile(r"(?:(\d+):)?(\d\d):(\d\d)[.,]\d+\s*-->")
DESCRIBED = "What it shows"
IDEA = "Idea: "          # a section that a model wrote about one idea in the file
OLDER = " (from before the file changed)"
RELATIONS = ("needs", "explains", "replaces", "contradicts", "part of", "same as")
_RELATION = re.compile(rf"^(?:[-*]\s*)?({'|'.join((*RELATIONS, 'code'))})\s*:\s*(.+)$", re.I)


class Unreadable(Exception):
    """The file cannot be read here. The text says what to do."""


def kind_of(path: str | Path) -> str:
    return KINDS.get(os.path.splitext(str(path))[1].lower(), "")


def folder(root: Path) -> Path:
    return folder_for(root) / "text"


def text_file(root: Path, rel: str) -> Path:
    return folder(root) / f"{rel}.md"


def _run(command: list[str], seconds: int) -> str:
    try:
        out = subprocess.run(command, capture_output=True, timeout=seconds, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Unreadable(f"{command[0]} took longer than {seconds // 60} minutes") from None
    except OSError as exc:
        raise Unreadable(f"{command[0]} did not start: {exc.strerror}") from None
    if out.returncode:
        lines = out.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Unreadable(f"{command[0]} failed: {lines[-1][:200] if lines else out.returncode}")
    return out.stdout.decode("utf-8", "replace")


# --- reading ----------------------------------------------------------------------------------
# Each reader returns sections: (level of the heading, title, text).

def _first(text: str) -> str:
    return next((" ".join(line.split())[:80] for line in text.splitlines() if re.search(r"\w{2}", line)), "")


def _titled(name: str, text: str) -> str:
    first = _first(text)
    return f"{name}: {first}" if first else name


def _pdf(path: Path) -> list[tuple]:
    if shutil.which("pdftotext"):
        pages = _run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"], 180).split("\f")
    else:
        try:
            from pypdf import PdfReader
        except ImportError:
            raise Unreadable("reading a PDF needs pdftotext. Install the package poppler-utils, or poppler with "
                             "Homebrew") from None
        try:
            pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
        except Exception as exc:  # it has many errors of its own
            raise Unreadable(f"pypdf failed: {type(exc).__name__}") from None
    if sum(len(p.strip()) for p in pages) < 20:
        pages = _scanned(path)
    return [(2, _titled(f"Page {i}", page), page) for i, page in enumerate(pages, 1) if page.strip()]


def _scanned(path: Path) -> list[str]:
    if not (shutil.which("pdftoppm") and shutil.which("tesseract")):
        raise Unreadable("it is a scan without text. Reading it needs pdftoppm and tesseract")
    with tempfile.TemporaryDirectory(prefix="frugly-") as temp:
        _run(["pdftoppm", "-r", "200", "-gray", "-png", "-l", str(PAGES), str(path), f"{temp}/p"], 900)
        return [_run(["tesseract", str(page), "stdout"], 180) for page in sorted(Path(temp).glob("p*.png"))]


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _word(path: Path) -> list[tuple]:
    import zipfile
    from xml.etree import ElementTree

    def part(name: str):
        if name not in names:
            return None
        if file.getinfo(name).file_size > MOST_XML:
            raise Unreadable("it is too large")
        data = file.read(name)
        if b"<!DOCTYPE" in data[:2000]:  # Word writes none, and one can blow up the reader
            raise Unreadable("it is not a file from Word")
        return ElementTree.fromstring(data)

    try:
        with zipfile.ZipFile(path) as file:
            names = set(file.namelist())
            body, styles = part("word/document.xml"), part("word/styles.xml")
    except (zipfile.BadZipFile, ElementTree.ParseError, OSError, RuntimeError, NotImplementedError):
        raise Unreadable("it is damaged, or has a password") from None
    if body is None:
        raise Unreadable("it holds no Word document")
    levels = {}
    for style in styles.iter(f"{_W}style") if styles is not None else ():
        outline, name = style.find(f"{_W}pPr/{_W}outlineLvl"), style.find(f"{_W}name")
        title = (name.get(f"{_W}val") or "").lower() if name is not None else ""
        number = re.fullmatch(r"heading (\d)", title)
        if title == "title" or number or outline is not None:
            level = int(number[1]) if number else 1 if title == "title" else int(outline.get(f"{_W}val") or 9) + 1
            if level < 10:
                levels[style.get(f"{_W}styleId")] = level

    def text_of(node) -> str:
        out = []
        for item in node.iter():
            if item.tag == f"{_W}t":
                out.append(item.text or "")
            elif item.tag in (f"{_W}tab", f"{_W}br"):
                out.append(" ")
        return "".join(out).strip()

    sections, count = [[2, "Start", []]], 0

    def walk(node) -> None:
        nonlocal count
        for item in node:
            if item.tag == f"{_W}p":
                text, style = text_of(item), item.find(f"{_W}pPr/{_W}pStyle")
                level = levels.get(style.get(f"{_W}val")) if style is not None else None
                if text and level:
                    sections.append([min(level, 4) + 1, " ".join(text.split())[:120], []])
                    count = 0
                elif text:
                    count += 1
                    if count > 60:  # a long text without headings
                        sections.append([sections[-1][0], _first(text), []])
                        count = 1
                    sections[-1][2].append(text)
            elif item.tag == f"{_W}tbl":
                for row in item.iter(f"{_W}tr"):
                    sections[-1][2].append(" | ".join(text_of(cell) for cell in row.findall(f"{_W}tc")))
            elif item.tag in (f"{_W}sdt", f"{_W}sdtContent", f"{_W}ins"):  # a table of contents, a tracked change
                walk(item)

    walk(body.find(f"{_W}body") if body.find(f"{_W}body") is not None else body)
    return [(level, title, "\n\n".join(text)) for level, title, text in sections if text or title != "Start"]


def _image(path: Path) -> list[tuple]:
    if path.suffix.lower() == ".svg":
        text = re.sub(r"(?s)<(style|script)\b.*?</\1>|<!--.*?-->", "", path.read_text("utf-8", "replace"))
        import html
        words = [html.unescape(re.sub(r"<[^>]+>", " ", t)).strip()
                 for t in re.findall(r"(?s)<(?:text|title|desc)\b[^>]*>(.*?)</(?:text|title|desc)>", text)]
        if not any(words):
            raise Unreadable("it holds no text")
        return [(2, "Text in the image", "\n".join(" ".join(w.split()) for w in words if w))]
    if not shutil.which("tesseract"):
        raise Unreadable("reading the text in an image needs tesseract")
    text = _run(["tesseract", str(path), "stdout"], 180)
    if len(re.findall(r"\w", text)) < 3:
        raise Unreadable("tesseract found no text in it")
    return [(2, "Text in the image", text)]


def _cues(text: str) -> list[tuple]:
    """Subtitles, two minutes in one section."""
    parts: dict[int, list[str]] = {}
    at = None
    for line in text.replace("\r", "").splitlines():
        cue = _CUE.search(line)
        if cue:
            at = (int(cue[1] or 0) * 60 + int(cue[2])) // MINUTES
            continue
        line = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", line).strip()
        if at is None or not line or line.isdigit():
            continue
        said = parts.setdefault(at, [])
        if not said or said[-1] != line:  # automatic subtitles repeat the line before
            said.append(line)
    return [(2, _titled(f"{at * MINUTES // 60:02}:{at * MINUTES % 60:02}:00", said[0]), "\n".join(said))
            for at, said in sorted(parts.items())]


def _video(path: Path) -> list[tuple]:
    for near in sorted(path.parent.glob("*")):  # talk.srt, talk.en.vtt
        if near.suffix.lower() in (".srt", ".vtt") and near.name.startswith(f"{path.stem}."):
            sections = _cues(near.read_text("utf-8", "replace"))
            if sections:
                return sections
    if shutil.which("ffmpeg"):
        try:
            sections = _cues(_run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:s:0", "-f", "srt",
                                   "-"], 600))
        except Unreadable:  # it has no subtitles inside
            sections = []
        if sections:
            return sections
        if shutil.which("whisper"):
            with tempfile.TemporaryDirectory(prefix="frugly-") as temp:
                _run(["whisper", str(path), "--output_format", "srt", "--output_dir", temp], 4 * 3600)
                sections = [s for file in Path(temp).glob("*.srt") for s in _cues(file.read_text("utf-8", "replace"))]
            if sections:
                return sections
            raise Unreadable("whisper heard no words in it")
    raise Unreadable(f"it has no subtitles. Put {path.stem}.srt or {path.stem}.vtt next to it, or install ffmpeg and "
                     "whisper")


_READERS = {"pdf": _pdf, "word": _word, "image": _image, "video": _video}


# --- the kept text ------------------------------------------------------------------------------

def _write(root: Path, rel: str, sections: list[tuple]) -> None:
    from .config import ConfigError

    info = os.stat(root / rel)
    lines = [f"# {rel}", f"<!-- frugly: {kind_of(rel)} {info.st_size} {info.st_mtime_ns} -->"]
    size = 0
    for level, title, text in sections:
        text = re.sub(r"[^\S\n]+", " ", text.replace("\x00", "")).strip()
        size += len(text)
        if size > MOST_TEXT:
            lines += ["", "The rest was left out, because the file is very long."]
            break
        lines += ["", f"{'#' * level} {title}", ""]
        blank = False
        for line in text.splitlines():
            line = line.strip()
            if line or not blank:
                lines.append(f" {line}" if line.startswith("#") else line)  # not a heading of ours
            blank = not line
    home, path = folder(root), text_file(root, rel)
    for part in (home.parent, home, *reversed(path.relative_to(home).parents), path):
        if (home / part).is_symlink():
            raise ConfigError(f"{home / part} is a link. frugly does not write through it")
    path.parent.mkdir(parents=True, exist_ok=True)
    ignore = home.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _state(root: Path, rel: str) -> str:
    """`new`, `same`, `changed` or `gone`."""
    try:
        with open(text_file(root, rel), encoding="utf-8", errors="replace") as fh:
            head = _HEAD.search(fh.readline() + fh.readline())
    except OSError:
        return "new"
    try:
        info = os.stat(root / rel)
    except OSError:
        return "gone"
    return "same" if head and (int(head[2]), int(head[3])) == (info.st_size, info.st_mtime_ns) else "changed"


def added(root: Path) -> list[str]:
    """The files that someone added, by their path in the project."""
    home = folder(root)
    if not home.is_dir() or home.is_symlink():
        return []
    return sorted(str(p.relative_to(home))[:-3].replace(os.sep, "/") for p in home.rglob("*.md")
                  if p.is_file() and not p.is_symlink())


def sections_of(root: Path, rel: str) -> list[tuple]:
    """(title, first line, last line, text) of each section that is kept from this file."""
    try:
        lines = text_file(root, rel).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    starts = [(i, m[1]) for i, line in enumerate(lines) if (m := _TITLE.match(line))]
    found = []
    for n, (i, title) in enumerate(starts):
        last = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        while last > i + 1 and not lines[last - 1].strip():
            last -= 1
        found.append((title, i + 1, last, "\n".join(lines[i + 1:last]).strip()))
    return found


def _described(root: Path, rel: str) -> list[tuple]:
    """What a model or a person wrote about the file. It stays when the file is read again."""
    old = OLDER if _state(root, rel) == "changed" else ""
    return [(2, title if title == DESCRIBED or title.endswith(OLDER) else title + old, text)
            for title, _, _, text in sections_of(root, rel) if title == DESCRIBED or title.startswith(IDEA)]


def add(root: Path, rel: str, text: str | None = None) -> int:
    """Read one file and keep its text. Returns the number of sections. A description from before stays."""
    if text is not None:
        others = [(2, t, body) for t, _, _, body in sections_of(root, rel) if t != DESCRIBED]
        sections = [(2, DESCRIBED, text), *others]
    else:
        described = _described(root, rel)
        try:
            sections = [*described, *_READERS[kind_of(rel)](root / rel)]
        except Unreadable:
            if not described or _state(root, rel) != "same":
                raise
            sections = described
        if not sections:
            raise Unreadable("it holds no text")
    _write(root, rel, sections)
    return len(sections)


# --- ideas, read by a model --------------------------------------------------------------------------

BRIEF = """\
Give this task to a subagent. A small model is enough for text; for a picture, take one that can see.

Read these files, and write down the ideas in them: rules, decisions, terms, parts of a system, and how they belong
together. Leave out what is only told in passing. Up to 12 ideas for each file; a small file has two or three.
{files}
For each file, run this once, with your ideas between the two lines with END:

{launcher} graph --ideas {first} --text - <<'END'
## Refund limit
A refund above 100 euro needs the approval of a manager. (page 3)
code: Orders.refund, MAX_REFUND
needs: Approval by a manager
## Approval by a manager
...
END

- The first line of an idea is its name, in a few words. Then one to three sentences that are true without the file,
  with the page or place in brackets.
- `code:` names what the idea is about in the code of this project. Find the names with: {launcher} graph "some words"
  Leave the line out when there is none. Never guess a name.
- The other lines link ideas by their names, with `;` between two: {relations}. An idea of another
  file counts too{known}.
- The command says which names it does not know. Correct them, and run it again: it replaces the ideas of that file.
Return one line for each file, and nothing else.
"""


def ideas_of(root: Path) -> list[dict]:
    """All ideas: the file, the name, the lines, the names in the code, and the links to other ideas."""
    return [_idea(rel, title[len(IDEA):], first, last, text) for rel in added(root)
            for title, first, last, text in sections_of(root, rel) if title.startswith(IDEA)]


def _idea(rel: str, name: str, first: int, last: int, text: str) -> dict:
    idea = {"path": rel, "name": name.removesuffix(OLDER), "line": first, "last": last, "code": [], "links": [],
            "text": []}
    for line in text.splitlines():
        found = _RELATION.match(line)
        if not found:
            idea["text"].append(line)
        elif found[1].lower() == "code":
            idea["code"] += [w for part in re.split(r"[,;]", found[2]) if (w := part.strip(" `()."))]
        else:
            idea["links"] += [(found[1].lower(), w) for part in found[2].split(";") if (w := part.strip(" `."))]
    return idea


def read_ideas(rel: str, text: str) -> list[dict]:
    parts = re.split(r"(?m)^#{1,5}[ \t]+(.+)$", text)
    return [_idea(rel, " ".join(name.split()).removeprefix(IDEA)[:100], 0, 0, body.strip())
            for name, body in zip(parts[1::2], parts[2::2], strict=True) if body.strip()]


def command_ideas(root: Path, given: list[str], text: str | None, launcher: str, knows) -> tuple[list[str], int]:
    """Without a text, the task for a subagent. With it, the ideas that the subagent found. `knows` says whether the
    code has a name."""
    rels, lines = chosen(root, given) if given else (added(root), [])
    if not rels:
        return lines or [f"No file was added yet. Name one: {launcher} graph --ideas docs/spec.pdf"], 1
    if text is None:
        shown = []
        for rel in rels[:20]:
            if _state(root, rel) != "same":
                try:
                    add(root, rel)
                except Unreadable:
                    pass  # the model looks at the file itself
            read = [s for s in sections_of(root, rel) if not s[0].startswith(IDEA)]
            whole = bool(read) and kind_of(rel) != "image"  # the text of a picture says little about it
            shown.append(f"- {rel}" + (f": its text is in {text_file(root, rel)}, so read that" if whole else ""))
        known = sorted({i["name"] for i in ideas_of(root) if i["path"] not in rels})[:40]
        if len(rels) > 20:
            lines.append(f"These are the first 20 of {len(rels)} files. Name the others after that.")
        return [*lines, BRIEF.format(files="\n".join(shown), launcher=launcher, first=rels[0],
                                     relations=", ".join(f"`{r}:`" for r in RELATIONS),
                                     known=f": {'; '.join(known)}" if known else "").rstrip()], 0
    if len(rels) != 1 or lines:
        return [*lines, "--text belongs to one file: name that file"], 2
    rel, ideas = rels[0], read_ideas(rels[0], text)
    if not ideas:
        return ["No idea found in the text. Each one starts with a line such as `## Refund limit`, and has a "
                "sentence."], 2
    names = {i["name"].lower() for i in [*ideas, *ideas_of(root)]}
    lost = []
    sections = []
    for idea in ideas:
        code = [c for c in idea["code"] if knows(c)]
        links = [(kind, to) for kind, to in idea["links"] if to.lower() in names]
        lost += [f"{idea['name']}: no `{c}` in the code" for c in idea["code"] if c not in code]
        lost += [f"{idea['name']}: no idea `{to}`" for kind, to in idea["links"] if (kind, to) not in links]
        body = ["\n".join(idea["text"]).strip()]
        if code:
            body.append("code: " + ", ".join(f"`{c}`" for c in code))
        body += [f"{kind}: " + "; ".join(t for k, t in links if k == kind) for kind in RELATIONS
                 if any(k == kind for k, _ in links)]
        sections.append((2, IDEA + idea["name"], "\n".join(body)))
    kept = [(2, title, body) for title, _, _, body in sections_of(root, rel) if not title.startswith(IDEA)]
    _write(root, rel, [*sections, *kept])
    count = sum(1 for i in ideas_of(root) if i["path"] == rel)
    lines = [f"{rel}: {count} {'idea' if count == 1 else 'ideas'} in {text_file(root, rel)}"]
    if lost:
        lines += ["Left out, because the name is not there:", *(f"  {text}" for text in lost[:30])]
    return lines, 0


def drop(root: Path, rel: str) -> bool:
    path = text_file(root, rel)
    try:
        path.unlink()
    except OSError:
        return False
    for parent in path.parents:
        if parent == folder(root).parent:
            break
        try:
            parent.rmdir()
        except OSError:
            break
    return True


def refresh(root: Path) -> list[str]:
    """Read changed PDF and Word files again, and forget those that are gone. Returns the images and videos that
    changed: those take long, or somebody described them."""
    old = []
    for rel in added(root):
        state = _state(root, rel)
        if state == "gone":
            drop(root, rel)
        elif state == "changed":
            try:
                if kind_of(rel) in SLOW:
                    raise Unreadable
                add(root, rel)
            except Unreadable:
                old.append(rel)
    return old


# --- asking ---------------------------------------------------------------------------------------

def place(root: Path, rel: str, first: int, last: int) -> str:
    path = text_file(root, rel)
    try:
        shown = path.relative_to(root)
    except ValueError:  # the main checkout, seen from a worktree
        shown = path
    return f"{shown}:{first}-{last}"


def _all(root: Path) -> list[tuple]:
    found, left = [], MOST_READ
    for rel in added(root):
        for title, first, last, text in sections_of(root, rel):
            left -= len(text)
            found.append((rel, title, first, last, text))
        if left < 0:
            break
    return found


def _root(word: str) -> str:
    """`rounded`, `rounding` and `rounds` as `round`: the question and the document can use another form."""
    word = stem(word)
    for ending in ("ing", "ed"):
        if word.endswith(ending) and len(word) - len(ending) > 3:
            word = word[:-len(ending)]
            return word[:-1] if word[-1] == word[-2] and word[-1] not in "ls" else word
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


def _stems(text: str) -> set[str]:
    # subwords() knows a-z only, and a document can be in any language
    return {_root(w) for w in subwords(text)} | {
        w.lower() for w in _APART.split(text) if len(w) > 2 and not w.isascii()}


_ASKING = re.compile(r"\b(?:why|what|when|where|which|who|how|are|is|was|were|does|did|do|can|the|and|for|from|with|"
                     r"that|this|there|have|has|should|must|will|would|our|your|its)\b", re.I)


def find(root: Path, words: list[str], most: int = 5, least: int = 1, share: float = 0.4) -> list[dict]:
    """The sections that hold most of these words. A word that is in few sections counts more."""
    text = " ".join(words)
    asked = {w for w in _stems(_ASKING.sub(" ", text)) or _stems(text) if len(w) > 2}
    parts = _all(root) if asked else []
    if not parts:
        return []
    held = [(asked & _stems(title), asked & _stems(f"{rel} {text}")) for rel, title, _, _, text in parts]
    count = {w: sum(w in a or w in b for a, b in held) for w in asked}
    weight = {w: math.log(len(parts) / n + 1) if n else math.log(len(parts) + 1) for w, n in count.items()}
    whole = sum(weight.values())
    ranked = sorted((-sum(weight[w] * (1.5 if w in a else 1) for w in a | b), i)
                    for i, (a, b) in enumerate(held)
                    if len(a | b) >= least and sum(weight[w] for w in a | b) >= share * whole)
    return [{"path": rel, "title": title, "at": place(root, rel, first, last)}
            for rel, title, first, last, _ in (parts[i] for _, i in ranked[:most])]


def mentions(root: Path, name: str, most: int = 5) -> list[dict]:
    """The sections that hold this name from the code."""
    last = re.split(r"\.|::|->|#", name.strip())[-1]
    word = re.compile(rf"(?<![\w$]){re.escape(last)}(?![\w$])")
    if len(last) < 4:
        return []
    return [{"path": rel, "title": title, "at": place(root, rel, first, end)}
            for rel, title, first, end, text in _all(root) if word.search(f"{title}\n{text}")][:most]


def line(row: dict) -> str:
    by = " (read by a model)" if row["title"].startswith(IDEA) else ""
    return f"{row['path']}, {row['title']}  {row['at']}{by}"


def mark(root: Path) -> str:
    """Another value when the kept texts changed, so that the graph links them again."""
    from hashlib import sha256
    return sha256(repr([(rel, info.st_size, info.st_mtime_ns) for rel in added(root)
                        for info in [text_file(root, rel).stat()]]).encode()).hexdigest()[:16]


# --- the command ------------------------------------------------------------------------------------

def chosen(root: Path, given: list[str]) -> tuple[list[str], list[str]]:
    """The files in these paths, and what is wrong with the others. A folder means all that fit in it."""
    rels, wrong = [], []
    base = root.resolve()
    for name in given:
        path = Path(os.path.abspath(os.path.expanduser(name)))
        try:
            rel = str(path.resolve().relative_to(base)).replace(os.sep, "/")
        except ValueError:
            wrong.append(f"{name}: it is outside this project. Copy it into the project first")
            continue
        if path.is_dir():
            for where, inner, files in os.walk(base / rel):
                inner[:] = sorted(d for d in inner if d not in SKIPPED and not d.startswith("."))
                rels += [os.path.relpath(os.path.join(where, f), base).replace(os.sep, "/")
                         for f in sorted(files) if kind_of(f) and not os.path.islink(os.path.join(where, f))]
        elif not path.is_file():
            wrong.append(f"{name}: there is no such file")
        elif not kind_of(rel):
            end = path.suffix.lower()
            why = OLD_WORD if end == ".doc" else "the graph reads it already" if end in (".md", ".mdx") else \
                "frugly reads PDF, Word (.docx), images and videos"
            wrong.append(f"{name}: {why}")
        else:
            rels.append(rel)
    return list(dict.fromkeys(rels)), wrong


def command_add(root: Path, given: list[str], text: str | None, launcher: str) -> tuple[list[str], int]:
    """What `frugly graph --add` prints, and its exit status."""
    rels, lines = chosen(root, given) if given else ([r for r in added(root) if _state(root, r) != "same"], [])
    if text is not None and (len(rels) != 1 or lines):
        return [*lines, "--text describes one file: name that file"], 2
    if text is not None and not text.strip():
        return ["--text is empty"], 2
    done, unread = 0, []
    for rel in rels:
        if _state(root, rel) == "gone":
            drop(root, rel)
            lines.append(f"{rel}: it is gone, so its text was removed")
            continue
        try:
            count = add(root, rel, text)
        except Unreadable as exc:
            unread.append(rel)
            lines.append(f"{rel}: not added; {exc}")
            continue
        done += 1
        lines.append(f"{rel}: {count} {'section' if count == 1 else 'sections'} in {text_file(root, rel)}")
    if unread:
        lines.append("An agent can add one without a program: it looks at the file once, and describes what it shows "
                     f"with the names and numbers in it. {launcher} graph --add {unread[0]} --text \"...\"")
    if done:
        lines.append(f"Ask about it: {launcher} graph \"some words\"")
    elif not rels and not lines:
        lines.append("Nothing changed since the last time." if added(root) else
                     f"No file was added yet. Add one: {launcher} graph --add docs/spec.pdf")
    elif not lines:
        lines.append("No PDF, Word file, image or video found there.")
    return lines, 0 if done or not (lines and (unread or given)) else 1


def command_drop(root: Path, given: list[str]) -> tuple[list[str], int]:
    """Forget the text of these files or folders, or of all of them. The files themselves stay."""
    base, known = root.resolve(), added(root)
    if given:
        wanted = [os.path.relpath(os.path.abspath(os.path.expanduser(g)), base).replace(os.sep, "/") for g in given]
        known = [r for r in known if any(w == "." or r == w or r.startswith(f"{w}/") for w in wanted)]
    lines = [f"{rel}: its text was removed" for rel in known if drop(root, rel)]
    return lines or ["nothing to remove"], 0 if lines or not given else 1


def about(root: Path, old: list[str], launcher: str) -> list[str]:
    known = added(root)
    if not known:
        return []
    more = f" and {len(known) - 6} more" if len(known) > 6 else ""
    lines = [f"added documents: {', '.join(known[:6])}{more}"]
    if old:
        lines.append(f"changed since they were added: {', '.join(old[:6])}. Run: {launcher} graph --add")
    return lines
