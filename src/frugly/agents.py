"""Subagents: the warning before an old one is used again, and what each kind costs in this project.

A subagent keeps its prompt cache for five minutes. A message after that writes its whole context to the
cache again. Claude Code tells the main agent nothing about it, so the hook does, once for each pause.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from . import findings, gate, transcript
from .config import Config

ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
CACHE_SECONDS = 300
TAIL = 2_000_000  # bytes at the end of a transcript that hold the latest call
NEW_IS_CHEAPER = 12  # look-ups; from a calculation with 160 real cases, see docs/measurements.md

FOLDER = ".claude/agents"
BASE = ("Bash", "Glob", "Grep", "Read")
EDITS = {"Edit", "Write"}
GIVEN = {"SubagentHandback", "ToolSearch"}  # Claude Code adds these itself when they are needed
OFTEN = 0.1  # the share of the runs in which a tool was used
LARGE_START = 30_000
SLIM_START = 20_000  # what subagents with a `tools` line started with


# --- the warning ------------------------------------------------------------------------------

def _latest(path: Path) -> tuple[float, int, int, bool] | None:
    """(time, context, cache lifetime, is a tool still running) of the latest call. None when there is no
    call, or when the subagent compacted after it."""
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        fh.seek(max(0, fh.tell() - TAIL))
        lines = fh.read().decode("utf-8", "replace").splitlines()
    found, lifetime, open_tools, call = None, None, set(), None
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:  # the first line can be cut
            continue
        if not isinstance(entry, dict) or transcript.is_copy(entry):
            continue
        if entry.get("subtype") == "compact_boundary" or entry.get("isCompactSummary"):
            found = None
            continue
        message = entry.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        usage = transcript.usage_of(entry)
        if usage and message.get("id") != call:
            call = message.get("id")
            open_tools.clear()  # the work went on, so an older tool without a result was cut off
        for part in content if isinstance(content, list) else ():
            if isinstance(part, dict) and part.get("type") == "tool_use":
                open_tools.add(part.get("id"))
            elif isinstance(part, dict) and part.get("type") == "tool_result":
                open_tools.discard(part.get("tool_use_id"))
        when = transcript.timestamp(entry.get("timestamp")) if usage else None
        if when is not None:
            lifetime = transcript.cache_seconds(usage) or lifetime
            found = when, transcript.context_size(usage)
    return (*found, lifetime or CACHE_SECONDS, bool(open_tools)) if found else None


def reuse(event: dict, config: Config, now: float | None = None, folder: Path | None = None) -> dict | None:
    """Hold a message to a subagent whose cache is gone, once, and say what the choice is."""
    rule = config["subagents"]
    if not rule["warn"] or event.get("tool_name") != "SendMessage":
        return None
    given = event.get("tool_input")
    name = given.get("to") if isinstance(given, dict) else None
    main = event.get("transcript_path")
    if not isinstance(name, str) or not ID.fullmatch(name) or not isinstance(main, str) or not main:
        return None  # a session or a teammate, not a subagent of this session
    path = Path(main).with_suffix("") / "subagents" / f"agent-{name}.jsonl"
    if not path.is_file():
        return None
    latest = _latest(path)
    if not latest:
        return None
    when, context, lifetime, running = latest
    now = time.time() if now is None else now
    if running or context < rule["min_context"] or now - when <= lifetime:
        return None
    session = f"{event.get('session_id') or ''}-agents"
    with gate.lock_state(session, folder):  # an agent can send several messages in one step
        state = gate.load_state(session, folder)
        again = state.get(name) == when
        saved = again or gate.save_state(session, dict(state, **{name: when}), folder)
    if again:  # the agent chose the old one
        findings.add(config, "reuse", f"the message was sent again, at {findings.size(context)}")
        return None
    if not saved:
        return None  # without the record it would hold every message
    minutes = int((now - when) // 60)
    findings.add(config, "reuse", f"a message to a subagent was held at {findings.size(context)}, after {minutes} min")
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"frugly: not sent yet. This subagent was idle for {minutes} min, so its prompt cache is gone, and the "
            f"message would write all {context // 1000}k tokens of its context again. Choose: "
            f"(1) If the work needs little of what it already knows, start a new subagent of the same type, with a "
            f"short brief that names the files. That is cheaper when it needs fewer than about {NEW_IS_CHEAPER} "
            f"look-ups. (2) If the work needs what it knows, send the same message again. It goes through now.")}}


# --- what they cost -----------------------------------------------------------------------------

def _head(text: str) -> tuple[int, dict[str, str]] | None:
    """(line of the closing mark, the simple keys) of the frontmatter."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    keys: dict[str, str] = {}
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return i, keys
        key, colon, value = line.partition(":")
        if colon and not line[:1].isspace():
            keys[key.strip()] = value.strip()
    return None


def definitions(root: Path) -> dict[str, tuple[Path, dict[str, str]]]:
    """The subagents that this project defines: name -> (file, the keys at its top)."""
    found = {}
    for path in sorted((root / FOLDER).rglob("*.md")):
        try:
            head = _head(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if head:
            found[head[1].get("name", path.stem).strip("\"'")] = (path, head[1])
    return found


def without_tools(root: Path) -> list[str]:
    """The subagents of this project that load every tool."""
    return [name for name, (_, keys) in definitions(root).items() if "tools" not in keys]


def _group(tool: str) -> str:
    """The tools of one MCP server count as one."""
    return "__".join(tool.split("__")[:2]) if tool.startswith("mcp__") else tool


def runs(records: list[dict]) -> list[dict]:
    """One record per subagent, from the calls of `measure`."""
    from .measure import cost, price

    by_id: dict[tuple, list[dict]] = {}
    for record in records:
        if record["side"] and record.get("agent"):
            by_id.setdefault((record["session"], record["agent"]), []).append(record)
    found = []
    for calls in by_id.values():
        calls.sort(key=lambda r: r["when"])
        first, models = calls[0], [c["model"] for c in calls]
        start = transcript.context_size(first)
        rate = price(first["model"])
        found.append({
            "kind": next((c["kind"] for c in calls if c["kind"]), "unknown"),
            "model": max(set(models), key=models.count), "calls": len(calls), "start": start,
            "cost": sum(map(cost, calls)),
            # written once, and read in every later call
            "start_cost": rate[0] * start * (1.25 + rate[1] * (len(calls) - 1)) / 1e6,
            "tools": {_group(tool) for call in calls for tool in call["tools"]}})
    return found


def _middle(values: list[int]) -> int:
    return sorted(values)[len(values) // 2]


def tools_for(mine: list[dict]) -> tuple[list[str], list[str]]:
    """(the tools to allow, the ones that were used in a few runs only)"""
    count: dict[str, int] = {}
    for run in mine:
        for tool in run["tools"]:
            if tool[:1].isupper() or tool.startswith("mcp__"):  # a model can also call a tool that is none
                count[tool] = count.get(tool, 0) + 1
    for tool in GIVEN:
        count.pop(tool, None)
    keep = {*BASE, *(tool for tool, n in count.items() if n >= OFTEN * len(mine))}
    if EDITS & set(count):
        keep |= EDITS
    return sorted(keep, key=lambda t: (t.startswith("mcp__"), t)), sorted(set(count) - keep)


def report(records: list[dict], root: Path, launcher: str = "frugly") -> list[str]:
    from .measure import cost, price

    found, total = runs(records), sum(map(cost, records))
    if not found or not total:
        return ["No subagent ran in this project yet."]
    groups: dict[tuple[str, str], list[dict]] = {}
    for run in found:
        groups.setdefault((run["kind"], run["model"]), []).append(run)
    spent = sum(run["cost"] for run in found)
    lines = [f"Subagents: {len(found):,} runs, {sum(r['calls'] for r in found) / len(records):.0%} of the calls and "
             f"{spent / total:.0%} of the cost of this project, at API prices.", "",
             f"{'subagent':28}{'model':18}{'runs':>6}{'starts with':>13}{'cost':>8}{'of it, the start':>18}"]
    rows = sorted(groups.items(), key=lambda item: -sum(r["cost"] for r in item[1]))
    for (kind, model), mine in rows[:15]:  # the largest first
        lines.append(f"{kind[:27]:28}{model.removeprefix('claude-')[:17]:18}{len(mine):6,}"
                     f"{_middle([r['start'] for r in mine]):13,}{sum(r['cost'] for r in mine) / total:8.1%}"
                     f"{sum(r['start_cost'] for r in mine) / total:18.1%}")
    if len(rows) > 15:
        lines.append(f"... {len(rows) - 15} more")

    kinds: dict[str, list[dict]] = {}
    for run in found:
        kinds.setdefault(run["kind"], []).append(run)
    slim = []
    for name in without_tools(root):
        mine = kinds.get(name, [])
        start = _middle([r["start"] for r in mine]) if mine else 0
        if start > LARGE_START:
            slim.append((sum(r["start_cost"] for r in mine) / total * (1 - SLIM_START / start), name, start))
    if slim:
        slim.sort(reverse=True)
        lines += ["", "Smaller start: these load every tool and the list of all skills, because their file has no "
                      f"`tools` line. With one, a subagent started with about {SLIM_START // 1000}k tokens in our "
                      "sessions.",
                  *[f"  {name}: starts with {start:,}; up to {saved:.1%} of the cost. "
                    f"Try: {launcher} agents --slim {name} --dry-run" for saved, name, start in slim[:8]]]
    opus = [run for run in found if "opus" in run["model"]]
    if opus:
        share = sum(r["cost"] for r in opus)
        less = sum(r["cost"] * (1 - price("claude-sonnet-5-6")[0] / price(r["model"])[0]) for r in opus)
        lines += ["", f"Model: subagents on Opus are {share / total:.0%} of the cost. The same tokens at the price of "
                      f"the newest Sonnet: about {less / total:.0%} less in total. The answers can get worse, so try "
                      "it with one kind of work first.",
                  "  The `model` line in the file of a subagent sets it. The main agent can ask for another model in a "
                  "call, so also look at your own rules."]
    return lines


# --- a smaller start ------------------------------------------------------------------------------

def slim(root: Path, name: str, records: list[dict], tools: str | None, config: Config,
         dry_run: bool = False) -> list[str]:
    """Write a `tools` line into the file of a subagent, with the tools that it really used."""
    from .files import FileError, apply, describe, read_text
    from . import banner
    from .generate import is_generated

    known = definitions(root)
    if name not in known:
        raise FileError(f"{FOLDER} defines no subagent {name!r}. It has: {', '.join(known) or 'none'}. A built-in one "
                        "has no file to change.")
    path, more = known[name][0], []
    if is_generated(path):
        path = root / config["generate"]["source"] / "agents" / f"{name}.md"
        more = [f"Now run: {config.launcher} generate"]
    text = read_text(path)
    head = _head(text)
    if not head:
        raise FileError(f"{path} has no block between two --- lines at its top. Nothing was changed.")
    if "tools" in head[1]:
        raise FileError(f"{path} has a tools line already: {head[1]['tools'] or 'a list'}. Change it by hand.")
    if tools:
        allowed, rare = [t.strip() for t in tools.split(",") if t.strip()], []
        if not allowed or any(not re.fullmatch(r"[\w*().:/ -]+", tool) for tool in allowed):
            raise FileError(f"--tools takes names with commas, such as 'Read, Grep, Bash', got {tools!r}")
    else:
        mine = [run for run in runs(records) if run["kind"] == name]
        if not mine:
            raise FileError(f"{name} never ran here, so nobody knows which tools it needs. Name them: --tools "
                            f"'{', '.join(BASE)}'")
        allowed, rare = tools_for(mine)
        more.insert(0, f"These are the tools that it used in at least {OFTEN:.0%} of its {len(mine)} runs, and the "
                       "basic ones.")
    lines = text.splitlines(keepends=True)
    lines.insert(head[0], f"tools: {', '.join(allowed)}\n")
    line = banner.foreign(path)
    if line:
        done = [f"Your own generator writes {path.relative_to(root).as_posix()} (it says: {line!r}), so frugly did not "
                "change it. Add the next line to its source, in the form that your generator reads, and run that:"]
    else:
        done = describe(apply([(path, "".join(lines))], dry_run))
    if "Skill" in allowed:
        more.append("Skill also loads the list of all your skills at the start, about 11k tokens in our test. Leave it "
                    "out when the skills that this subagent needs are in the `skills` lines of its file.")
    if rare:
        more.append(f"Left out, because few runs used them: {', '.join(rare)}. To keep one, give the whole list "
                    "with --tools.")
    return [*done, f"tools: {', '.join(allowed)}", *more,
            "With that line it can use nothing else. New sessions see it after your generator ran." if line else
            "It can use nothing else from now on. New sessions use the changed file."]
