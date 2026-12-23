"""Subagents: the warning before one is used again, the costs, and the smaller start."""
import json
import unittest
from datetime import datetime, timezone

from helpers import DEFAULT, TempCase

from frugly import agents, cli, config, measure
from frugly.files import FileError

NOW = 1_800_000_000
ID = "a0123456789abcdef"


def stamp(when):
    return datetime.fromtimestamp(when, timezone.utc).isoformat()


def copy(entry):
    """The line in which Claude Code keeps a message of a request that it sent."""
    return {"type": "api-request-blob", "hash": "x", "sessionId": "s1", "message": entry["message"]}


class AgentCase(TempCase):
    def setUp(self):
        super().setUp()
        self.main = self.dir / "claude" / "projects" / measure.project_folder(self.root) / "s1.jsonl"
        self.main.parent.mkdir(parents=True)
        self.main.write_text("", encoding="utf-8")

    def entry(self, n, when, context, *, model="claude-opus-5-6", kind="builder", agent=ID, tools=(), written=None,
              hour=False):
        written = context if written is None else written
        return {"type": "assistant", "isSidechain": True, "agentId": agent, "attributionAgent": kind, "sessionId": "s1",
                "timestamp": stamp(when), "message": {
                    "id": f"{agent}-{n}", "model": model,
                    "content": [{"type": "tool_use", "id": f"{agent}-{n}-{t}", "name": t, "input": {}} for t in tools],
                    "usage": {"input_tokens": 0, "cache_read_input_tokens": context - written, "output_tokens": 0,
                              "cache_creation_input_tokens": written, "cache_creation": {
                                  "ephemeral_1h_input_tokens": written if hour else 0,
                                  "ephemeral_5m_input_tokens": 0 if hour else written}}}}

    def agent(self, *entries, agent=ID):
        path = self.main.with_suffix("") / "subagents" / f"agent-{agent}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")


class Reuse(AgentCase):
    def send(self, to=ID, now=NOW, cfg=DEFAULT, **event):
        event = {"tool_name": "SendMessage", "tool_input": {"to": to, "message": "go on"}, "session_id": "s1",
                 "transcript_path": str(self.main), **event}
        result = agents.reuse(event, cfg, now=now)
        return result and result["hookSpecificOutput"]

    def test_it_holds_one_message_after_the_cache_is_gone(self):
        self.agent(self.entry(1, NOW - 660, 215_000))
        held = self.send()
        self.assertEqual((held["hookEventName"], held["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("11 min", held["permissionDecisionReason"])
        self.assertIn("215k", held["permissionDecisionReason"])
        self.assertIsNone(self.send(now=NOW + 20))  # sent again: that is the choice

    def test_the_next_pause_counts_again(self):
        self.agent(self.entry(1, NOW - 660, 215_000))
        self.assertIsNotNone(self.send())
        self.agent(self.entry(1, NOW - 660, 215_000), self.entry(2, NOW + 60, 220_000))
        self.assertIsNone(self.send(now=NOW + 120))
        self.assertIsNotNone(self.send(now=NOW + 900))

    def test_it_stays_quiet(self):
        for name, entries in {
                "the cache is still there": [self.entry(1, NOW - 200, 215_000)],
                "a small context": [self.entry(1, NOW - 660, 90_000)],
                "a cache of one hour": [self.entry(1, NOW - 660, 215_000, hour=True)],
                "a tool still runs": [self.entry(1, NOW - 660, 215_000, tools=["Bash"])],
                "a tool still runs, and its call is kept in a copy too": [
                    copy(self.entry(1, NOW - 700, 214_000, tools=["Read"])),
                    self.entry(2, NOW - 660, 215_000, tools=["Bash"])],
                "it compacted after its last call": [self.entry(1, NOW - 660, 215_000),
                                                     {"type": "system", "subtype": "compact_boundary"}],
                "no call yet": []}.items():
            with self.subTest(name):
                self.agent(*entries)
                self.assertIsNone(self.send())

    def test_a_tool_that_is_over_does_not_keep_it_quiet(self):
        done = {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"{ID}-1-Bash", "content": "ok"}]}}
        first = self.entry(1, NOW - 700, 214_000, tools=["Bash"])
        for name, entries in {
                "Claude Code keeps a copy of the old call": [
                    first, done, self.entry(2, NOW - 660, 215_000), copy(first)],
                "it was cut off, and the work went on": [first, self.entry(2, NOW - 660, 215_000)]}.items():
            with self.subTest(name):
                self.agent(*entries)
                self.assertIsNotNone(self.send(session_id=name))

    def test_other_receivers_and_the_setting(self):
        self.agent(self.entry(1, NOW - 660, 215_000))
        for to in ("local_1234", "main", "../../s1", "", None, 5):
            self.assertIsNone(self.send(to=to), to)
        self.assertIsNone(self.send(tool_name="Agent"))
        self.assertIsNone(self.send(transcript_path=""))
        self.assertIsNone(self.send(tool_input="text"))
        self.assertIsNone(self.send(cfg=config.build(self.root, {"subagents": {"warn": False}})))
        self.assertIsNotNone(self.send())

    def test_a_long_transcript_is_read_from_its_end(self):
        filler = {"type": "user", "message": {"role": "user", "content": "x" * 1_000_000}}
        self.agent(self.entry(1, NOW - 9000, 60_000), filler, filler, filler, self.entry(2, NOW - 660, 215_000))
        self.assertIn("215k", self.send()["permissionDecisionReason"])


class Costs(AgentCase):
    def records(self):
        return list(measure.calls([self.main.parent]).values())

    def test_the_price_of_a_call(self):
        self.agent(self.entry(1, NOW, 100_000), self.entry(2, NOW + 1, 100_000, written=0),
                   self.entry(3, NOW + 2, 100_000, hour=True), self.entry(4, NOW + 3, 100_000, model="claude-sonnet-5"))
        costs = [round(measure.cost(r), 4) for r in sorted(self.records(), key=lambda r: r["when"])]
        self.assertEqual(costs, [0.5, 0.02, 0.8, 0.25])
        self.assertEqual(measure.price("claude-opus-5-20260101"), (5, 0.1))
        self.assertEqual(measure.price("something-new"), measure.price("claude-opus-5-6"))

    def test_the_report(self):
        self.put(".claude/agents/builder.md", "---\nname: builder\ndescription: x\n---\nBuild.\n")
        self.put(".claude/agents/judge.md", "---\nname: judge\ntools: Read\n---\nJudge.\n")
        self.agent(self.entry(1, NOW, 60_000), self.entry(2, NOW + 9, 80_000, written=20_000))
        self.agent(self.entry(1, NOW, 18_000, kind="judge", agent="b1", model="claude-sonnet-5-6"), agent="b1")
        text = "\n".join(agents.report(self.records(), self.root))
        self.assertIn("2 runs, 100% of the calls and 100% of the cost", text)
        self.assertRegex(text, r"builder +opus-5-6 +1 +60,000")
        self.assertIn("agents --slim builder --dry-run", text)
        self.assertNotIn("--slim judge", text)
        self.assertIn("subagents on Opus are 90% of the cost", text)
        self.assertEqual(agents.report([], self.root), ["No subagent ran in this project yet."])


class Slim(AgentCase):
    def slim(self, name="builder", tools=None, dry_run=False):
        return agents.slim(self.root, name, list(measure.calls([self.main.parent]).values()), tools, DEFAULT, dry_run)

    def ran(self, *each):
        for n, tools in enumerate(each):
            self.agent(self.entry(1, NOW, 60_000, agent=f"r{n}", tools=tools), agent=f"r{n}")

    def test_it_allows_what_was_used(self):
        self.put(".claude/agents/builder.md", "---\nname: builder\nskills:\n  - x\n---\nBuild.\n---\n")
        self.ran(["Bash", "Edit", "Skill", "SubagentHandback", "bash"], ["mcp__web__open", "mcp__web__read"],
                 *[["Bash"]] * 10, ["TaskStop"])
        before = self.read(".claude/agents/builder.md")
        self.assertIn("would update", self.slim(dry_run=True)[0])
        self.assertEqual(self.read(".claude/agents/builder.md"), before)
        out = "\n".join(self.slim())
        self.assertEqual(self.read(".claude/agents/builder.md"), before.replace(
            "  - x\n---\n", "  - x\ntools: Bash, Edit, Glob, Grep, Read, Write\n---\n"))
        self.assertIn("few runs used them: Skill, TaskStop, mcp__web.", out)
        self.assertIn("builder.md.bak", out)

    def test_a_list_of_your_own(self):
        self.put(".claude/agents/builder.md", "---\nname: builder\n---\n")
        self.slim(tools="Read, mcp__web")
        self.assertIn("tools: Read, mcp__web\n---", self.read(".claude/agents/builder.md"))

    def test_it_refuses(self):
        self.put(".claude/agents/builder.md", "---\nname: builder\ntools: Read\n---\n")
        self.put(".claude/agents/fresh.md", "---\nname: fresh\n---\n")
        for name, tools, text in (("builder", None, "a tools line already"), ("Explore", None, "defines no subagent"),
                                  ("fresh", None, "never ran here"), ("fresh", "Read\nmodel: x", "--tools takes")):
            with self.subTest(name), self.assertRaisesRegex(FileError, text):
                self.slim(name, tools)

    def test_a_generated_file_is_changed_at_its_source(self):
        self.put(".frugly.json", "{}")
        self.put("agent-system/rules/a.md", "Rule.\n")
        self.put("agent-system/agents/builder.md", "---\nname: builder\ndescription: Builds.\n---\nBuild.\n")
        from frugly.generate import generate
        generate(config.load(self.root))
        self.assertIn("generate", "\n".join(self.slim(tools="Read, Bash")))
        self.assertIn("tools: Read, Bash", self.read("agent-system/agents/builder.md"))
        generate(config.load(self.root))
        self.assertIn("tools: Read, Bash", self.read(".claude/agents/builder.md"))


class Command(AgentCase):
    def test_wrong_use_is_an_error(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), mock.patch("sys.stderr"):
            self.assertEqual(cli.main(["agents", "--tools", "Read"]), 2)
            self.assertEqual(cli.main(["agents", "--slim", "nobody", "--tools", "Read"]), 2)


if __name__ == "__main__":
    unittest.main()
