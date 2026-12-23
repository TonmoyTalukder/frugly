"""Whether Claude Code compacts an idle session by itself, so that the idle rule can stay quiet.

In the desktop app and in VS Code, Claude Code writes a summary when a long session was idle for almost an
hour, and uses it with the next message. No file says that the summary is there, so this checks what it needs.
When one point is not certain the answer is no, and the idle rule asks. In a terminal the session itself is
compacted during the pause, which the transcript shows, so nothing has to be guessed there.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from .files import FileError, read_json_object

APPS = ("claude-desktop", "claude-vscode")
SINCE = (2, 1, 314)  # the first version that does this in the apps
SMALLEST, USUAL = 100_000, 200_000  # tokens, from CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS
MARGIN = 1.05  # Claude Code counts a little differently, so right at the limit it is not certain
HOUR = 3600
SLACK = 120  # seconds by which the two clocks may differ
NEEDED = ("idleCompaction", "autoCompactEnabled", "precomputeCompactionEnabled")
BLOCKERS = ("DISABLE_AUTO_COMPACT", "DISABLE_COMPACT")
MANAGED = ("/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code")


def clock() -> float:
    """Seconds that this computer was awake. It stands still during sleep and starts again after a restart."""
    raw = getattr(time, "CLOCK_UPTIME_RAW", None)  # macOS, where the usual clock goes on during sleep
    return time.monotonic() if raw is None else time.clock_gettime(raw)


def stayed_awake(mark, now: float, awake: float) -> bool:
    """Whether the computer was on all the time since `mark`, the two clocks at the message before."""
    try:
        then, before = mark
        return abs((now - then) - (awake - before)) <= SLACK
    except (TypeError, ValueError):
        return False


def _version(text) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", str(text or ""))[:3])


def _smallest() -> int:
    text = os.environ.get("CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS", "")
    return max(SMALLEST, int(text)) if text.isdecimal() and int(text) else USUAL


def _turned_off(root: Path) -> bool:
    if any(os.environ.get(name, "").lower() not in ("", "0", "false") for name in BLOCKERS):
        return True
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    # the strongest first: the first file that names a setting decides
    files = [Path(MANAGED) / "managed-settings.json", root / ".claude/settings.local.json",
             root / ".claude/settings.json", home / "settings.json"]
    try:
        found = [read_json_object(file) for file in files]
    except (FileError, OSError):
        return True
    return any(next((data[name] for data in found if name in data), None) is False for name in NEEDED)


def compacts_idle(entry: dict, context: int, lifetime: int | None, root: Path) -> bool:
    """Whether Claude Code does this for a session of this size, written by the app that `entry` names."""
    return (entry.get("entrypoint") in APPS and _version(entry.get("version")) >= SINCE and lifetime == HOUR
            and context >= _smallest() * MARGIN and not _turned_off(root))
