"""`frugly comments`: the lines of review comments, found by program.

An agent that writes line numbers by hand gets some of them wrong, and GitHub refuses a whole review when one line is
outside the difference. So the agent quotes the code. This finds the line in the new version of the file, and writes the
review in the form of GitHub. It sends nothing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .files import FileError
from .impact import NoBase, _commit, _git

EVENTS = ("COMMENT", "REQUEST_CHANGES", "APPROVE")
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

Lines = dict[int, str]


def difference(root: Path, base: str, head: str) -> dict[str, list[tuple[Lines, Lines]]]:
    """For each changed file, its parts: the lines before and the lines after that a comment can stand at."""
    files: dict[str, list[tuple[Lines, Lines]]] = {}
    name, before, after, left, right = "", 0, 0, 0, 0
    text = _git(root, "diff", "-U3", "-M", "--no-color", "--no-ext-diff", "--no-textconv", "--src-prefix=a/",
                "--dst-prefix=b/", f"{base}...{head}", "--")
    for line in text.split("\n"):
        if left > 0 or right > 0:  # inside a part, `--- x` is a removed line and no heading
            parts, mark, rest = files[name][-1], line[:1], line[1:].rstrip("\r")
            if mark in ("-", " "):
                parts[0][before] = rest
                before, left = before + 1, left - 1
            if mark in ("+", " "):
                parts[1][after] = rest
                after, right = after + 1, right - 1
        elif found := _HUNK.match(line):
            before, left, after, right = (int(n) if n else 1 for n in found.groups())
            files.setdefault(name, []).append(({}, {}))
        elif line.startswith("--- a/"):
            name = line[6:].rstrip("\t")
        elif line.startswith("+++ b/"):
            name = line[6:].rstrip("\t")
    return files


def _places(parts: list[Lines], code: list[str]) -> list[tuple[int, int]]:
    """Where the quoted lines stand, all in one part. Spaces at both ends do not count. A single line can also be a
    piece of a longer one, but only when it is nowhere a whole line."""
    want = [line.strip() for line in code]
    found = [n for lines in parts for n in lines
             if all(lines.get(n + i, "\0").strip() == text for i, text in enumerate(want))]
    if not found and len(want) == 1:
        found = [n for lines in parts for n in lines if want[0] in lines[n]]
    return [(n, n + len(want) - 1) for n in found]


def _pick(places: list[tuple[int, int]], hint: int | None) -> tuple[int, int] | None:
    if len(places) == 1:
        return places[0]
    return min(places, key=lambda p: abs(p[0] - hint)) if places and hint else None


def _text(value: object) -> str:
    return value.strip("\n") if isinstance(value, str) else ""


def _place(root: Path, head: str, parts: list[tuple[Lines, Lines]], item: dict) -> tuple[str, int, int]:
    """(side, first, last). The side is empty when the code is in the file, but outside the difference."""
    path, code = _text(item.get("path")), _text(item.get("code")).split("\n")
    hint = item.get("line") if isinstance(item.get("line"), int) else None
    if not path or not "".join(code).strip():
        raise ValueError("it needs a `path`, and in `code` the line that it is about")
    many: list[tuple[int, int]] = []
    for side, which in (("RIGHT", 1), ("LEFT", 0)):
        found = _places([part[which] for part in parts], code)
        many = many or found
        if place := _pick(found, hint):
            return side, *place
        if found:
            break  # it is there more than once: the old version would only be a guess
    try:
        text = _git(root, "show", f"{head}:{path}")
        whole = {n: line.rstrip("\r") for n, line in enumerate(text.split("\n"), 1)}
    except NoBase:
        whole = {}
    if not many:
        many = _places([whole], code)
        if place := _pick(many, hint):
            return "", *place
    if many:
        raise ValueError(f"this code is there {len(many)} times, in line {', '.join(str(p[0]) for p in many[:8])}. "
                         "Quote the line before it too, or add the right one as `line`")
    raise ValueError("this code is not in the new version of the file. Copy the line from there" if whole else
                     "there is no such file in the new version")


def prepare(root: Path, source: Path, base: str, head: str) -> tuple[list[str], int]:
    """Writes the review beside `source`, and says where each comment stands. With one mistake, it writes nothing."""
    try:
        review = json.loads(source.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise FileError(f"{source} is not valid JSON: {exc}") from None
    items = review.get("comments", []) if isinstance(review, dict) else None
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise FileError(f"{source} must hold an object with a list `comments`")
    event = review.get("event", "COMMENT")
    if event not in EVENTS:
        raise FileError(f"`event` must be one of {', '.join(EVENTS)}")
    try:
        commit = _commit(root, head)
        for name, there in ((head, commit), (base, _commit(root, base))):
            if not there:
                raise NoBase(f"there is no commit {name!r} here. Fetch it first")
        files = difference(root, base, commit)
    except NoBase as exc:
        raise FileError(str(exc)) from None
    lines, wrong, ready, outside = [], 0, [], []
    for number, item in enumerate(items, 1):
        path, body = _text(item.get("path")), _text(item.get("body"))
        try:
            if not body.strip():
                raise ValueError("its `body` is empty")
            side, first, last = _place(root, commit, files.get(path, []), item)
        except ValueError as exc:
            wrong += 1
            lines.append(f"{number}. wrong: {path or 'no path'}: {exc}")
            continue
        where = f"{path}:{first}" + (f"-{last}" if last != first else "")
        shown = _text(item["code"]).split("\n")[0].strip()[:80]
        if not side:
            outside.append(f"`{where}`: {body}")
            lines.append(f"{number}. {where}: {shown}")
            lines.append("   outside the difference, so it goes into the text of the review")
            continue
        ready.append({"path": path, "line": last, "side": side, "body": body,
                      **({"start_line": first, "start_side": side} if last != first else {})})
        lines.append(f"{number}. {where}{' (removed line)' if side == 'LEFT' else ''}: {shown}")
    if wrong:
        return [*lines, f"Nothing written: {wrong} of {len(items)} comments must be corrected."], 1
    text = "\n\n".join(part for part in (_text(review.get("body")), *outside) if part.strip())
    if not text and not ready and event != "APPROVE":
        raise FileError(f"{source} has no comment and no `body`")
    target = source.with_name(f"{source.stem}.ready.json")
    data = {"commit_id": commit, "event": event, "body": text, "comments": ready}
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [*lines, f"Written, not sent: {target} ({event}, commit {commit[:9]})"], 0
