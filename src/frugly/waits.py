"""Before a subagent waits longer than its prompt cache lives.

A subagent keeps its cache for five minutes, and each model call starts that time again. An agent that waits for a
test run often sends several waits in one step, each short enough. They run one after the other, so together they are
too long, and the next call writes the whole context to the cache again. This holds the wait that would go over the
limit. The agent then gets what is there already, and its next call keeps the cache.

Only a call that had to wait for another one of its step is held, so an agent cannot get stuck. One wait that is too
long by itself passes too: in the sessions that we replayed, 44 of 47 of those ended in time.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import findings, transcript
from .config import Config
from .shell import runnable

CACHE_SECONDS = 300
MARGIN = 20  # the next call needs a moment to arrive
LONGEST = 240  # what the agent is told: one wait for a step, and not longer than this
SHORT = 20  # a pause such as `sleep 2` between two commands is no wait
QUEUED = 5  # a call that starts this much later than it was written had to wait for another one
TIMEOUT = 120  # seconds that Claude Code gives a command when the agent does not say
MOST = 600  # and the most that it gives
TAIL = 2_000_000  # bytes at the end of a transcript that hold the latest step

_UNIT = {"": 1, "s": 1, "m": 60, "h": 3600}
_SLEEP = re.compile(r"\bsleep\s+(\d+(?:\.\d+)?)([smh]?)(?![\w.$])")
_UNTIL = re.compile(r"\b(?:until|while)\b")
_LIMIT = re.compile(r"\btimeout\s+(?:-\S+\s+(?:\d+\S*\s+)?)*(\d+(?:\.\d+)?)([smh]?)\s")
_LOOP = re.compile(r"\bfor\s+\w+\s+in\s+(?:\{(\d+)\.\.(\d+)\}|\$\(\s*seq\s+(?:(\d+)\s+)?(\d+)\s*\)|([^;\n]*))"
                   r"|\bfor\s*\(\(\s*\w+\s*=\s*(\d+)\s*;\s*\w+\s*<(=?)\s*(\d+)")


def _times(loop: re.Match) -> int:
    """How often a `for` loop runs, at most."""
    a, b, first, last, words, start, same, end = loop.groups()
    if b:
        return abs(int(b) - int(a)) + 1
    if last:
        return max(0, int(last) - int(first or 1) + 1)
    if end:
        return max(0, int(end) - int(start) + bool(same))
    return max(1, len((words or "").split()))


def seconds(command: str, timeout: float) -> float:
    """How long this command can wait at most, from its `sleep`s. 0 when it does not wait."""
    text = runnable(command)
    naps = [(m.start(), float(m[1]) * _UNIT[m[2]]) for m in _SLEEP.finditer(text)]
    if not naps:
        return 0
    limits = [float(m[1]) * _UNIT[m[2]] for m in _LIMIT.finditer(text)]
    if _UNTIL.search(text):  # it ends when something happens, so only a limit is known
        return min([timeout, *limits])
    total = 0.0
    loops = [(m.start(), text.find("done", m.end()), _times(m)) for m in _LOOP.finditer(text)]
    for at, nap in naps:
        for start, end, times in loops:
            if start < at and (end < 0 or at < end):
                nap *= times
        total += nap
    return min([total, timeout, *limits])


def _step(path: Path, tool: str) -> tuple[float, float, int, int] | None:
    """(when the latest model call was sent, when it wrote `tool`, its context, how long the cache lives). None when
    `tool` is not part of that call.

    The result of the tool before this one can be missing: Claude Code writes the file a moment later."""
    with open(path, "rb") as fh:
        fh.seek(max(0, fh.seek(0, 2) - TAIL))
        lines = fh.read().decode("utf-8", "replace").splitlines()
    call, sent, before, asked, context, lifetime = None, 0.0, 0.0, 0.0, 0, None
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:  # the first line can be cut
            continue
        if not isinstance(entry, dict) or transcript.is_copy(entry):
            continue
        when, usage = transcript.timestamp(entry.get("timestamp")), transcript.usage_of(entry)
        message = entry.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        parts = [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []
        if not usage:
            before = when or before  # the result or the brief that the next call sends
            continue
        if message.get("id") != call:
            call, sent, asked = message.get("id"), before or when or 0.0, 0.0
        context, lifetime = transcript.context_size(usage), transcript.cache_seconds(usage) or lifetime
        if any(part.get("type") == "tool_use" and part.get("id") == tool for part in parts):
            asked = when or 0.0
    return (sent, asked, context, lifetime or CACHE_SECONDS) if asked and sent else None


def hook(event: dict, config: Config, now: float | None = None) -> dict | None:
    """Hold a wait of a subagent that would outlive its cache, and say what to do instead."""
    rule, given = config["subagents"], event.get("tool_input")
    agent, main, tool = event.get("agent_id"), event.get("transcript_path"), event.get("tool_use_id")
    if (not rule["warn"] or event.get("tool_name") != "Bash" or not isinstance(given, dict) or not tool
            or not isinstance(agent, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", agent)
            or not isinstance(main, str) or not main):
        return None
    command, allowed = given.get("command"), given.get("timeout")
    if not isinstance(command, str) or given.get("run_in_background"):
        return None
    allowed = min(MOST, allowed / 1000) if isinstance(allowed, (int, float)) and allowed > 0 else TIMEOUT
    wait = seconds(command, allowed)
    if wait < SHORT:
        return None
    path = Path(main).with_suffix("") / "subagents" / f"agent-{agent}.jsonl"
    step = _step(path, str(tool)) if path.is_file() else None
    if not step:
        return None  # without the step it cannot tell how much of the time is gone
    sent, asked, context, lifetime = step
    now = time.time() if now is None else now
    gone = max(0.0, now - sent)
    if now - asked < QUEUED:
        return None  # nothing ran before it in this step
    if context < rule["min_context"] or gone >= lifetime or gone + wait <= lifetime - MARGIN:
        return None  # small, lost already, or short enough
    findings.add(config, "wait", f"a wait of up to {wait:.0f} s was held at {findings.size(context)}, "
                                 f"{gone:.0f} s after the latest call")
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"frugly: not run. Your prompt cache lives for {lifetime // 60} minutes. This step has taken {gone:.0f} s "
            f"already, and this wait can take {wait:.0f} s more. Then all {context // 1000}k tokens of your context "
            f"would be written again. The work that you wait for goes on. "
            f"Look at what it has printed so far. If it is not done, wait again in a new step: one wait in a step, "
            f"of at most {LONGEST} s.")}}
