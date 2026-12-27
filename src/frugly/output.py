"""After a shell command: cut a long output when a project wants that, and give the advice at the end of a stage.

It is a PostToolUse hook, so it never changes the command. The working directory, the exit status and the permission
check are those of the command that the agent wrote. Claude Code lets a hook replace the output of a SUCCESSFUL call
only, so a failing run always reaches the agent whole. What is cut is in a file that the output names.

Until 0.1.0-beta.12 this also hid routine lines of passing tests. Agents shorten those themselves, so it changed 32 of
26,699 outputs, and in later use none.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import findings
from .config import Config, cache_dir
from .presets import START
from .shell import commands

KEEP_DAYS = 7
# A whole file, a search or a diff. An explicit range (`sed -n 1,80p`) is already a choice.
READS = re.compile(START + r"(?:cat|grep|rg|find|ls|tree|git\s+(?:diff|show|log))\b", re.M)
RANGE = re.compile(r"\bsed\s+(?:-n|--quiet)\b|\b(?:head|tail)\b")


def save_full(text: str, scratchpad: str | None = None) -> str:
    """Save the whole output, readable by this user only, and remove old files.

    The session's scratchpad comes first: Claude can read it without a permission prompt."""
    import tempfile  # only when there is something to save

    now = time.time()
    try:
        if scratchpad and os.path.isdir(scratchpad):
            folder = Path(scratchpad) / "frugly"
            folder.mkdir(mode=0o700, exist_ok=True)
        else:
            folder = cache_dir("outputs")
        for old in folder.glob("output-*.txt"):
            if now - old.stat().st_mtime > KEEP_DAYS * 86400:
                old.unlink()
        fd, path = tempfile.mkstemp(prefix="output-", suffix=".txt", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path
    except OSError:
        return ""


def limit(command: str, text: str, config: Config, scratchpad: str | None = None) -> str | None:
    """Cut the middle out of a long file read or search. None when nothing is cut.

    Off by default: the agent asked for this text, and reading it again costs a model call."""
    cap = config["limit"]["max_chars"]
    if not cap or len(text) <= cap:
        return None
    if not READS.search(commands(command)) or RANGE.search(command):
        return None
    head = text.rfind("\n", 0, cap * 2 // 3) + 1
    tail = text.find("\n", len(text) - cap // 3) + 1
    if not head or not tail:
        return None  # one very long line: no clean place to cut
    path = save_full(text, scratchpad)
    if not path:
        return None  # never cut without a copy
    first = text.count("\n", 0, head) + 1
    last = text.count("\n", 0, tail)
    findings.add(config, "limit", f"long read: {last - first + 1} lines hidden, of {len(text)} characters")
    return (f"{text[:head]}[frugly limit: output lines {first}-{last} hidden; full output: {path}. "
            f"Read the range you need there.]\n{text[tail:]}")


def hook(event: dict, config: Config) -> dict | None:
    """The answer for a PostToolUse event, or None."""
    if event.get("tool_name") != "Bash" or event.get("hook_event_name") != "PostToolUse":
        return None
    command = (event.get("tool_input") or {}).get("command")
    response = event.get("tool_response")
    if not isinstance(command, str) or not isinstance(response, dict):
        return None
    stdout = response.get("stdout")
    # Images, interrupted and background runs, and output Claude Code already moved to a file.
    if not isinstance(stdout, str) or any(
        response.get(k) for k in ("isImage", "interrupted", "backgroundTaskId", "persistedOutputPath")
    ):
        return None
    shorter = limit(command, stdout, config, event.get("scratchpad_dir"))
    from . import gate
    advice = gate.stage(event, config, command, stdout) or {}
    result = {k: v for k, v in advice.items() if k == "systemMessage"}  # the one field outside of the inner part
    inner = {k: v for k, v in advice.items() if k not in result}
    if shorter is not None:
        inner["updatedToolOutput"] = dict(response, stdout=shorter)
    if inner:
        result["hookSpecificOutput"] = {"hookEventName": "PostToolUse", **inner}
    return result or None
