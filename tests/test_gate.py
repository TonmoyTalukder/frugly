from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from helpers import DEFAULT, TempCase, Transcript

from frugly import builtin, config, gate, rules, transcript

FAIL = "Exit code 1\n--- FAIL: TestX (0.00s)\nFAIL"
HOLD = "frugly: hold set (final step: push). Automatic compaction waits."


class GateCase(TempCase):
    def setUp(self):
        super().setUp()
        self.t = Transcript(self.dir)

    def gate(self, trigger="auto", cfg=DEFAULT, **event):
        event = {"trigger": trigger, "session_id": "s", "transcript_path": self.t.write(), **event}
        return gate.gate(event, cfg)

    def failing(self, context=410_000, command="go test ./x"):
        self.t.bash(command, FAIL, True, context)
        return self


class Reasons(GateCase):
    def test_runs_when_nothing_failed(self):
        self.t.bash("go test ./x", "ok")
        self.assertIsNone(self.gate())

    def test_waits_while_a_check_of_any_preset_fails(self):
        for command in ("go test ./...", "cd api && go build ./...", "golangci-lint run",
                        "npm test", "npm run build", "npx tsc --noEmit", "pnpm lint", "pytest -q",
                        "python3 -m pytest", "cargo clippy", 'docker exec api sh -c "go test ./x"'):
            with self.subTest(command=command):
                self.t = Transcript(self.dir)
                self.failing(command=command)
                self.assertIn("failed", self.gate(session_id=command) or "")

    def test_sees_a_failure_behind_a_pipe(self):
        # The status is that of `tail`, so only the output shows the failure.
        for command, output in {
            "go test ./... 2>&1 | tail -20": "--- FAIL: TestX (0.00s)\n    x_test.go:9: no\nFAIL",
            "go build ./... 2>&1 | head": "# example.com/x\nx/a.go:12:3: undefined: y",
            "npx tsc --noEmit | tail -3": "src/a.ts(3,1): error TS2322: Type 'x'",
            "npx vitest run | tail": "  Tests  2 failed | 43 passed (45)",
            "npm run lint | tail": "✖ 2 problems (2 errors, 0 warnings)",
            "python3 -m unittest | tail -1": "FAILED (failures=1)",
            "pytest -q | tail -1": "2 failed, 10 passed in 0.5s",
            "cargo test | grep test": "test a::b ... FAILED",
            "make test | tail": "make: *** [Makefile:3: test] Error 1",
            "./gradlew test | tail": "BUILD FAILED in 3s",
            "dotnet test | tail": "Failed!  - Failed: 1, Passed: 2",
            "bundle exec rspec | tail": "12 examples, 1 failure",
            "go vet ./...; echo \"exit=$?\"": "exit=1",
        }.items():
            with self.subTest(command=command):
                self.t = Transcript(self.dir)
                self.t.bash(command, output)
                self.assertIsNotNone(self.gate(session_id=command))

    def test_passing_output_behind_a_pipe_is_not_a_failure(self):
        for command, output in {
            "go test ./... | tail -3": "ok  \texample.com/x\t0.1s\nok  \texample.com/fail\t0.1s",
            "npx vitest run | tail": "  Test Files  3 passed (3)\n  Tests  45 passed (45)",
            "npm run lint | tail": "✖ 2 problems (0 errors, 2 warnings)",
            "npx biome check . | tail": "Checked 4 files in 15ms. No fixes applied.\nFound 0 errors.",
            "pytest -q | tail -1": "10 passed in 0.5s",
            "go vet ./...; echo \"exit=$?\"": "exit=0",
            "bundle exec rspec | tail": "12 examples, 0 failures",
            "go test ./pay | tail": "retry after status 500\nok  \texample.com/pay\t0.1s",
        }.items():
            with self.subTest(command=command):
                self.t = Transcript(self.dir)
                self.t.bash(command, output)
                self.assertIsNone(self.gate(session_id=command))

    def test_other_build_tools(self):
        is_check = DEFAULT.is_check
        for command in ("make test", "make", "make -j4 unit-test", "just lint", "./gradlew test",
                        "mvn -q verify",
                        "dotnet test", "bundle exec rspec", "vendor/bin/phpunit", "deno test",
                        "npx playwright test", "turbo run test", "uv run pytest"):
            with self.subTest(command=command):
                self.assertTrue(is_check(command))
        for command in ("make up", "make migrate", "cmake --version", "dotnet run", "git log"):
            with self.subTest(command=command):
                self.assertFalse(is_check(command))

    def test_a_long_command_is_read_quickly(self):
        import time
        start = time.time()
        for command in ("make " + "a " * 5000, "nx run-many " + "x " * 5000, "mvn " + "a-b:" * 5000,
                        "npm " + "-w " * 5000, "timeout " + "-k " * 5000, "docker " + "-f " * 5000,
                        "ssh " + "-p " * 5000, "a/" * 5000, "'" * 5001, "# '" * 5000):
            DEFAULT.is_check(command)
        self.assertLess(time.time() - start, 2)

    def test_the_repository_can_add_a_failure(self):
        cfg = config.build(self.root, {"failures": ["^drift: "]})
        self.t.bash("go vet ./... | tail", "ok\ndrift: CLAUDE.md")
        self.assertIsNotNone(self.gate(cfg=cfg))

    def test_runs_after_a_later_pass(self):
        self.failing().t.bash("go test ./x", "ok")
        self.assertIsNone(self.gate())

    def test_a_mention_is_not_a_run(self):
        for command in ('git commit -m "make go test pass"', "grep -rn 'x go test' docs",
                        "python3 - <<'EOF'\nraise SystemExit('go test ./x')\nEOF"):
            with self.subTest(command=command):
                self.t = Transcript(self.dir)
                self.failing(command=command)
                self.assertIsNone(self.gate())

    def test_naming_a_tool_is_not_a_run(self):
        for command in ("cat jest.config.js", "cat pytest.ini", "pip install pytest", "which pytest",
                        "grep -rn jest package.json", "git add jest.config.js && git commit -m x",
                        "command -v jest", "npm install jest", "echo go test"):
            with self.subTest(command=command):
                self.assertFalse(DEFAULT.is_check(command))
                self.t = Transcript(self.dir)
                self.failing().t.bash(command, "text")
                self.assertIsNotNone(self.gate(session_id=command))  # the failure is still known

    def test_the_ways_to_start_a_check(self):
        for command in (
                ".venv/bin/pytest -q", "./node_modules/.bin/jest", "node_modules/.bin/tsc --noEmit",
                ".venv/bin/python -m unittest", "python3.12 -m unittest", "npm --prefix web test",
                "pnpm --filter web test", "pnpm -C web lint", "yarn workspace web test", "npm t",
                "npm run -w web build", "go -C api test ./...", "cargo +nightly test", "cargo nextest run",
                "bin/rspec", "php artisan test", "bundle exec rails test", "composer test", "node --test",
                "CI=1 timeout -k 5 60 npx jest", "flock /tmp/x.lock go test ./x", "sudo -u me make test",
                "docker compose exec -T -e A=1 api go test ./...", "uv run --with x pytest", "yarn jest",
                "if go vet ./...; then echo ok; fi", "( cd api && go test ./... )", "X=$(cat y) go test",
                "go \\\n  test ./...", "# Don't use the cache\ngo test -run 'TestX' ./pay",
                "bash -lc 'cd api && go test ./...' | tail", "manage.py test", "python manage.py test"):
            with self.subTest(command=command):
                self.assertTrue(DEFAULT.is_check(command))

    def test_a_command_that_never_ran_is_no_result(self):
        for text in ("The user doesn't want to proceed with this tool use.",
                     "This command requires approval"):
            self.t = Transcript(self.dir)
            self.t.bash("npm run build", text, True)
            self.assertIsNone(self.gate())
            self.failing().t.bash("npm run build", text, True)
            self.assertIsNotNone(self.gate(session_id=text))

    def verdict(self, command, output, error=False, cfg=DEFAULT):
        return gate.verdict(command, output, error, cfg)

    def test_more_formats_behind_a_pipe(self):
        for command, output, failed in (
                ("ruff check --fix . | tail", "Found 3 errors (3 fixed, 0 remaining).", False),
                ("ruff check . | tail", "Found 3 errors (1 fixed, 2 remaining).", True),
                ("pytest -q | tail -3", "1 error in 0.07s", True),
                ("pytest -q | tail -3", "1 passed, 1 error in 0.10s", True),
                ("pytest -q | tail -3", "1 passed, 1 xfailed in 0.10s", False),
                ("cargo test | tail -2", "test result: FAILED. 1 passed; 1 failed;", True),
                ("npm test | tail", "  1 failing", True), ("npm test | tail", "ℹ fail 1", True),
                ("npm test | tail", "ℹ pass 9\nℹ fail 0", False),
                ("pnpm test | tail", " ELIFECYCLE  Test failed.", True),
                ("go vet ./... | tail", 'vet: a/b.go:3:2: "x" imported and not used', True),
                ("go vet ./... 2>&1; echo \"vet exit $?\"", "vet exit 1", True),
                ("go build ./...; echo \"--- build exit $? ---\"", "--- build exit 0 ---", False),
                ("go build ./... | tail", "go: downloading example.com/x v1.2.3", False),
                ("go build ./... | tail", "go: go.mod file not found in current directory", True),
                ("go build ./... | tail", "pattern ./...: directory prefix . does not contain main", True),
                ("docker compose exec api go test ./... | tail", 'service "api" is not running', True),
                ("npm run type-check | tail", "\n> web@1.0.0 type-check\n> tsc --noEmit\n", False)):
            with self.subTest(command=command, output=output):
                self.assertIs(self.verdict(command, output), failed)

    def test_an_unknown_tool_behind_a_pipe(self):
        cfg = config.build(self.root, {"checks": [r"\bzcheck\b"]})
        for output, want in {
                "2 checks failed": True, "Error: no such table": True, "src/a.zz:3:1: error: bad": True,
                "Failures: 2": True, "BUILD FAILED": True, "Failures: 0": False, "0 errors": False,
                "100% tests passed, 0 tests failed out of 2": False,
                "50% passed, 1 tests failed out of 2": True,
                "All 12 checks passed": False, "Build succeeded": False, "": False,
                "a line that says nothing": None}.items():
            with self.subTest(output=output):
                self.assertIs(self.verdict("zcheck | tail", output, cfg=cfg), want)
        # Not known: an earlier failure stays, and an earlier pass stays too.
        self.t.bash("zcheck", "Exit code 1\nbad", True).bash("zcheck | tail -1", "a line")
        self.assertIsNotNone(self.gate(cfg=cfg))
        self.t.bash("zcheck", "fine").bash("zcheck | tail -1", "a line")
        self.assertIsNone(self.gate(cfg=cfg, session_id="b"))

    def test_an_exit_status_that_counts_wins_over_the_text(self):
        self.assertIs(self.verdict("go test -v ./...", "exit code: 1\nok  \tx\t0.1s"), False)
        self.assertIs(self.verdict("set -o pipefail; npm test | tail", "2 checks failed, retried"), False)
        self.assertIs(self.verdict("zz && make test", "1 failed, retried: ok"), False)
        self.assertIsNone(self.verdict("go test ./... | grep FAIL", "Exit code 1\n", True))

    def test_a_background_start_is_not_a_result(self):
        self.failing().t.bash("go test ./y", "Command running in background with ID: b1.")
        self.assertIsNotNone(self.gate())

    def test_an_old_failure_expires(self):
        self.failing()
        for _ in range(DEFAULT["compact"]["debug_calls"] + 1):
            self.t.call()
        self.assertIsNone(self.gate())

    def test_a_subagent_failure_does_not_count(self):
        self.failing()
        for line in self.t.lines:
            line["isSidechain"] = True
        self.t.call()
        self.assertIsNone(self.gate())

    def test_the_repository_can_add_a_check(self):
        cfg = config.build(self.root, {"presets": [], "checks": [r"\bmake verify\b"]})
        self.failing(command="make verify")
        self.assertIsNotNone(self.gate(cfg=cfg))

    def test_hold_and_release(self):
        self.t.bash('frugly hold "final step: push"', HOLD).call()
        self.assertIn("final step: push", self.gate())
        self.t.bash("frugly release", "frugly: hold released.")
        self.assertIsNone(self.gate())

    def test_a_hold_from_the_plugin_path_counts(self):
        self.t.bash("/p/bin/frugly hold x", HOLD)
        self.assertIsNotNone(self.gate())

    def test_a_hold_after_a_comment_or_with_a_quoted_path(self):
        for command in ("# I'm nearly done\nfrugly hold 'push'", '"/p/bin/frugly" hold push',
                        '"/my tools/bin/frugly" hold push'):
            with self.subTest(command=command):
                self.t = Transcript(self.dir)
                self.t.bash(command, HOLD)
                self.assertIsNotNone(self.gate(session_id=command))

    def test_a_hold_expires(self):
        self.t.bash("frugly hold x", HOLD)
        for _ in range(DEFAULT["compact"]["hold_calls"] + 1):
            self.t.call()
        self.assertIsNone(self.gate())


class Copies(GateCase):
    def test_a_copy_of_an_old_message_changes_nothing(self):
        cfg = config.build(self.root, {"presets": ["go"]})
        t = Transcript(self.dir).bash("go test ./x", "Exit code 1", True)
        t.bash("go test ./x", "ok  \tx\t0.1s")
        before = gate.analyse(transcript.read(t.write()), cfg)
        self.assertFalse(before["debugging"])
        for line in t.lines[:2]:
            t.lines.append({"type": "api-request-blob", "hash": "x", "message": line["message"]})
        self.assertEqual(gate.analyse(transcript.read(t.write()), cfg), before)


class State(TempCase):
    def test_a_reader_never_sees_half_a_file(self):
        real, seen = os.replace, []

        def replace(new, old):
            seen.append(gate.load_state("s", self.dir))  # what another hook reads just before the change
            real(new, old)
        gate.save_state("s", {"n": 1}, self.dir)
        with mock.patch.object(gate.os, "replace", replace):
            self.assertTrue(gate.save_state("s", {"n": 2}, self.dir))
        self.assertEqual((seen, gate.load_state("s", self.dir)), ([{"n": 1}], {"n": 2}))
        self.assertEqual([p.name for p in self.dir.glob("s.json*")], ["s.json"])


class NeverTooLong(GateCase):
    def test_a_manual_compact_always_runs(self):
        self.assertIsNone(self.failing().gate(trigger="manual"))

    def test_an_unknown_window_is_treated_as_200k(self):
        self.assertIsNone(self.failing(context=185_000).gate())
        self.t = Transcript(self.dir)
        self.assertIsNotNone(self.failing(context=170_000).gate())

    def test_a_context_over_200k_shows_a_large_window(self):
        self.assertIsNotNone(self.failing(context=300_000).gate())

    def test_a_subagent_never_waits(self):
        self.failing()  # in the main thread, whose transcript the event names
        self.assertIsNone(self.gate(agent_id="a1"))
        self.assertIsNotNone(self.gate())  # and it leaves no trace in the state of the main thread

    def test_the_ceiling(self):
        self.assertIsNone(self.failing(context=700_000).gate())

    def test_the_latest_answer_and_output_count_too(self):
        small = {"context_window_size": 200_000}
        self.t.bash("go test ./x", FAIL + "x" * 28_000, True, 176_000)
        self.assertIsNone(self.gate(context_window=small))
        self.t = Transcript(self.dir)
        self.failing(context=176_000)
        self.assertIsNotNone(self.gate(context_window=small, session_id="b"))
        self.t.lines[-2]["message"]["usage"]["output_tokens"] = 16_500
        self.assertIsNone(self.gate(context_window=small, session_id="c"))

    def test_the_window_in_the_event_wins(self):
        small = {"context_window_size": 200_000}
        self.assertIsNone(self.failing(context=190_000).gate(context_window=small))
        self.t = Transcript(self.dir)
        large = {"context_window_size": 1_000_000}
        self.assertIsNotNone(self.failing(context=190_000).gate(context_window=large))

    def test_a_tool_hook_remembers_the_window(self):
        event = {"session_id": "s", "context_window": {"context_window_size": 1_000_000}}
        gate.remember_window(event)
        self.assertIsNotNone(self.failing(context=190_000).gate())

    def test_a_subagent_window_is_ignored(self):
        gate.remember_window({"session_id": "s", "agent_id": "a",
                              "context_window": {"context_window_size": 200_000}})
        self.assertEqual(gate.load_state("s"), {})

    def test_the_same_call_is_never_blocked_twice(self):
        # A full context fails the request; Claude Code then asks again with no call in between.
        self.failing()
        self.assertIsNotNone(self.gate())
        self.assertIsNone(self.gate())
        self.t.call()
        self.assertIsNotNone(self.gate())

    def test_runs_when_state_cannot_be_saved(self):
        (self.dir / "cache").write_text("a file where the folder should be")
        self.assertIsNone(self.failing().gate())

    def test_runs_without_a_transcript(self):
        self.assertIsNone(gate.gate({"trigger": "auto", "transcript_path": "/nope"}, DEFAULT))
        self.assertIsNone(gate.gate({"trigger": "auto"}, DEFAULT))


HOUR = 3600.0
NOW = 1_790_000_000.0


class Idle(TempCase):
    def idle(self, context=200_000, age=2 * HOUR, prompt="continue", session="s", now=NOW,
             compacted=False, cfg=DEFAULT, cache=None):
        t = Transcript(self.dir).call(context, when=NOW - age)
        if cache:
            t.lines[-1]["message"]["usage"]["cache_creation"] = cache
        if compacted:
            t.lines.append({"type": "system", "subtype": "compact_boundary"})
        event = {"transcript_path": t.write(), "prompt": prompt, "session_id": session}
        return gate.idle(event, cfg, now=now)

    def test_holds_the_first_prompt(self):
        decision = self.idle()
        self.assertEqual(decision["decision"], "block")
        self.assertIn("/compact", decision["reason"])

    def test_sending_again_passes_within_the_window_only(self):
        self.assertIsNotNone(self.idle())
        self.assertIsNone(self.idle(now=NOW + 60))
        self.assertIsNotNone(self.idle(now=NOW + 1000))

    def test_sessions_are_separate(self):
        self.assertIsNotNone(self.idle(session="a"))
        self.assertIsNotNone(self.idle(session="b"))

    def test_passes(self):
        off = config.build(self.root, {"idle": {"enabled": False}})
        for name, args in {
            "recent": {"age": 1800}, "small": {"context": 120_000}, "compacted": {"compacted": True},
            "command": {"prompt": "/compact keep the plan"}, "disabled": {"cfg": off},
            "automated": {"prompt": "<task-notification>done</task-notification>"},
        }.items():
            with self.subTest(name):
                self.assertIsNone(self.idle(**args))

    def test_the_cache_lifetime_comes_from_the_session(self):
        hour, short = {"ephemeral_1h_input_tokens": 9}, {"ephemeral_5m_input_tokens": 9}
        self.assertIsNotNone(self.idle(age=600, cache=short))  # an API key: 5 minutes
        self.assertIsNone(self.idle(age=200, cache=short, session="b"))
        self.assertIsNone(self.idle(age=600, cache=hour, session="c"))
        self.assertIsNone(self.idle(age=600, session="d"))
        fixed = config.build(self.root, {"idle": {"seconds": 7200}})
        self.assertIsNone(self.idle(age=4000, cache=short, session="e", cfg=fixed))

    def in_app(self, *, context=260_000, first=NOW - 2.5 * HOUR, slept=0.0, settings=None,
               env=None, failing=False,
               app="claude-desktop", version="2.1.354", cache="ephemeral_1h_input_tokens"):
        """A message before the pause and one after it, in an app that compacts idle sessions."""
        t = Transcript(self.dir)
        if failing:
            t.bash("go test ./...", "Exit code 1\n--- FAIL: TestA\nFAIL", error=True, context=context)
        t.call(context, when=NOW - 2 * HOUR)
        t.lines[-1].update(entrypoint=app, version=version)
        t.lines[-1]["message"]["usage"]["cache_creation"] = {cache: 9}
        event = {"transcript_path": t.write(), "prompt": "continue", "session_id": "app"}
        if settings is not None:
            self.put(".claude/settings.json", json.dumps(settings))
        cfg = config.build(self.root, {"presets": ["go"]})
        (self.dir / "cache/frugly/sessions/app.json").unlink(missing_ok=True)
        with mock.patch.dict(os.environ, env or {}), mock.patch.object(builtin, "MANAGED", str(self.dir)):
            if first is not None:
                gate.idle(dict(event, transcript_path="/nope"), cfg, now=first, awake=1000.0)
            return gate.idle(event, cfg, now=NOW, awake=1000.0 + NOW - (first or NOW) - slept)

    def test_leaves_it_to_claude_code_in_the_apps(self):
        self.assertIsNone(self.in_app())
        self.assertIsNone(self.in_app(app="claude-vscode", version="2.1.314"))
        self.assertIsNone(self.in_app(context=160_000, env={"CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS": "150000"}))
        self.assertIsNone(self.in_app(settings={"idleCompaction": True}))

    def test_still_asks_when_claude_code_may_not_compact(self):
        for name, args in {
            "the computer slept": {"slept": 1.5 * HOUR}, "it was restarted": {"slept": 9 * HOUR},
            "no message before": {"first": None}, "a terminal": {"app": "cli"},
            "an old version": {"version": "2.1.313"},
            "too small": {"context": 190_000}, "right at the limit": {"context": 200_300},
            "the short cache": {"cache": "ephemeral_5m_input_tokens"},
            "turned off": {"settings": {"idleCompaction": False}},
            "all compaction off": {"settings": {"autoCompactEnabled": False}},
            "no summary in advance": {"settings": {"precomputeCompactionEnabled": False}},
            "turned off by a variable": {"settings": {}, "env": {"DISABLE_AUTO_COMPACT": "1"}},
            "the gate would postpone it": {"failing": True},
        }.items():
            with self.subTest(name):
                self.assertIsNotNone(self.in_app(**args))

    def test_the_strongest_settings_file_decides(self):
        self.put(".claude/settings.local.json", '{"idleCompaction": true}')
        self.assertIsNone(self.in_app(settings={"idleCompaction": False}))
        self.put(".claude/settings.local.json", "not json")
        self.assertIsNotNone(self.in_app(settings={}))

    def test_the_clock_of_this_computer(self):
        self.assertGreater(builtin.clock(), 0)
        self.assertTrue(builtin.stayed_awake([100, 5], 7300, 7204))
        for mark in (None, [], "x", [1], [None, 3], [100, 9000]):
            self.assertFalse(builtin.stayed_awake(mark, 7300, 7204), mark)

    def test_state_is_kept_with_the_gate_state(self):
        gate.save_state("s", {"window": 5})
        self.idle()
        self.assertEqual(json.loads(json.dumps(gate.load_state("s")))["window"], 5)


class Stage(GateCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.build(self.root, {})
        self.put("CLAUDE.md", rules.add_block("", rules.budget_rules()))

    def stage(self, command, output="", context=210_000, cfg=None, **event):
        self.t.call(context)
        event = {"session_id": "s", "transcript_path": self.t.write(), **event}
        return gate.stage(event, cfg or self.cfg, command, output)

    def test_after_a_commit_or_a_passing_check(self):
        for i, (command, output, told) in enumerate((
                ("git commit -qm 'x'", "", True), ("cd api && git -C . commit -m x && git push", "", True),
                ("go test ./x", "ok", True), ("git status", "", False), ("echo git commit", "", False),
                ("git commit --dry-run", "", False), ("go test ./x | tail", "--- FAIL: TestX (0.00s)\nFAIL", False))):
            with self.subTest(command):
                self.t = Transcript(self.dir)
                text = self.stage(command, output, session_id=str(i))
                self.assertEqual(bool(text), told)
                if told:
                    self.assertIn("210k tokens", text["additionalContext"])
                    self.assertIn("/compact", text["additionalContext"])
                    self.assertIn("new session", text["additionalContext"])

    def test_without_the_rule_the_user_gets_it_and_not_the_agent(self):
        (self.root / "CLAUDE.md").unlink()
        self.assertIsNone(self.stage("go test ./x", "ok"))
        self.assertEqual(list(self.stage("git commit -m x")), ["systemMessage"])

    def test_only_in_a_large_session(self):
        self.assertIsNone(self.stage("git commit -m x", context=199_000))
        self.assertIsNone(self.stage("git commit -m x", agent_id="a"))
        off = config.build(self.root, {"compact": {"stage": 0}})
        self.assertIsNone(self.stage("git commit -m x", cfg=off))
        self.assertIsNone(self.stage("git commit -m x", transcript_path=str(self.dir / "none")))
        self.assertTrue(self.stage("git commit -m x"))

    def test_it_does_not_repeat(self):
        self.assertTrue(self.stage("go test ./x", "ok"))
        self.assertIsNone(self.stage("go test ./x", "ok", 220_000))
        self.assertTrue(self.stage("git commit -m x", "", 220_000))  # the surer sign comes once more
        self.assertIsNone(self.stage("git commit -m x", "", 230_000))
        self.assertIsNone(self.stage("go test ./x", "ok", 230_000))
        self.assertTrue(self.stage("git commit -m x", "", 271_000))
        self.assertTrue(self.stage("git commit -m x", "", 205_000))  # compacted, and full again

    def test_not_while_a_check_fails_or_a_hold_is_set(self):
        self.failing(210_000)
        self.assertIsNone(self.stage("git commit -m wip"))
        self.assertTrue(self.stage("go test ./x", "ok"))
        self.t.bash("frugly hold 'push'", HOLD, context=210_000)
        self.assertIsNone(self.stage("git commit -m x", session_id="other"))

    def test_it_comes_with_a_cut_output(self):
        from frugly import output
        self.t.call(210_000)
        cfg = config.build(self.root, {"limit": {"max_chars": 2000}})
        event = {"session_id": "s", "transcript_path": self.t.write(), "hook_event_name": "PostToolUse",
                 "tool_name": "Bash", "tool_input": {"command": "cat a; git commit -m x"},
                 "tool_response": {"stdout": "a line\n" * 900}}
        result = output.hook(event, cfg)["hookSpecificOutput"]
        self.assertIn("[frugly limit:", result["updatedToolOutput"]["stdout"])
        self.assertIn("/compact", result["additionalContext"])
        event["tool_input"] = {"command": "ls"}
        self.assertIsNone(output.hook(event, self.cfg))
        (self.root / "CLAUDE.md").unlink()
        event["tool_input"], event["session_id"] = {"command": "git commit -m x"}, "t"
        self.assertEqual(list(output.hook(event, self.cfg)), ["systemMessage"])


if __name__ == "__main__":
    unittest.main()
