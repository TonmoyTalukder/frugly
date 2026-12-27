"""Measure token use from the transcripts Claude Code keeps on this machine.

It reads usage numbers only, prints totals only, and sends nothing anywhere.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from .transcript import context_size, timestamp, usage_of

# Dollars for a million input tokens, and the price of a cache read as a share of that. From the pricing page of
# the Claude API on 23 December 2026. A write costs 1.25 times the input price, or 2 times for one hour, and an
# answer 5 times.
PRICES = {
    "claude-fable-5-2": (8, 0.025), "claude-fable-5-1": (10, 0.025), "claude-fable-5": (10, 0.1),
    "claude-opus-5-6": (4, 0.05), "claude-opus-5-5": (4, 0.05), "claude-opus": (5, 0.1),
    "claude-sonnet-5-6": (2, 0.05), "claude-sonnet-5-5": (2, 0.05), "claude-sonnet-5": (2, 0.1),
    "claude-sonnet": (3, 0.1), "claude-haiku-5-5": (0.1, 0.1), "claude-haiku": (1, 0.1),
}
FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")


def price(model: str) -> tuple[float, float]:
    """(dollars for a million input tokens, share for a cache read). An unknown model counts as the newest Opus."""
    fits = [name for name in PRICES if model.startswith(name)]
    return PRICES[max(fits, key=len)] if fits else PRICES["claude-opus-5-6"]


def cost(record: dict) -> float:
    """What one call costs in dollars at API prices."""
    rate, read = price(record["model"])
    if record["model"].startswith("claude-haiku-5-5") and context_size(record) > 100_000:
        rate *= 5
    written, hour = record["cache_creation_input_tokens"], record["hour"]
    return rate * (record["input_tokens"] + read * record["cache_read_input_tokens"] + 2 * hour
                   + 1.25 * (written - hour) + 5 * record["output_tokens"]) / 1e6


def transcripts_dir() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "projects"


def project_folder(root: Path) -> str:
    """The folder name Claude Code gives a project."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(root))


def calls(folders: list[Path]) -> dict[str, dict]:
    """One record per model call. A call spans several lines that repeat its usage, and a
    resumed session copies earlier lines, so the message id is the key."""
    found: dict[str, dict] = {}
    for folder in folders:
        for path in folder.rglob("*.jsonl"):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        if '"usage"' in line:
                            _add(found, line, path.stem)
            except OSError:
                continue
    return found


def _add(found: dict[str, dict], line: str, session: str) -> None:
    try:
        entry = json.loads(line)
    except ValueError:
        return
    usage = usage_of(entry) if isinstance(entry, dict) else None
    if not usage:
        return
    key, when = entry["message"].get("id"), timestamp(entry.get("timestamp"))
    if not key or when is None:
        return
    record = found.setdefault(key, {
        "when": when, "side": bool(entry.get("isSidechain")),
        "session": entry.get("sessionId") or session, "model": str(entry["message"].get("model") or ""),
        "agent": entry.get("agentId"), "kind": entry.get("attributionAgent"), "tools": set(), "uses": set(),
        "hour": 0,
        **dict.fromkeys(FIELDS, 0)})
    for field in FIELDS:  # a later line of the same call can hold the final counts
        record[field] = max(record[field], usage.get(field) or 0)
    written = usage.get("cache_creation")
    if isinstance(written, dict):
        record["hour"] = max(record["hour"], written.get("ephemeral_1h_input_tokens") or 0)
    content = entry["message"].get("content")
    for part in content if isinstance(content, list) else ():
        if isinstance(part, dict) and part.get("type") == "tool_use":
            record["tools"].add(str(part.get("name")))
            record["uses"].add(part.get("id"))  # each tool use has a line of its own, and copies repeat it


def _uses(records: list[dict]) -> int:
    return sum(len(r["uses"]) for r in records)


def by_model(records: list[dict]) -> list[dict]:
    """The same numbers for each model, the main thread and the subagents apart, the most expensive first."""
    groups: dict[tuple[str, bool], list[dict]] = {}
    for record in records:
        groups.setdefault((record["model"], record["side"]), []).append(record)
    whole, found = sum(map(cost, records)), []
    for (model, side), mine in groups.items():
        spent, uses = sum(map(cost, mine)), _uses(mine)
        found.append({"model": model, "subagents": side, "calls": len(mine), "tool_uses": uses,
                      "cost": round(spent, 2), "share": round(spent / whole, 4) if whole else 0.0,
                      "cost_per_call": round(spent / len(mine), 4),
                      "cost_per_tool_use": round(spent / uses, 4) if uses else None})
    return sorted(found, key=lambda row: -row["cost"])


def summarise(records: list[dict]) -> dict:
    total = {field: sum(r[field] for r in records) for field in FIELDS}
    main = sorted(context_size(r) for r in records if not r["side"])
    side = [context_size(r) for r in records if r["side"]]
    spent, spent_side = sum(map(cost, records)), sum(cost(r) for r in records if r["side"])
    return {
        "cost": round(spent, 2),
        "main_cost": round(spent - spent_side, 2),
        "subagent_cost": round(spent_side, 2),
        "cost_per_call": round(spent / len(records), 4) if records else 0.0,
        "cost_per_tool_use": round(spent / _uses(records), 4) if _uses(records) else 0.0,
        "tool_uses": _uses(records),
        "calls": len(records),
        "main_calls": len(main),
        "subagent_calls": len(side),
        "sessions": len({r["session"] for r in records}),
        "days": len({datetime.fromtimestamp(r["when"]).date() for r in records}),
        "context_mean": sum(main) // len(main) if main else 0,
        "subagent_context_mean": sum(side) // len(side) if side else 0,
        "context_median": main[len(main) // 2] if main else 0,
        "context_p90": main[int(len(main) * 0.9)] if main else 0,
        "tokens_per_call": sum(total.values()) // len(records) if records else 0,
        "writes_per_call": total["cache_creation_input_tokens"] // len(records) if records else 0,
        **total,
        "models": by_model(records),
    }


def report(records: list[dict], split: float | None) -> dict[str, dict]:
    if split is None:
        return {"all": summarise(records)}
    return {"before": summarise([r for r in records if r["when"] < split]),
            "after": summarise([r for r in records if r["when"] >= split])}


ROWS = (
    ("cost", "Cost at API prices, dollars"), ("main_cost", "  main thread"), ("subagent_cost", "  subagents"),
    ("cost_per_call", "Cost per call, dollars"), ("cost_per_tool_use", "Cost per tool use, dollars"),
    ("calls", "Model calls"), ("main_calls", "  main thread"), ("subagent_calls", "  subagents"),
    ("tool_uses", "Tool uses"), ("sessions", "Sessions"), ("days", "Active days"),
    ("tokens_per_call", "Tokens per call"),
    ("writes_per_call", "Cache writes per call"), ("context_mean", "Average context, main thread"),
    ("subagent_context_mean", "Average context, subagents"), ("context_median", "Median context, main thread"),
    ("context_p90", "90th percentile, main thread"), ("input_tokens", "Uncached input"),
    ("cache_read_input_tokens", "Cache reads"), ("cache_creation_input_tokens", "Cache writes"),
    ("output_tokens", "Output"),
)


def table(result: dict[str, dict]) -> str:
    names = list(result)
    lines = [f"{'':30}" + "".join(f"{n:>16}" for n in names)]
    for key, label in ROWS:
        form = "16,.4f" if key.startswith("cost_per") else "16,.2f" if "cost" in key else "16,"
        lines.append(f"{label:30}" + "".join(f"{result[n][key]:>{form}}" for n in names))
    return "\n".join(lines)


MOVED = 0.2  # from this share of the cost on, a change of the model hides everything else
SMALL = 0.01  # a model with less of the cost than this, before and after, is left out of the table


def _shares(summary: dict) -> dict[str, float]:
    found: dict[str, float] = {}
    for row in summary["models"]:
        found[row["model"]] = found.get(row["model"], 0) + row["share"]
    return found


def _names(shares: dict[str, float]) -> str:
    first = sorted(shares.items(), key=lambda item: -item[1])[:3]
    return ", ".join(f"{name.removeprefix('claude-')} {share:.0%}" for name, share in first if share >= SMALL)


def moved(result: dict[str, dict]) -> str:
    """What to know when other models did the work after the date than before. Empty when they are the same."""
    if set(result) != {"before", "after"} or not all(result[name]["cost"] for name in result):
        return ""
    before, after = _shares(result["before"]), _shares(result["after"])
    share = 1 - sum(min(part, after.get(name, 0)) for name, part in before.items())
    if share < MOVED:
        return ""
    return (f"The models changed: {share:.0%} of the cost moved to other models. Before: {_names(before)}. After: "
            f"{_names(after)}. So the columns above compare models, and not what you changed on this date. Compare a "
            "model with itself, in the rows that have both numbers.")


def models_table(result: dict[str, dict]) -> str:
    """Each model with itself: calls, cost per call and cost per tool use."""
    names, sides = list(result), {name: {(row["model"], row["subagents"]): row for row in summary["models"]}
                                  for name, summary in result.items()}
    keys = {key: max(side[key]["share"] for side in sides.values() if key in side)
            for side in sides.values() for key in side}
    parts = (("calls", "calls", "{:,}"), ("cost_per_call", "$ per call", "{:.4f}"),
             ("cost_per_tool_use", "$ per tool use", "{:.4f}"))
    wide = 10 * len(names)
    lines = [f"{'By model':30}" + "".join(f"{title:>{max(wide, 16)}}" for _, title, _ in parts)]
    if len(names) > 1:
        lines.append(" " * 30 + "".join(f"{name:>10}" for _ in parts for name in names))
    for key in sorted((k for k, share in keys.items() if share >= SMALL), key=lambda k: (k[1], -keys[k])):
        label = f"{key[0].removeprefix('claude-')[:18]}, {'subagents' if key[1] else 'main'}"
        cells = ""
        for field, _, form in parts:
            values = [sides[name].get(key, {}).get(field) for name in names]
            cells += "".join(f"{'-' if v is None else form.format(v):>{10 if len(names) > 1 else 16}}" for v in values)
        lines.append(f"{label:30}{cells}")
    return "\n".join(lines)
