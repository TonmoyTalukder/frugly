"""Measure token use from the transcripts Claude Code keeps on this machine.

It reads usage numbers only, prints totals only, and sends nothing anywhere.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .transcript import context_size, timestamp, usage_of

FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")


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
        "session": entry.get("sessionId") or session, **dict.fromkeys(FIELDS, 0)})
    for field in FIELDS:  # a later line of the same call can hold the final counts
        record[field] = max(record[field], usage.get(field) or 0)


def summarise(records: list[dict]) -> dict:
    total = {field: sum(r[field] for r in records) for field in FIELDS}
    main = sorted(context_size(r) for r in records if not r["side"])
    side = [context_size(r) for r in records if r["side"]]
    return {
        "calls": len(records),
        "main_calls": len(main),
        "subagent_calls": len(side),
        "sessions": len({r["session"] for r in records}),
        "days": len({datetime.fromtimestamp(r["when"], timezone.utc).date() for r in records}),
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
        lines.append(f"{label:30}" + "".join(f"{result[n][key]:>16,}" for n in names))
    return "\n".join(lines)
