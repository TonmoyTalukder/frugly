"""The findings file: what frugly did in a real project, for people who want to help to improve it.

The hooks add one row for each event to `.frugly/findings.md` in the project. The file stays there until
someone shares it, so a row must be safe to share: it holds numbers and fixed words, never a command, an
output, a path, a branch or the text of a hold. Only `frugly note` adds free text, and the head of the
file asks the reader to check that.

Nothing here may stop a hook: every failure to write is ignored.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import __version__
from .config import FILENAME, Config

FOLDER, NAME = ".frugly", "findings.md"
TITLE = "# frugly findings"
MAX_BYTES = 300_000  # about 3,000 rows
MAX_NOTE = 500
PARTS = ("trim", "gate", "idle", "recap", "search", "reuse", "stage", "error", "note")
ROW = re.compile(r"^\| \d{4}-\d\d-\d\d \d\d:\d\d \| [^|]+ \| (\w+) \|", re.M)

HEAD = f"""{TITLE}

What frugly did in this project. The file is only on this machine: Git ignores it, and frugly never sends it.

**To share it:** read it first, then give this file to the person who asked for it. The rows of the hooks hold
numbers and fixed words, with no commands, output, file names or branches. The answers and the notes are
free text, so remove names, secrets and customer data from them.

## The setup

- Started with frugly {{version}}
- System: {{system}}, Python {{python}}
- Toolchains: {{presets}}

## Your answers

Write under each question. Short is fine.

**What kind of project is it, and how large is the team?**

**What helped?**

**What went wrong, or surprised you?**

**What was missing or unclear in the documentation?**

## Log

frugly adds rows at the end. Add your own with `{{launcher}} note "what happened"`.

| When | Version | Part | What happened |
|---|---|---|---|
"""


def folder_for(root: Path) -> Path:
    """`.frugly` in the project. A worktree is removed after its task, so its rows go to the main checkout."""
    link = root / ".git"
    try:
        if link.is_file():
            tree = Path(link.read_text(encoding="utf-8").partition("gitdir:")[2].strip())
            if tree.is_absolute() and tree.parent.name == "worktrees" and tree.parents[1].name == ".git":
                root = tree.parents[2]
    except (OSError, UnicodeError):
        pass
    return root / FOLDER


def path_for(config: Config) -> Path:
    return folder_for(config.root) / NAME


def is_on(config: Config) -> bool:
    """Only in a project that someone set up, and not when `findings` is false."""
    return config["findings"] and (config.root / FILENAME).is_file()


def head(config: Config) -> str:
    import platform

    return HEAD.format(version=__version__, system=platform.system() or "unknown",
                       python=platform.python_version(), launcher=config.launcher,
                       presets=", ".join(config["presets"]) or "none")


def _open(config: Config):
    """The file, ready for one more row, or None. It never follows a link: a repository could hold one."""
    path = path_for(config)
    if path.parent.is_symlink():
        return None
    path.parent.mkdir(exist_ok=True)
    ignore = path.parent / ".gitignore"
    if not ignore.is_symlink() and not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")  # the folder hides itself from Git
    flags = os.O_RDWR | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    try:
        # Only one of two sessions creates it, so the head is there once.
        fd = os.open(path, flags | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, head(config).encode("utf-8"))
    except FileExistsError:
        fd = os.open(path, flags)
    return os.fdopen(fd, "r+b", buffering=0)


def add(config: Config, part: str, text: str) -> bool:
    """Add one row. False when it was not written."""
    if not is_on(config):
        return False
    try:
        file = _open(config)
        if file is None:
            return False
        with file:
            size = file.seek(0, os.SEEK_END)
            if size > MAX_BYTES:
                return False
            file.seek(max(0, size - 1))
            gap = "" if file.read(1) == b"\n" else "\n"  # an editor can leave the last line open
            text = " ".join(text.split()).replace("|", "\\|")
            when = time.strftime("%Y-%m-%d %H:%M")
            file.write(f"{gap}| {when} | {__version__} | {part} | {text} |\n".encode())
        return True
    except (OSError, ValueError):
        return False


def error(config: Config, hook: str, exc: BaseException) -> None:
    """The kind of the error and its place in frugly. Its message can hold a path, so that stays out."""
    place, trace = "", exc.__traceback__
    while trace:
        file = Path(trace.tb_frame.f_code.co_filename)
        if file.parent == Path(__file__).parent:
            place = f" in {file.name}, line {trace.tb_lineno}"
        trace = trace.tb_next
    add(config, "error", f"{hook}: {type(exc).__name__}{place}")


def size(tokens: int) -> str:
    return f"{tokens // 1000}k tokens"


def summary(config: Config) -> list[str]:
    """For `frugly findings`: where the file is, and how many rows each part has."""
    if not (config.root / FILENAME).is_file():
        return [f"This project has no {FILENAME}, so nothing is logged. Run: {config.launcher} init"]
    path = path_for(config)
    lines = [] if config["findings"] else [f"'findings' is false in {FILENAME}, so nothing is added."]
    if not path.is_file():
        return lines or [f"No findings yet. They will be in {path}"]
    found = ROW.findall(path.read_text(encoding="utf-8", errors="replace"))
    counts = [f"{part} {found.count(part)}" for part in PARTS if part in found]
    lines += [f"{path}", f"Rows: {', '.join(counts) or 'none yet'}"]
    if path.stat().st_size > MAX_BYTES:
        lines.append("The file is full, so nothing is added. Share it, then delete it to start again.")
    return [*lines, "Read it before you share it: the answers and the notes are free text."]
