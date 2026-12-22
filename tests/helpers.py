"""Shared by the tests: a temporary home for state, and transcripts as Claude Code writes them."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from frugly import config  # noqa: E402

DEFAULT = config.build(Path("/nonexistent"), {})


class TempCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.root = self.dir / "repo"
        (self.root / ".git").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {
            "XDG_CACHE_HOME": str(self.dir / "cache"), "CLAUDE_CONFIG_DIR": str(self.dir / "claude"),
            "CODEX_HOME": str(self.dir / "codex-home")})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CLAUDE_PROJECT_DIR", None)

    def put(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")


class Transcript:
    def __init__(self, folder: Path):
        self.path = folder / "transcript.jsonl"
        self.lines: list[dict] = []
        self.n = 0

    def call(self, context: int = 410_000, content=(), when: float | None = None) -> Transcript:
        self.n += 1
        entry = {"type": "assistant", "message": {
            "id": f"msg_{self.n}", "model": "claude-test", "content": list(content),
            "usage": {"input_tokens": 2, "cache_read_input_tokens": context - 2,
                      "cache_creation_input_tokens": 0, "output_tokens": 10}}}
        if when is not None:
            entry["timestamp"] = datetime.fromtimestamp(when, timezone.utc).isoformat()
        self.lines.append(entry)
        return self

    def bash(self, command: str, result: str, error: bool = False,
             context: int = 410_000) -> Transcript:
        tool = f"toolu_{self.n + 1}"
        self.call(context, [{"type": "tool_use", "id": tool, "name": "Bash",
                             "input": {"command": command}}])
        self.lines.append({"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tool, "is_error": error, "content": result}]}})
        return self

    def write(self) -> str:
        self.path.write_text("".join(json.dumps(line) + "\n" for line in self.lines), encoding="utf-8")
        return str(self.path)
