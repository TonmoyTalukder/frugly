"""The calculations behind docs/measurements.md, on the Claude Code sessions of this machine.

    python3 scripts/research/calculations.py [subagents|window|stages|output|share] [--project PART-OF-A-NAME]

It reads the transcripts, prints totals only, and sends nothing. Costs are API prices. These are models with
assumptions, written down below, and no tests: they cannot show whether an answer gets better or worse.
"""
from __future__ import annotations

import argparse
import bisect
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from frugly import config, measure, transcript, trim
from frugly.shell import commands, is_piped

COMPACTS_BELOW = 33_000  # Claude Code compacts this far below the window
SUMMARY = 6_000          # tokens of a summary, at the price of an answer
READ_AGAIN = 8_000       # tokens that the agent reads again after a compaction
NEW_START = 60_000       # a new subagent, before it does anything
LOOK_UP, STEP = 3_500, 2_400  # tokens that a look-up of a new subagent adds, and a step of the work
ASKING = 0.06            # dollars: one more step of the main agent, for the choice
LARGE = 150_000          # subagents.min_context
READS = re.compile(r"^(?:sed|cat|head|tail|nl|awk|bat)\b", re.M)
GIT = re.compile(r"^git\s+(?:-\S+\s+\S+\s+)?(?:diff|show|log)", re.M)
SETTINGS = config.build(Path("/"), {})


def read(path: Path) -> dict:
    """The calls of one transcript, in order, with None for a compaction, and what its tools printed."""
    calls, order, found = {}, [], {"side": "subagents" in path.parts, "path": path, "user": set(), "sent": [],
                                   "tools": {}, "output": []}
    said, model, shell = False, "", {}
    for entry in transcript._lines(str(path)):
        if entry.get("isSidechain") and not found["side"]:
            continue
        when, message = transcript.timestamp(entry.get("timestamp")), entry.get("message")
        if entry.get("subtype") == "compact_boundary":
            order.append(None)
        if not isinstance(message, dict) or when is None:
            continue
        content = message.get("content")
        parts = [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []
        if entry.get("type") == "user" and not entry.get("isMeta") and not entry.get("isCompactSummary"):
            said = said or isinstance(content, str) or any(p.get("type") == "text" for p in parts)
        usage, key = transcript.usage_of(entry), message.get("id")
        if usage and key:
            model = str(message.get("model") or "")
            if key not in calls:
                calls[key] = {"id": key, "when": when, "model": model, "hour": 0, "tools": set(),
                              "life": transcript.cache_seconds(usage) or 300, **dict.fromkeys(measure.FIELDS, 0)}
                order.append(calls[key])
                if said:
                    found["user"].add(key)
                said = False
            call, written = calls[key], usage.get("cache_creation")
            for field in measure.FIELDS:
                call[field] = max(call[field], usage.get(field) or 0)
            if isinstance(written, dict):
                call["hour"] = max(call["hour"], written.get("ephemeral_1h_input_tokens") or 0)
        for part in parts:
            given = part.get("input") if isinstance(part.get("input"), dict) else {}
            if part.get("type") == "tool_use":
                found["tools"].setdefault(part.get("id"), [when, None])
                if usage and key:
                    calls[key]["tools"].add(part.get("id"))
                if part.get("name") == "SendMessage":
                    found["sent"].append((part.get("id"), when, str(given.get("to"))))
                elif part.get("name") == "Bash":
                    shell[part.get("id")] = str(given.get("command") or "")
            elif part.get("type") == "tool_result":
                name = part.get("tool_use_id")
                if name in found["tools"]:
                    found["tools"][name][1] = when
                if name in shell:
                    text = transcript.text_of(part.get("content"))
                    found["output"].append((name, when, model, *looked_at(shell[name], text, part.get("is_error"))))
    for call in calls.values():
        call["context"], call["usd"] = transcript.context_size(call), measure.cost(call)
    found["order"] = order
    return found


def looked_at(command: str, text: str, failed) -> tuple:
    """(characters, kind of command, is it a check, is it in a pipe, would the trim change it)."""
    line, check = commands(command), SETTINGS.is_check(command)
    kind = ("check" if check else "git diff, show, log" if GIT.search(line) else "reads a file" if READS.search(line)
            else "other")
    profile = None if failed else trim.profile_for(command, SETTINGS)
    kept = trim.filter_text(profile, text)[0] if profile else text
    return len(text), kind, check, is_piped(command), len(text) - len(kept) > 120


def sessions(project: str) -> list[dict]:
    """Every thread. A resumed session copies earlier calls, so each call counts once."""
    base = measure.transcripts_dir()
    files = [p for p in base.rglob("*.jsonl") if project in p.relative_to(base).parts[0]]
    files.sort(key=lambda p: -p.stat().st_size)
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        found = [t for t in pool.map(read, files, chunksize=4) if any(t["order"])]
    found.sort(key=lambda t: next(c["when"] for c in t["order"] if c))
    seen: set = set()
    for thread in found:
        thread["all"], thread["order"] = [c for c in thread["order"] if c], [
            c for c in thread["order"] if c is None or not (c["id"] in seen or seen.add(c["id"]))]
    return [t for t in found if any(t["order"])]


def total(threads: list[dict]) -> float:
    return sum(c["usd"] for t in threads for c in t["order"] if c)


def rates(call: dict, side: bool) -> tuple[float, float, float]:
    """Dollars for a token: input, share for a cache read, factor for a cache write."""
    rate, read_share = measure.price(call["model"])
    return rate / 1e6, read_share, 1.25 if side else 2


def play(threads: list[dict], window: int, again: int = READ_AGAIN, stage: int = 0) -> tuple[float, int]:
    """The cost of the same steps, compacted at another size, and also at each message of the user above `stage`."""
    after = {}
    for side in (False, True):
        first = [b for t in threads if t["side"] == side for a, b in zip(t["order"], t["order"][1:], strict=False)
                 if a is None and b and b["context"] < 200_000] or [
                     {"context": 100_000, "cache_creation_input_tokens": 60_000}]
        after[side] = median(c["context"] for c in first), median(c["cache_creation_input_tokens"] for c in first)
    limit, spent, count = window - COMPACTS_BELOW, 0.0, 0
    for thread in threads:
        size = before = None
        left, written = after[thread["side"]]
        for call in thread["order"]:
            if call is None:
                before = None
                continue
            rate, share, write = rates(call, thread["side"])
            smaller = rate * (5 * SUMMARY + write * (written + again) + share * (left - written))
            if stage and size is not None and size >= stage and call["id"] in thread["user"]:
                spent, count, size = spent + rate * share * size + smaller, count + 1, left + again
            if size is None:
                size, spent = call["context"], spent + call["usd"]
            else:
                grown = max(0, call["context"] - before) if before is not None else 0
                spent += rate * (write * grown + share * size + 5 * call["output_tokens"])
                size += grown
            before = call["context"]
            if size >= limit:
                spent, count, size = spent + rate * share * size + smaller, count + 1, left + again
    return spent, count


def window(threads: list[dict]) -> None:
    print("The same work with another compaction window, against 300k. Nothing read again, or 8,000 tokens:")
    base = {again: play(threads, 300_000, again) for again in (0, READ_AGAIN)}
    for size in (150, 200, 250, 300, 400, 500, 1000):
        cells = [play(threads, size * 1000, again) for again in base]
        print(f"  {size:>5}k" + "".join(f"{spent / base[again][0] - 1:>+9.1%} ({count})"
                                        for again, (spent, count) in zip(base, cells, strict=True)))


def stages(threads: list[dict]) -> None:
    print("Compacting at each message of the user above a size, with a window of 300k:")
    base = play(threads, 300_000)[0]
    for size in (120, 150, 200, 230):
        spent, count = play(threads, 300_000, stage=size * 1000)
        print(f"  {size}k {spent / base - 1:+.1%} ({count} compactions)")


def subagents(threads: list[dict]) -> None:
    whole, agents, seen, cases = total(threads), {}, set(), []
    for thread in threads:
        if thread["side"] and thread["path"].stem.startswith("agent-"):
            agents[thread["path"].stem[6:]] = thread
    for thread in threads:
        for name, when, to in thread["sent"]:
            agent = agents.get(to)
            if name in seen or not agent:
                continue
            seen.add(name)
            calls = agent["all"]
            i = bisect.bisect_right([c["when"] for c in calls], when)
            if not 0 < i < len(calls) or when - calls[i - 1]["when"] <= calls[i - 1]["life"] \
                    or calls[i - 1]["context"] < LARGE:
                continue
            waits = any(calls[i - 1]["when"] <= a <= when and (b is None or b > when)
                        for a, b in agent["tools"].values())
            work = [calls[i]]
            for call in calls[i + 1:]:
                if call["when"] - work[-1]["when"] > 300:
                    break
                work.append(call)
            cases.append((waits, work))
    speaks = [work for waits, work in cases if not waits]
    print(f"Messages to a subagent above {LARGE:,} tokens whose cache was gone: {len(cases)}")
    print(f"  a tool was still running, so frugly says nothing: {len(cases) - len(speaks)}")
    print(f"  frugly would hold the message once: {len(speaks)}")
    print("A new subagent instead, by the look-ups it needs. Saved, of the whole cost:")
    for count in (5, 10, 15, 20):
        line = f"  {count:>3} look-ups"
        for name, group in (("all", [w for _, w in cases]), ("where frugly speaks", speaks)):
            saved = cheaper = 0
            for work in group:
                rate, share, write = rates(work[0], True)
                size, new = NEW_START, rate * write * NEW_START
                for _ in range(count):
                    new, size = new + rate * (share * size + write * LOOK_UP + 5 * 300), size + LOOK_UP
                for _ in work:
                    new, size = new + rate * (share * size + write * STEP), size + STEP
                old = sum(c["usd"] - 5 * rate * c["output_tokens"] for c in work)
                saved, cheaper = saved + old - new - ASKING, cheaper + (old > new)
            line += f"   {name}: {saved / whole:+.2%}, cheaper in {cheaper} of {len(group)}"
        print(line)
    print(f"  Asked, and sent to the old one again each time: {-ASKING * len(speaks) / whole:+.2%}")


def output(threads: list[dict]) -> None:
    seen, groups, trims = set(), {}, Counter()
    calls = Counter((t["side"], c["model"]) for t in threads for c in t["order"] if c)
    for thread in threads:
        for name, _, model, size, kind, check, piped, trimmed in thread["output"]:
            if name in seen:
                continue
            seen.add(name)
            groups.setdefault((thread["side"], model), []).append((size, kind))
            trims.update({"checks": check, "in a pipe": check and piped, "the trim would change": trimmed})
    print("Characters that shell commands printed, by model:")
    for (side, model), rows in sorted(groups.items(), key=lambda item: -sum(r[0] for r in item[1])):
        size = sum(r[0] for r in rows)
        if len(rows) < 100 or not size:
            continue
        kinds = Counter()
        for chars, kind in rows:
            kinds[kind] += chars
        print(f"  {'subagents' if side else 'main':10}{model:28}{size / calls[side, model]:>8,.0f} for each call; "
              + ", ".join(f"{kind} {chars / size:.0%}" for kind, chars in kinds.most_common(3))
              + f"; a limit of 12,000 for each command would cut {sum(max(0, r[0] - 12_000) for r in rows) / size:.0%}")
    print("Tests, builds and lint:", dict(trims))


def share(threads: list[dict]) -> None:
    whole, side = total(threads), [t for t in threads if t["side"]]
    calls = [c for t in side for c in t["order"] if c]
    written = carried = 0.0
    for thread in side:
        mine = [c for c in thread["order"] if c]
        rate, read_share, write = rates(mine[0], True)
        written += rate * write * mine[0]["cache_creation_input_tokens"]
        carried += rate * read_share * mine[0]["context"] * (len(mine) - 1)
    print(f"${whole:,.0f} at API prices, {sum(1 for t in threads for c in t['order'] if c):,} calls")
    if calls:
        used = [len(c["tools"]) for c in calls if c["tools"]]
        print(f"Subagents: {total(side) / whole:.0%} of the cost, {len(calls):,} calls")
        print(f"  their size at the start, read again in every step: {carried / whole:.1%}, "
              f"median {median(next(c for c in t['order'] if c)['context'] for t in side):,.0f} tokens")
        print(f"  and written once: {written / whole:.1%}")
        print(f"  steps with one tool only, of those with tools: {sum(n == 1 for n in used) / max(1, len(used)):.0%}")


PARTS = {"share": share, "subagents": subagents, "window": window, "stages": stages, "output": output}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("part", nargs="?", choices=PARTS)
    parser.add_argument("--project", default="", help="part of the name of the project's folder")
    args = parser.parse_args()
    data = sessions(args.project)
    if not data:
        sys.exit("no transcripts found")
    for name in [args.part] if args.part else PARTS:
        PARTS[name](data)
        print()
