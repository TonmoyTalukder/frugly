"""`frugly mcp`: the graph for assistants that speak the Model Context Protocol, over standard input and output.

One JSON message stands on each line. Newer clients (from version 2026-07-28 on) say their version in every request.
Older ones start with `initialize`. Both work here. All tools only read, and nothing leaves this computer.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import __version__

NEW = "2026-07-28"
OLD = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
VERSION = "io.modelcontextprotocol/protocolVersion"
MOST = 30_000  # characters of one answer
SAY = ("Ask these tools before you search the code or open files to look around. The answers name files and lines, and "
       "say what a text search finds beside them, so do not search again for the same name.")


def _tool(name: str, title: str, text: str, needed: tuple[str, ...] = (), /, **values: tuple[str, str]) -> dict:
    fields = {key: {"type": kind, "description": about} for key, (kind, about) in values.items()}
    return {"name": name, "title": title, "description": text, "inputSchema": {
        "type": "object", "properties": fields, "required": list(needed), "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}}


TOOLS = [
    _tool("find_code", "Find code",
          "Where a name is defined, everything that calls it and what it calls. Also a question in plain words, or a "
          "path such as `GET /orders/{id}` for the function that answers it.", ("query",),
          query=("string", "A name such as Orders.create, `orders.py:create`, a few words, or a path")),
    _tool("change_reach", "What a change reaches",
          "All functions and tests to check after a change to one definition, step by step.", ("name",),
          name=("string", "The name, such as Orders.create"),
          depth=("integer", "Steps to follow, 1 to 5; 2 when left out")),
    _tool("branch_reach", "What a branch reaches",
          "The definitions that this branch and the uncommitted work changed, what they reach, and the tests for them.",
          base=("string", "The branch or commit to compare with; the main branch when left out")),
    _tool("way_between", "The way between two names", "How one definition reaches another through calls.",
          ("start", "goal"), start=("string", "The first name"), goal=("string", "The second name")),
    _tool("project_map", "The map of the project",
          "The areas of this project, where to start in each, and the files that most others use."),
]


class Wrong(Exception):
    """A message that breaks the protocol: the code and the text of the error."""

    def __init__(self, code: int, text: str, data: dict | None = None) -> None:
        super().__init__(text)
        self.error = {"code": code, "message": text, **({"data": data} if data else {})}


def _ask(root: Path, name: str, values: dict) -> list[str]:
    from . import answers, graph, impact

    code = graph.build(root)
    try:
        if name == "find_code":
            return answers.answer(code, [values["query"]])
        if name == "change_reach":
            return answers.affected(code, values["name"], max(1, min(values.get("depth", 2), 5))) or [
                f"nothing found for {values['name']!r}"]
        if name == "branch_reach":
            return impact.report(code, values.get("base", ""))
        if name == "way_between":
            return answers.path_between(code, values["start"], values["goal"])
        return answers.overview(code)
    finally:
        code.close()


def _call(root: Path, params: dict) -> dict:
    tool = next((t for t in TOOLS if t["name"] == params.get("name")), None)
    if not tool:
        raise Wrong(-32602, f"Unknown tool: {params.get('name')}")
    values, known = params.get("arguments") or {}, tool["inputSchema"]["properties"]
    if not isinstance(values, dict):
        raise Wrong(-32602, "arguments must be an object")
    kinds = {"string": str, "integer": int}
    wrong = [f"{k} is missing" for k in tool["inputSchema"]["required"] if k not in values] + [
        f"{k} is unknown" if k not in known else f"{k} must be of the type {known[k]['type']}"
        for k, v in values.items() if k not in known or type(v) is not kinds[known[k]["type"]]]
    failed = bool(wrong)
    if wrong:
        text = "; ".join(wrong)
    elif not (root / ".git").exists() and not (root / ".frugly.json").exists():
        failed, text = True, f"{root} is no project: it has no .git and no .frugly.json. Start with --project FOLDER"
    else:
        try:
            text = "\n".join(_ask(root, tool["name"], values))
        except Exception as exc:  # the server has to live on
            failed, text = True, f"{type(exc).__name__}: {exc}"
    if len(text) > MOST:
        text = text[:MOST].rsplit("\n", 1)[0] + "\nThe rest was cut. Ask for one name or with a smaller depth."
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def answer(message, root: Path) -> dict | None:
    """The answer to one message. A notification gets none."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and ("result" in message or "error" in message):
            return None
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    if "id" not in message:
        return None
    method, params = message["method"], message.get("params") or {}
    try:
        if not isinstance(params, dict):
            raise Wrong(-32602, "params must be an object")
        meta = params.get("_meta")
        version = meta.get(VERSION) if isinstance(meta, dict) else None
        if version is not None and version not in (NEW, *OLD):
            raise Wrong(-32022, "Unsupported protocol version", {"supported": [NEW, *OLD], "requested": version})
        result = _result(method, params, root)
    except Wrong as wrong:
        return {"jsonrpc": "2.0", "id": message["id"], "error": wrong.error}
    if version == NEW or method == "server/discover":
        result = {"resultType": "complete", **result}
        if method != "tools/call":  # the tools are the same until frugly is updated
            result |= {"ttlMs": 3_600_000, "cacheScope": "public"}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def _result(method: str, params: dict, root: Path) -> dict:
    about = {"name": "frugly", "version": __version__}
    if method == "server/discover":
        return {"supportedVersions": [NEW, *OLD], "capabilities": {"tools": {}}, "instructions": SAY,
                "_meta": {"io.modelcontextprotocol/serverInfo": about}}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in OLD else OLD[0], "capabilities": {"tools": {}},
                "serverInfo": about, "instructions": SAY}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        return _call(root, params)
    raise Wrong(-32601, f"Method not found: {method}")


def serve(root: Path) -> int:
    """Read messages until the client closes the input."""
    out, sys.stdout = sys.stdout, sys.stderr  # only messages may go to the standard output
    if hasattr(out, "reconfigure"):
        out.reconfigure(encoding="utf-8", newline="\n")
        sys.stdin.reconfigure(encoding="utf-8")
    try:
        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except ValueError:
                reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                reply = [r for m in message if (r := answer(m, root))] if isinstance(message, list) and message else \
                    answer(message, root)  # version 2025-03-26 has batches
            if reply:
                out.write(json.dumps(reply, ensure_ascii=False) + "\n")
                out.flush()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        sys.stdout = out
    return 0
