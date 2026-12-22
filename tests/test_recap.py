from __future__ import annotations

import json
import subprocess
import unittest
from unittest import mock

from helpers import DEFAULT, TempCase

from frugly import codex, config, gate, transcript
from frugly import recap as module

USAGE = {"input_tokens": 200_000, "cached_input_tokens": 150_000, "output_tokens": 40}
NOW = "2026-12-22T10:00:00Z"


class CodexTranscript(TempCase):
    """The lines as Codex 0.147 writes them."""

    def setUp(self):
        super().setUp()
        self.lines = [{"type": "session_meta", "timestamp": NOW, "payload": {"id": "s", "source": "cli"}}]
        self.n = 0

    def add(self, kind: str, **payload):
        self.lines.append({"type": kind, "timestamp": NOW, "payload": payload})

    def run_command(self, command: str, output: str, **arguments):
        self.n += 1
        self.add("response_item", type="function_call", name="exec_command", call_id=f"c{self.n}",
                 arguments=json.dumps({"cmd": command, **arguments}))
        self.add("response_item", type="function_call_output", call_id=f"c{self.n}", output=output)
        self.add("event_msg", type="token_count", info={"last_token_usage": USAGE})

    def code(self, script: str, output: str):
        self.n += 1
        self.add("response_item", type="custom_tool_call", name="exec", call_id=f"c{self.n}", input=script)
        self.add("response_item", type="custom_tool_call_output", call_id=f"c{self.n}",
                 output=[{"type": "input_text", "text": output}])

    def path(self) -> str:
        path = self.dir / "rollout.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in self.lines), encoding="utf-8")
        return str(path)

    def analyse(self):
        return gate.analyse(transcript.read(self.path()), DEFAULT)

    @staticmethod
    def result(code: int, body: str) -> str:
        return f"Chunk ID: 1\nWall time: 0.1 seconds\nProcess exited with code {code}\nOutput:\n{body}"

    def test_a_failing_and_a_passing_check(self):
        self.run_command("go test ./...", self.result(1, "--- FAIL: TestX"))
        state = self.analyse()
        self.assertTrue(state["debugging"])
        self.assertIn("TestX", state["failure"][1])
        self.assertGreater(state["context"], 200_000)
        self.run_command("go test ./...", self.result(0, "ok  \tx\t0.1s"))
        self.assertFalse(self.analyse()["debugging"])

    def test_a_command_inside_a_code_call(self):
        script = 'const r = await tools.exec_command({cmd:"go test ./... | tail -3","workdir":"/x"}); text(r)'
        self.code(script, 'Script done\nWall time 1 seconds\nOutput:\n\n{"output":"--- FAIL: TestX\\nFAIL"}')
        self.assertTrue(self.analyse()["debugging"])

    def test_a_command_that_ends_later(self):
        self.run_command("go test ./...", "Chunk ID: 1\nProcess running with session ID 77\nOutput:\n")
        self.assertFalse(self.analyse()["debugging"])
        self.n += 1
        self.add("response_item", type="function_call", name="write_stdin", call_id=f"c{self.n}",
                 arguments='{"session_id": 77, "chars": ""}')
        self.add("response_item", type="function_call_output", call_id=f"c{self.n}",
                 output=self.result(1, "FAIL"))
        self.assertEqual(self.analyse()["failure"][0], "go test ./...")

    def test_the_gate_never_stops_a_codex_turn(self):
        self.run_command("go test ./...", self.result(1, "FAIL"))
        event = {"trigger": "auto", "session_id": "s", "transcript_path": self.path()}
        self.assertIsNone(gate.gate(event, DEFAULT))

    def test_the_idle_rule(self):
        self.run_command("ls", self.result(0, "x"))
        start = transcript.timestamp(NOW)

        def idle(age, session):
            return gate.idle({"transcript_path": self.path(), "prompt": "go", "session_id": session},
                             DEFAULT, now=start + age)
        self.assertIsNone(idle(codex.CACHE_SECONDS - 60, "a"))
        self.assertIsNotNone(idle(codex.CACHE_SECONDS + 60, "b"))
        self.lines[0]["payload"]["source"] = "exec"  # nobody would see it
        self.assertIsNone(idle(codex.CACHE_SECONDS + 60, "c"))

    def test_odd_lines_are_skipped(self):
        for payload in ({}, {"type": "function_call"}, {"type": "function_call", "arguments": "[1]"},
                        {"type": "token_count", "info": None}, {"type": "function_call_output", "output": 5},
                        {"type": "custom_tool_call", "input": "cmd: \"\\x\""}):
            self.add("response_item", **payload)
        self.lines.append({"type": "response_item", "payload": 7})
        self.assertFalse(self.analyse()["debugging"])

    def test_the_recap_names_the_failing_check(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.run_command("go test ./...", self.result(1, "x" * 9000 + "\nwant 5, got 4"))
        self.add("compacted", message="")
        out = module.recap(config.build(self.root, {}), {"transcript_path": self.path()})
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("lint run failed: go test ./...", text)
        self.assertIn("want 5, got 4", text)
        self.assertLess(len(text), 4000)


class Recap(TempCase):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=x", "-c", "user.email=x@example.com",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    def text(self, root=None):
        return module.recap(config.build(root or self.root, {}))["hookSpecificOutput"]["additionalContext"]

    def test_plans_in_a_new_folder_and_with_any_name(self):
        for name in ("order flow.md", "plän.md"):
            self.put(f"docs/plan/{name}", "x")
        self.assertIn("docs/plan/order flow.md, docs/plan/plän.md", self.text())
        self.git("add", "-A")
        self.git("commit", "-qm", "a")
        self.assertNotIn("Plans changed", self.text())
        self.git("mv", "docs/plan/plän.md", "docs/plan/new.md")
        self.assertIn("this work: docs/plan/new.md\n", self.text())

    def test_a_project_in_a_folder_of_the_repository(self):
        self.put("web/docs/plan/a.md", "x")
        self.assertIn("this work: docs/plan/a.md\n", self.text(self.root / "web"))

    def test_it_says_when_git_does_not_answer(self):
        real = subprocess.run

        def slow(args, **kwargs):
            if "status" in args:
                raise subprocess.TimeoutExpired(args, 4)
            return real(args, **kwargs)
        with mock.patch.object(module.subprocess, "run", slow):
            self.assertIn("Uncommitted files: unknown", self.text())


if __name__ == "__main__":
    unittest.main()
