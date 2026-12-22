"""Read a Codex transcript in the form of a Claude Code one.

Codex does not promise that this format stays the same. An entry that is not understood is skipped, so a
change there turns a hook quiet, and does not break a session.
"""
from __future__ import annotations

import json
import re

CACHE_SECONDS = 1800  # not in the transcript; in past sessions the cache was gone after 30 minutes

_CMD = re.compile(r"\bcmd[\"']?\s*:\s*(\"(?:\\.|[^\"\\])*\")")
_CONTINUES = re.compile(r"\b(?:session_id|cell_id)[\"']?\s*:\s*[\"']?(\d+)")
_STARTED = re.compile(r"(?:session ID|cell ID|\"session_id\":)\s*(\d+)")
_STATUS = re.compile(r"Process exited with code (-?\d+)|\"exit_code\":\s*(-?\d+)|^Exit code: (-?\d+)", re.M)
_HEAD = re.compile(
    r"\A(?:Chunk ID|Script |Wall time|Process |Original token count|Exit code).*?^Output:\n", re.S | re.M)


def _command(payload: dict) -> str:
    """The shell command of a call: an argument, or inside the script of a code call."""
    text = payload.get("arguments") or payload.get("input")
    if not isinstance(text, str):
        return ""
    if payload.get("type") == "function_call":
        try:
            given = json.loads(text)
        except ValueError:
            return ""
        given = given if isinstance(given, dict) else {}
        command = given.get("cmd") or given.get("command") or ""
        return " ".join(map(str, command[-1:])) if isinstance(command, list) else str(command)
    found = []
    for quoted in _CMD.findall(text):
        try:
            found.append(json.loads(quoted))
        except ValueError:
            continue
    return "\n".join(found)


def _text(output) -> str:
    if isinstance(output, list):
        return "\n".join(str(part.get("text") or "") for part in output if isinstance(part, dict))
    return output if isinstance(output, str) else ""


def _plain(body: str) -> str:
    """The output itself, where a code call printed the whole result as JSON."""
    lines = []
    for line in body.splitlines():
        if line.startswith("{") and '"output"' in line:
            try:
                line = str(json.loads(line).get("output", line))
            except (ValueError, AttributeError):
                pass
        lines.append(line)
    return "\n".join(lines)


def _result(output) -> tuple[str, bool, bool]:
    """(text, failed, status known)"""
    text = _text(output)
    codes = [int(next(filter(None, groups))) for groups in _STATUS.findall(text)]
    body = _plain(_HEAD.sub("", text))
    if any(codes):
        return f"Exit code {next(filter(None, codes))}\n{body}", True, True
    return body, False, bool(codes)


def entries(lines):
    running: dict[str, str] = {}  # a command that did not end yet: its session, and what it runs
    commands: dict[str, str] = {}
    number = 0
    for entry in lines:
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            continue
        kind, when, call = payload.get("type"), entry.get("timestamp"), str(payload.get("call_id"))
        if entry.get("type") == "compacted":
            yield {"type": "system", "subtype": "compact_boundary"}
        elif kind == "token_count":
            last = (payload.get("info") or {}).get("last_token_usage")
            if isinstance(last, dict):
                number += 1
                cached = last.get("cached_input_tokens") or 0
                yield {"type": "assistant", "timestamp": when, "message": {"id": f"call-{number}", "usage": {
                    "input_tokens": (last.get("input_tokens") or 0) - cached,
                    "cache_read_input_tokens": cached, "output_tokens": last.get("output_tokens") or 0}}}
        elif kind in ("function_call", "custom_tool_call"):
            command = _command(payload)
            if not command:  # it asks for more output of a command that was started before
                known = _CONTINUES.search(str(payload.get("arguments") or payload.get("input") or ""))
                command = running.get(known.group(1), "") if known else ""
            commands[call] = command
            yield {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "id": call, "input": {"command": command}}]}}
        elif kind in ("function_call_output", "custom_tool_call_output"):
            body, failed, known = _result(payload.get("output"))
            started = None if known else _STARTED.search(_text(payload.get("output"))[:400])
            if started and commands.get(call):
                running[started.group(1)] = commands[call]
                body = "running in background"
            yield {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": call, "content": body, "is_error": failed,
                 "status_unknown": not known}]}}
