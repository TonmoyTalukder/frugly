"""The team: subagents for the roles of a software company, in any language and framework.

`init` adds the ones that the project needs, because the description of each one is sent in every session: a server
without screens gets no frontend engineer. A file has a short `tools` line, so the subagent starts small, and those
that only read have no tool that edits. Its last line holds a sum of the text, so a newer frugly can tell a file that
somebody changed from an older one of its own.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import __version__, banner, project
from .config import Config
from .files import read_text

TEMPLATES = Path(__file__).parent / "templates" / "agents"
GROUPS = {  # group: {name: when it fits a project}
    "Plan": {
        "product-analyst": "requests are vague, and someone has to turn them into criteria",
        "software-architect": "changes touch several parts and need a plan first",
        "ui-ux-engineer": "the project has its own screens",
    },
    "Build": {
        "backend-engineer": "there is server code",
        "frontend-engineer": "there are screens in a browser",
        "mobile-engineer": "there is an app for phones or tablets",
        "database-engineer": "the project has its own stored data and migrations",
        "data-engineer": "data is imported, exported, reported on or moved by jobs",
        "ai-engineer": "a feature uses a language model or a trained model",
        "systems-engineer": "it is a command line tool, a library, a desktop program or a device",
        "devops-engineer": "builds, checks, containers or infrastructure are in the repository",
    },
    "Check and care": {
        "test-engineer": "always",
        "debugger": "always",
        "pr-reviewer": "the project uses Git",
        "security-reviewer": "users sign in, or outside input comes in",
        "performance-engineer": "speed or cost matters, with data of a real size",
        "reliability-engineer": "it runs for others, and somebody looks after it",
        "maintenance-engineer": "the code is old enough to need upgrades and cleaning",
        "release-engineer": "versions are published or deployed for others",
        "technical-writer": "there is documentation that people rely on",
    },
}
ROLES = {name: fits for group in GROUPS.values() for name, fits in group.items()}
ALWAYS = ("software-architect", "test-engineer", "debugger")
NEEDS = {  # engineer: the kinds of project (project.py) that need it; one is enough
    "product-analyst": ("web", "mobile"),
    "ui-ux-engineer": ("web", "mobile"),
    "backend-engineer": ("server",),
    "frontend-engineer": ("web",),
    "mobile-engineer": ("mobile",),
    "database-engineer": ("database",),
    "data-engineer": ("data",),
    "ai-engineer": ("ai",),
    "systems-engineer": ("systems",),
    "devops-engineer": ("devops",),
    "pr-reviewer": ("git",),
    "security-reviewer": ("server", "web", "mobile"),
    "performance-engineer": ("server", "database", "data"),
    "reliability-engineer": ("server",),
    "maintenance-engineer": ("large",),
    "release-engineer": ("releases",),
    "technical-writer": ("docs",),
}
KINDS = {"server": "a server", "web": "screens in a browser", "mobile": "a mobile app", "database": "stored data",
         "data": "data jobs", "systems": "a tool or library", "devops": "builds or deployment", "releases": "releases",
         "docs": "documentation", "ai": "AI features", "large": "a lot of code", "git": "Git"}
# A subagent of the project with one of these words in its name does that job already.
SAME = {
    "software-architect": {"architect"}, "test-engineer": {"test", "tester", "testing", "qa"},
    "debugger": {"debugger", "debug"}, "product-analyst": {"product", "analyst"},
    "ui-ux-engineer": {"ui", "ux", "designer"},
    "backend-engineer": {"backend"}, "frontend-engineer": {"frontend"}, "mobile-engineer": {"mobile", "android", "ios"},
    "database-engineer": {"database", "db", "dba", "postgres", "mysql"}, "data-engineer": {"etl"},
    "ai-engineer": {"ai", "ml"}, "systems-engineer": {"systems"}, "devops-engineer": {"devops", "sre"},
    "pr-reviewer": {"pr"}, "security-reviewer": {"security"}, "performance-engineer": {"performance", "perf"},
    "reliability-engineer": {"reliability", "sre"}, "maintenance-engineer": {"maintenance", "refactorer"},
    "release-engineer": {"release"}, "technical-writer": {"writer", "documentation", "docs"},
}
CLAUDE, CODEX = ".claude/agents", ".codex/agents"


MARK = re.compile(r"\n?^(?:<!--|#) frugly:engineer ([\w.-]+) ([0-9a-f]{8})(?: -->)?\n\Z", re.M)


def _sum(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def _signed(text: str, form: str = "<!-- frugly:engineer {} {} -->\n") -> str:
    return text + form.format(__version__, _sum(text))


def is_ours(text: str) -> bool:
    """Whether the file is one of ours, of this or an earlier version, and nobody changed it."""
    text = text.replace("\r\n", "\n")
    mark = MARK.search(text)
    return bool(mark) and mark[2] in (_sum(text[:mark.start()]), _sum(text[:mark.start()] + "\n"))


def _without_mark(text: str) -> str:
    return MARK.sub("", text.replace("\r\n", "\n")).rstrip("\n")


def _order(version: str) -> list[int]:
    """To compare 0.1.0-beta.6 with 0.1.0, which is newer."""
    final, _, beta = version.partition("-")
    return [*(int(n) for n in re.findall(r"\d+", final)), int((re.findall(r"\d+", beta) or [0])[0]) if beta else 10**6]


def newer(root: Path) -> str:
    """The version of a newer frugly that set up this project, or nothing. An older one must not undo its work."""
    marks = [m[1] for name in ROLES for path in (root / CLAUDE / f"{name}.md", root / CODEX / f"{name}.toml")
             if (m := MARK.search(_text(path)))]
    top = max(marks, key=_order, default="")
    return top if top and _order(top) > _order(__version__) else ""


def template(name: str, launcher: str = "frugly") -> str:
    """The file as the generator reads it, with the key for Codex."""
    return (TEMPLATES / f"{name}.md").read_text(encoding="utf-8").replace("`frugly ", f"`{launcher} ")


def for_claude(name: str, launcher: str = "frugly") -> str:
    lines = template(name, launcher).splitlines(keepends=True)
    return _signed("".join(line for line in lines if not line.startswith("codex_")))


def for_codex(name: str, launcher: str = "frugly") -> str:
    from .generate import codex_agent, split_frontmatter
    meta, body = split_frontmatter(template(name, launcher), TEMPLATES / f"{name}.md")
    return _signed(codex_agent(name, meta, body.replace(".claude/skills/", ".agents/skills/")),
                   "# frugly:engineer {} {}\n")


def choose(value: str, root: Path | None = None) -> tuple[list[str], list[str]]:
    """The engineers of the setting `engineers`, and what to say about the choice.

    `auto` is those that the project needs. `all`, `off` and a list of names are what they say. `auto,NAME,-NAME` adds
    one and leaves one out."""
    words = [w.strip() for w in value.split(",") if w.strip()] or ["auto"]
    wrong = [w for w in words if w not in ("auto", "all", "off") and w.removeprefix("-") not in ROLES]
    if wrong:
        raise ValueError(f"unknown engineer {', '.join(wrong)}; choose from auto, all, off, {', '.join(ROLES)}")
    if "off" in words and len(words) > 1:
        raise ValueError("engineers: 'off' stands alone")
    if words == ["off"] or root is None:
        return [], []
    out = {w[1:] for w in words if w.startswith("-")}
    named = {w for w in words if w in ROLES}
    notes: list[str] = []
    if "all" in words:
        named = set(ROLES)
    elif "auto" in words or not named:
        kinds = project.kinds(root)
        own = _own(root)
        for name in ROLES:
            if name in named | out or not (name in ALWAYS or set(NEEDS[name]) & set(kinds)):
                continue
            same = [o for o in own if o == name or _same_job(name, o)]
            if same:
                notes.append(f"You have your own {name}." if name in same else
                             f"No {name}, because you have {same[0]}.")
            else:
                named.add(name)
        seen = ", ".join(KINDS[k] for k in kinds) or "nothing that says more about it"
        crew = ", ".join(name for name in ROLES if name in named - out)
        notes.insert(0, f"Engineers for this project, which has {seen}: {crew or 'none'}.")
    return [name for name in ROLES if name in named - out], notes


def _same_job(name: str, own: str) -> bool:
    """Whether a subagent of the project does the job of our `name`. A backend-debugger is a debugger."""
    words = set(re.split(r"[^a-z0-9]+", own.lower()))
    for job in ({"reviewer", "review", "auditor"}, SAME["debugger"], SAME["test-engineer"]):
        if words & job:
            ours = "reviewer" in name if "reviewer" in job else SAME[name] is job
            return ours and bool(SAME[name] & words)
    return bool(SAME[name] & words)


def _own(root: Path) -> list[str]:
    """The subagents of the project that are not ours."""
    return sorted({path.stem for folder, end in ((CLAUDE, "md"), (CODEX, "toml"))
                   for path in (root / folder).glob(f"*.{end}")
                   if "frugly:engineer" not in _text(path)})


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def source_path(config: Config, name: str) -> Path:
    return config.root / config["generate"]["source"] / "agents" / f"{name}.md"


def files(config: Config, platforms: list[str], name: str, source: bool) -> list[tuple[Path, str]]:
    run = config.launcher
    if source:
        return [(source_path(config, name), _signed(template(name, run)))]
    return [*([(config.root / CLAUDE / f"{name}.md", for_claude(name, run))] if "claude" in platforms else []),
            *([(config.root / CODEX / f"{name}.toml", for_codex(name, run))] if "agents" in platforms else [])]


def plan(config: Config, platforms: list[str], source: bool) -> tuple[list, list[str]]:
    """What to write, and notes: the engineers that the project needs, the newer text of those that nobody changed,
    and None for one that is not needed any more. What somebody changed stays, and so does a folder that the
    project's own generator writes: then the notes say what to add to its source."""
    if not {"claude", "agents"} & set(platforms):
        return [], []
    later = newer(config.root)
    if later:
        return [], [f"The engineers here are from frugly {later}, and yours is {__version__}. Update it to change "
                    "them."]
    names, notes = choose(config["engineers"], config.root)
    writes, kept, added = [], [], False
    closed = {} if source else generated(config.root)
    missing: dict[Path, list[str]] = {}
    for name in ROLES:
        for path, text in files(config, platforms, name, source):
            old = read_text(path) if path.is_file() else None
            if path.parent in closed:
                if name in names and old is None:
                    missing.setdefault(path.parent, []).append(name)
            elif name in names:
                same = old is not None and _without_mark(old) == _without_mark(text)
                if old is None or (not same and is_ours(old)):
                    writes.append((path, text))
                    added = added or old is None
                elif not same:
                    kept.append(path.relative_to(config.root).as_posix())
            elif old is not None and is_ours(old):
                writes.append((path, None))
    if not writes and not missing:
        return [], []
    for folder, absent in missing.items():
        notes.append(f"Your own generator writes {folder.relative_to(config.root).as_posix()}/ ({closed[folder]}), so "
                     f"frugly wrote no engineers there. Add these to the source of that generator: "
                     f"{', '.join(absent)}. To print one, run: {config.launcher} show {absent[0]}. To leave one out: "
                     f"{config.launcher} set engineers auto,-NAME")
    if kept:
        notes.append(f"Kept as you changed them: {', '.join(kept)}.")
    if added:
        notes.append("New sessions see them, and start one only when a task needs it. To leave one out: "
                     f"{config.launcher} set engineers auto,-NAME")
    return writes, notes


def generated(root: Path) -> dict[Path, str]:
    """The folders of subagents that the project's own generator writes, each with a file and its banner."""
    found = {}
    for folder, end in ((root / CLAUDE, "md"), (root / CODEX, "toml")):
        for path in sorted(folder.glob(f"*.{end}")):
            line = banner.foreign(path)
            if line:
                found[folder] = f"{path.name} says: {line!r}"
                break
    return found


def show(name: str, launcher: str = "frugly") -> str:
    """An engineer for the source of another generator. Without our last line: from then on it is the project's own."""
    return _without_mark(for_claude(name, launcher))


def untouched(root: Path) -> list[Path]:
    """The installed subagents that nobody changed, for `uninstall`."""
    return [path for name in ROLES for path in (root / CLAUDE / f"{name}.md", root / CODEX / f"{name}.toml")
            if path.is_file() and is_ours(read_text(path))]


def is_here(config: Config, docs: list[str], planned: dict[Path, str | None] | None = None) -> bool:
    """Whether an assistant that reads one of `docs` has one of these subagents, now or after `planned`."""
    planned = planned or {}
    paths = [path for name in ROLES for path in (
        source_path(config, name),
        *([config.root / CLAUDE / f"{name}.md"] if "CLAUDE.md" in docs else []),
        *([config.root / CODEX / f"{name}.toml"] if "AGENTS.md" in docs else []))]
    return any(planned[path] is not None if path in planned else path.is_file() for path in paths)


def listing(config: Config) -> list[str]:
    """For `frugly suggest`."""
    names, _ = choose(config["engineers"], config.root)
    lines = ["Engineers of frugly, one subagent for each role in a software team.",
             "  * = this project gets it from init",
             f"  To add or leave out one: {config.launcher} set engineers auto,NAME,-NAME", ""]
    for name, fits in ROLES.items():
        here = any(p.is_file() for p in (source_path(config, name), config.root / CLAUDE / f"{name}.md",
                                         config.root / CODEX / f"{name}.toml"))
        lines.append(f"  {'*' if name in names else ' '} {name}{' (here)' if here else ''}: {fits}")
    return lines
