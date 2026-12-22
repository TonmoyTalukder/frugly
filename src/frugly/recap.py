"""After a compaction, give the assistant the repository state again."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config

MAX_FILES = 20
MAX_CHARS = 3000


def _git(root: Path, *args: str) -> str | None:
    """The output, or None when git failed or took too long."""
    try:
        run = subprocess.run(["git", "-C", str(root), *args], capture_output=True, encoding="utf-8",
                             errors="replace", timeout=4, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return run.stdout.rstrip() if run.returncode == 0 else None


def _plans(root: Path, prefixes: list[str]) -> list[str]:
    """Changed files under the plan paths, also in a new folder and with any name."""
    if not prefixes:
        return []
    out = _git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--",
               *[f"{prefix}*" for prefix in prefixes])
    inside = _git(root, "rev-parse", "--show-prefix") or ""  # paths are relative to the whole repository
    found, fields = [], iter((out or "").split("\0"))
    for field in fields:
        if field[:1] in ("R", "C"):
            next(fields, None)  # the old name
        if len(field) > 3:
            found.append(field[3:].removeprefix(inside))
    return found


def _failure(event: dict, config: Config) -> list[str]:
    """For Codex, where no hook can postpone a compaction: what was failing, from its transcript."""
    from . import gate, transcript

    path = event.get("transcript_path")
    if not transcript.is_codex(path):
        return []
    state = gate.analyse(transcript.read(path), config)
    lines = []
    if state["hold"]:
        lines.append(f"- Almost done, last step: {state['hold']}")
    if state["failure"]:
        command, output = state["failure"]
        output = output.strip()
        if len(output) > MAX_CHARS:
            output = f"[start cut]\n{output[-MAX_CHARS:]}"
        lines += [f"- The latest test, build or lint run failed: {command.strip()[:500]}",
                  "```", output, "```"]
    return lines


def _log(event: dict, config: Config, files: int | None) -> None:
    from . import findings, gate

    session, by_hand = str(event.get("session_id") or ""), ""
    memory = gate.load_state(session)
    if memory.pop("waiting_since", None):  # the gate ends its own wait, so this was /compact
        gate.save_state(session, memory)
        by_hand = " by hand, while the gate waited"
    count = "an unknown number of" if files is None else files
    findings.add(config, "recap", f"after a compaction{by_hand}, with {count} uncommitted files")


def recap(config: Config, event: dict | None = None) -> dict | None:
    if _git(config.root, "rev-parse", "--git-dir") is None:
        return None
    status = _git(config.root, "status", "--short")
    files = (status or "").splitlines()
    commits = "; ".join((_git(config.root, "log", "--oneline", "-3") or "").splitlines())
    lines = [
        "Repository state after the compaction:",
        f"- Branch: {_git(config.root, 'branch', '--show-current') or '(detached)'}",
        f"- Last commits: {commits or 'none'}",
        f"- Uncommitted files: {'unknown, git did not answer' if status is None else len(files)}",
        *[f"  {line}" for line in files[:MAX_FILES]],
    ]
    if len(files) > MAX_FILES:
        lines.append(f"  ... {len(files) - MAX_FILES} more")
    plans = _plans(config.root, config["recap"]["plan_paths"]) if files else []
    if plans:
        lines.append("- Plans changed in this work: " + ", ".join(plans[:10]))
        lines.append("- Read the active plan's progress before you continue.")
    try:
        lines += _failure(event or {}, config)
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # the state of the repository is worth more than this
    _log(event or {}, config, None if status is None else len(files))
    return {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                   "additionalContext": "\n".join(lines)}}
