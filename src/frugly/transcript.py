"""Read a transcript: context size, model calls and tool results."""
from __future__ import annotations

import json
from datetime import datetime


def is_copy(entry: dict) -> bool:
    """Claude Code also keeps the requests it sent. They repeat old messages, so an old tool call or an old failing
    test would count as a new one."""
    return str(entry.get("type")).startswith("api-request")


def _lines(path: str):
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and not is_copy(entry):
                yield entry


def is_codex(path) -> bool:
    """Whether Codex wrote this transcript. Its first line describes the session."""
    try:
        return next(_lines(path), {}).get("type") == "session_meta"
    except (OSError, TypeError):
        return False


def is_unattended(path) -> bool:
    """Whether `codex exec` started the session: nobody would see that a prompt was held."""
    try:
        payload = next(_lines(path), {}).get("payload")
    except (OSError, TypeError):
        return False
    return isinstance(payload, dict) and payload.get("source") == "exec"


def read(path: str) -> list[dict]:
    """The main thread's entries. A line that is not JSON is skipped. A Codex transcript is given in
    the same form."""
    if is_codex(path):
        from .codex import entries
        return list(entries(_lines(path)))
    return [entry for entry in _lines(path) if not entry.get("isSidechain")]


def cache_seconds(usage: dict) -> int | None:
    """How long the prompt cache lives, from the call that wrote to it. An API key and a subscription
    differ, and Claude Code records which one was used."""
    written = usage.get("cache_creation")
    if not isinstance(written, dict):
        return None
    if written.get("ephemeral_1h_input_tokens"):
        return 3600
    return 300 if written.get("ephemeral_5m_input_tokens") else None


def usage_of(entry: dict) -> dict | None:
    """The usage block of a real model call, or None."""
    msg = entry.get("message")
    if entry.get("type") != "assistant" or not isinstance(msg, dict):
        return None
    usage = msg.get("usage")
    return usage if isinstance(usage, dict) and msg.get("model") != "<synthetic>" else None


def context_size(usage: dict) -> int:
    return sum(usage.get(k) or 0 for k in
               ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def latest_context(path, tail: int = 2_000_000) -> int:
    """The context of the main thread at its latest call, from the end of the file. 0 when it is not there."""
    try:
        with open(path, "rb") as fh:
            fh.seek(max(0, fh.seek(0, 2) - tail))
            lines = fh.read().splitlines()
    except (OSError, TypeError):
        return 0
    for line in reversed(lines):
        if b'"usage"' not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        usage = usage_of(entry) if isinstance(entry, dict) and not entry.get("isSidechain") else None
        if usage:
            return context_size(usage)
    return 0


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text") or "" for c in content if isinstance(c, dict))
    return ""


def timestamp(value) -> float | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
