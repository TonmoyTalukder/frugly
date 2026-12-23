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
        "agent": entry.get("agentId"), "kind": entry.get("attributionAgent"), "tools": set(), "hour": 0,
        **dict.fromkeys(FIELDS, 0)})
    for field in FIELDS:  # a later line of the same call can hold the final counts
        record[field] = max(record[field], usage.get(field) or 0)
    written = usage.get("cache_creation")
    if isinstance(written, dict):
        record["hour"] = max(record["hour"], written.get("ephemeral_1h_input_tokens") or 0)
    content = entry["message"].get("content")
    record["tools"].update(str(part.get("name")) for part in (content if isinstance(content, list) else ())
                           if isinstance(part, dict) and part.get("type") == "tool_use")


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
    }


def report(records: list[dict], split: float | None) -> dict[str, dict]:
    if split is None:
        return {"all": summarise(records)}
    return {"before": summarise([r for r in records if r["when"] < split]),
            "after": summarise([r for r in records if r["when"] >= split])}


ROWS = (
    ("cost", "Cost at API prices, dollars"), ("main_cost", "  main thread"), ("subagent_cost", "  subagents"),
    ("cost_per_call", "Cost per call, dollars"),
    ("calls", "Model calls"), ("main_calls", "  main thread"), ("subagent_calls", "  subagents"),
    ("sessions", "Sessions"), ("days", "Active days"), ("tokens_per_call", "Tokens per call"),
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
        form = "16,.4f" if key == "cost_per_call" else "16,.2f" if "cost" in key else "16,"
        lines.append(f"{label:30}" + "".join(f"{result[n][key]:>{form}}" for n in names))
    return "\n".join(lines)
