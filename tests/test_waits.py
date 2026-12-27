"""The hook that holds a wait of a subagent which would outlive its prompt cache."""
import json
import subprocess
import unittest

from helpers import DEFAULT, TempCase
from test_agents import ID, NOW, AgentCase, copy, stamp

from frugly import config, install, waits

LOOP = "for i in {1..34}; do grep -q '^exit' run.log && break; sleep 5; done; tail -30 run.log"


class Seconds(unittest.TestCase):
    def test_how_long_a_command_waits_at_most(self):
        for command, want in {
            "sleep 170; cat out.txt": 170,
            "sleep 2m": 120,
            "sleep 60 && sleep 0.5": 60.5,
            LOOP: 170,
            "for i in $(seq 33); do sleep 5; done; cat x": 165,
            "for i in $(seq 1 17); do pgrep go || break; sleep 10; done": 170,
            "for ((i=0; i<20; i++)); do sleep 6; done": 120,
            "for ((i=1; i<=20; i++)); do sleep 6; done": 120,
            "for f in a b c; do ./run $f; sleep 6; done; sleep 10": 28,
            "until grep -q DONE x; do sleep 3; done": 590,
            "while pgrep -f 'go test'; do sleep 5; done": 590,
            'timeout 172 sh -c "until grep -q DONE x; do sleep 3; done"; tail x': 172,
            "for i in $(seq 1 900); do sleep 10; done": 590,  # Claude Code stops it there
            "go test ./...": 0,
            "echo 'sleep 170'": 0,
            "git commit -m 'no sleep 170 any more'": 0,
            "cat > wait.sh <<'EOF'\nsleep 170\nEOF\nchmod +x wait.sh": 0,
            "sleep $N": 0,
        }.items():
            with self.subTest(command):
                self.assertEqual(waits.seconds(command, 590), want)


class Hold(AgentCase):
    def step(self, *results, sent=NOW - 175, context=200_000, tools=("a", "b", "c"), hour=False):
        """A subagent that sent one step with several waits. `results` are those that are done."""
        call = self.entry(1, sent + 5, context, tools=tools, hour=hour)
        brief = {"type": "user", "timestamp": stamp(sent), "message": {"role": "user", "content": "wait for the run"}}
        self.agent(brief, call, *[{"type": "user", "timestamp": stamp(NOW - 1), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"{ID}-1-{name}", "content": "not yet"}]}} for name in results])

    def wait(self, tool="b", command=LOOP, now=NOW, cfg=DEFAULT, timeout=178_000, **event):
        given = {"command": command, "timeout": timeout, **event.pop("given", {})}
        result = waits.hook({"tool_name": "Bash", "tool_input": given, "tool_use_id": f"{ID}-1-{tool}", "agent_id": ID,
                             "session_id": "s1", "transcript_path": str(self.main), **event}, cfg, now=now)
        return result and result["hookSpecificOutput"]

    def test_it_holds_the_wait_that_goes_over_the_limit(self):
        self.step("a")
        held = self.wait()
        self.assertEqual((held["hookEventName"], held["permissionDecision"]), ("PreToolUse", "deny"))
        for part in ("taken 175 s", "170 s more", "200k tokens", "at most 240 s"):
            self.assertIn(part, held["permissionDecisionReason"])
        self.assertIsNotNone(self.wait("c"))  # every other one of this step too

    def test_the_result_before_it_can_still_be_missing_in_the_file(self):
        self.step()
        self.assertIsNotNone(self.wait())

    def test_a_call_that_starts_at_once_always_runs(self):
        self.step(sent=NOW - 7)
        for tool in ("a", "b"):  # `b` runs beside `a`
            self.assertIsNone(self.wait(tool, "until test -f x; do sleep 5; done", timeout=600_000))

    def test_it_stays_quiet(self):
        self.step("a")
        for name, change in {
                "a short pause": {"command": "sleep 2; ls"},
                "it fits": {"command": "sleep 100"},
                "no wait": {"command": "go test ./..."},
                "in the background": {"given": {"run_in_background": True}},
                "the main thread": {"agent_id": None},
                "an odd name": {"agent_id": "../../s1"},
                "a tool of another step": {"tool": "z"},
                "no tool": {"tool_use_id": None},
                "another tool": {"tool_name": "Read"},
                "the cache is gone already": {"now": NOW + 130},
                "no transcript": {"transcript_path": ""},
                "it is turned off": {"cfg": config.build(self.root, {"subagents": {"warn": False}})}}.items():
            with self.subTest(name):
                self.assertIsNone(self.wait(**change))
        self.step("a", context=90_000)
        self.assertIsNone(self.wait())
        self.step("a", hour=True)
        self.assertIsNone(self.wait())
        self.assertIsNone(self.wait(agent_id="a00000"))

    def test_the_result_of_an_older_step_does_not_count(self):
        old = self.entry(0, NOW - 400, 190_000, tools=["a"])
        done = {"type": "user", "timestamp": stamp(NOW - 175), "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"{ID}-0-a", "content": "x"}]}}
        self.agent(old, done, self.entry(1, NOW - 2, 200_000, tools=["b"]), copy(old), copy(done))
        self.assertIsNone(self.wait())

    def test_the_time_that_is_left_counts_from_when_the_call_was_sent(self):
        self.step("a", sent=NOW - 105)
        self.assertIsNone(self.wait())  # 105 + 170 is under 280
        self.step("a", sent=NOW - 115)
        self.assertIsNotNone(self.wait())

    def test_a_row_for_the_findings(self):
        self.put(".frugly.json", "{}")
        self.step("a")
        self.wait(cfg=config.load(self.root))
        row = self.read(".frugly/findings.md").splitlines()[-1]
        self.assertIn("| wait | a wait of up to 170 s was held at 200k tokens, 175 s after the latest call |", row)
        self.assertNotIn("grep", row)


class Guard(TempCase):
    def test_python_starts_only_for_a_wait_of_a_subagent(self):
        command = install.hook_groups("{event}sed 's/^/{name}: /'")["PreToolUse"][1]["hooks"][0]["command"]
        wait = {"agent_id": "a", "tool_input": {"command": "sleep 5; echo \"it's $HOME\" `x` \\n %s"}}
        for event, runs in ((wait, True), (dict(reversed(wait.items())), True), ({**wait, "tool_input": "ls"}, False),
                            ({"tool_input": wait["tool_input"]}, False)):
            text = json.dumps(event)
            run = subprocess.run(["sh", "-c", command], input=text, capture_output=True, text=True, timeout=20)
            self.assertEqual((run.returncode, run.stdout), (0, f"wait: {text}" if runs else ""))


if __name__ == "__main__":
    unittest.main()
