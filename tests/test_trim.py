from __future__ import annotations

import os
import re
import stat
import unittest
from pathlib import Path

from helpers import DEFAULT, TempCase

from frugly import config, gate, trim

OK = "".join(f"ok  \texample.com/p{i}\t0.01s\n" for i in range(30))


class Which(unittest.TestCase):
    def name(self, command):
        profile = trim.profile_for(command, DEFAULT)
        return profile and profile.name

    def test_commands(self):
        for command, want in {
            "go test ./...": "go test",
            "cd api && go test ./...": "go test",
            "go test -run 'TestA|TestB' ./...": "go test",
            "go test ./... || true": "go test",
            "golangci-lint run ./...": "golangci-lint",
            "npm test": "js tests",
            "npx vitest run": "js tests",
            "npm run build": "next build",
            "npx biome check src": "biome",
            "python3 -m pytest -q": "pytest",
            "cargo test": "cargo test",
            "docker compose logs --tail 50 api": "container logs",
            "docker logs api": "container logs",
            "cd deploy && docker compose -f a.yml logs --tail 90 api": "container logs",
            "go test -cover -coverprofile=c.out ./...": "go test",
            ".venv/bin/pytest -q": "pytest",
        }.items():
            with self.subTest(command):
                self.assertEqual(self.name(command), want)

    def test_left_alone(self):
        for command in ("ls -la", "NO_TRIM=1 go test ./...", "go test -v ./...", "go test -json ./...",
                        "go test ./... | tail -5", 'git commit -m "make go test pass"',
                        "docker compose logs -f api", "npx vitest --watch",
                        "npx vitest run --reporter=json", "pytest -vv", "pytest -xvs",
                        "go test -v=true ./...",
                        "npm test -- --verbose=true", "cat go.test",
                        "docker compose ps && docker compose logs api",
                        "docker compose up -d --wait; cat logs/import.txt",
                        "docker build . && grep -rn logs src",
                        "docker logs a; docker logs b"):
            with self.subTest(command):
                self.assertIsNone(self.name(command))

    def test_can_be_turned_off(self):
        off = config.build(Path("/x"), {"trim": {"enabled": False}})
        self.assertIsNone(trim.profile_for("go test ./...", off))


class Text(TempCase):
    def trim(self, command, text, cfg=DEFAULT):
        return trim.trim(command, text, cfg)

    def test_go_test_keeps_what_it_does_not_know(self):
        odd = "WARNING: DATA RACE\n--- FAIL: TestB (0.01s)\n    b_test.go:9: boom\nFAIL\texample.com/b\n"
        out = self.trim("go test ./...", OK + odd)
        for line in odd.splitlines():
            self.assertIn(line, out)
        self.assertNotIn("ok  \t", out)
        self.assertIn("30 routine line(s) of go test hidden", out)

    def test_go_results_that_are_not_routine_stay(self):
        for tail in ("[no tests to run]", "\tcoverage: 66.7% of statements"):
            text = "".join(f"ok  \texample.com/p{i}\t0.01s {tail}\n" for i in range(9))
            self.assertIsNone(self.trim("go test ./...", text))
        self.assertIsNone(self.trim("go test ./...", "?   \tx/a\t[no test files]\n" * 9))
        mixed = self.trim("go test ./...", OK + "ok  \tx/a\t0.01s [no tests to run]\n")
        self.assertIn("[no tests to run]", mixed)

    def test_the_full_output_is_saved_for_this_user_only(self):
        out = self.trim("go test ./...", OK)
        path = Path(re.search(r"full output: (.+)\]$", out).group(1))
        self.assertEqual(path.read_text(encoding="utf-8"), OK)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_the_copy_goes_to_the_scratchpad_when_there_is_one(self):
        pad = self.dir / "pad"
        pad.mkdir()
        self.assertIn(str(pad), trim.trim("go test ./...", OK, DEFAULT, str(pad)))
        self.assertNotIn(str(pad / "gone"), trim.trim("go test ./...", OK, DEFAULT, str(pad / "gone")))

    def test_says_that_the_command_passed(self):
        self.assertIn("exit status 0", self.trim("go test ./...", OK))

    def test_old_copies_are_removed(self):
        old = Path(trim.save_full("x"))
        os.utime(old, (0, 0))
        trim.save_full("y")
        self.assertFalse(old.exists())

    def test_unchanged_when_nothing_is_noise_or_the_result_is_longer(self):
        self.assertIsNone(self.trim("go test ./...", "FAIL\n"))
        self.assertIsNone(self.trim("go test ./...", "ok  \tp\t0.1s\n"))

    def test_lint_keeps_each_finding(self):
        text = "".join(f"a.go:{i}:2: unused variable (unused)\n\tx := {i}\n\t^\n" for i in range(20))
        out = self.trim("golangci-lint run", text)
        self.assertEqual(out.count("unused variable"), 20)
        self.assertNotIn("^", out)

    def test_js(self):
        text = " ✓ src/a.test.ts (5 tests) 30ms\n" * 20 + (
            " FAIL  src/x.test.ts > shows it\nAssertionError: no\n")
        out = self.trim("npx vitest run", text)
        self.assertIn("AssertionError: no", out)
        self.assertNotIn("✓", out)

    def test_pytest_and_cargo(self):
        out = self.trim("pytest", "tests/test_a.py ........ [ 50%]\n" * 20 + "FAILED tests/test_b.py::x\n")
        self.assertIn("FAILED", out)
        self.assertNotIn("test_a.py", out)
        out = self.trim("cargo test", "test a::b ... ok\n" * 20 + "test c ... FAILED\n")
        self.assertIn("test c ... FAILED", out)
        self.assertNotIn("... ok", out)

    def test_next_build_keeps_a_code_frame(self):
        text = "├ ○ /users\n" * 20 + "Type error: x\n│ const a = 1\n"
        out = self.trim("npm run build", text)
        self.assertIn("│ const a = 1", out)
        self.assertNotIn("/users", out)


class Logs(TempCase):
    FAULTS = (
        "3 errors occurred", "request completed status=500", 'GET /x HTTP/1.1" 502 17', "unhealthy container",
        "goroutine panicked: nil map", "exit code 137 OOMKilled", "connection reset by peer", "errored",
        "NullPointerException at x", "ERROR: x", "level=warn msg=slow", "dial tcp: i/o timeout",
        "request timed out", "permission denied", "received SIGTERM", "worker crashed", "out of memory",
        "deadlock detected", '{"status": 503}', "exited with code 2", "failures: 2",
        '[GIN] 2026/12/22 - 10:00:00 | 500 | 1.2ms | 10.0.0.1 | POST "/orders"',
        "POST /orders 500 12.3 ms - 21",
        "CRITICAL:app:gateway", '{"level":50,"msg":"x"}', "SEVERE: x", "[emerg] 1#1: x",
        "host not found in upstream",
        "connect ECONNREFUSED 127.0.0.1:5432", "Cannot find module 'express'", "ENOSPC: disk",
        "UnhandledPromiseRejection", "Key (email)=(a@b.c) already exists.", "myerror: x")
    ROUTINE = (
        "listening on :8080", "GET /health 200 1ms", "exited with code 0", '{"status": 200}',
        "user 5012 signed in", "migration 14 applied", "POST /orders 201 5.1 ms - 500",
        "terrorist film added")

    def test_fault_words(self):
        for line in self.FAULTS:
            with self.subTest(line):
                self.assertTrue(trim.FAULT.search(line))
        for line in self.ROUTINE:
            with self.subTest(line):
                self.assertFalse(trim.FAULT.search(line))

    def test_keeps_faults_their_stack_and_the_tail(self):
        lines = [f"api-1  | GET /health 200 id={i}" for i in range(200)]
        lines[50:50] = ["api-1  | panic: boom", "api-1  | \tmain.go:12 +0x1d", "api-1  | after the stack"]
        out = trim.trim("docker compose logs api", "\n".join(lines), DEFAULT)
        self.assertIn("panic: boom", out)
        self.assertIn("main.go:12", out)
        self.assertNotIn("after the stack", out)
        self.assertIn("id=199", out)
        self.assertNotIn("id=100\n", out)

    def logs(self, *fault, prefix=""):
        routine = [f"{prefix}GET /health 200 id={i}" for i in range(90)]
        return trim.trim("docker logs api", "\n".join([*routine, *fault, *routine]), DEFAULT)

    def test_a_real_go_panic_stays_whole(self):
        panic = ["panic: runtime error: index out of range [5] with length 3", "", "goroutine 1 [running]:",
                 "main.(*Server).handleOrder(0xc000012345, {0x1, 0x2})", "\t/app/orders.go:42 +0x1d",
                 "created by net/http.(*Server).Serve in goroutine 1",
                 "\t/usr/local/go/server.go:3086 +0x5cb"]
        for prefix in ("", "api-1  | ", "2026-12-22T10:00:00.123456789Z "):
            with self.subTest(prefix=prefix):
                out = self.logs(*[prefix + line for line in panic], prefix=prefix)
                self.assertIn("\n".join(prefix + line for line in panic), out)
                self.assertNotIn("id=50", out)

    def test_other_traces_stay_whole(self):
        for lines in (
                ["Traceback (most recent call last):", '  File "a.py", line 1, in <module>', "KeyError: 'x'"],
                ["Traceback (most recent call last):", '  File "a.py", line 1, in <module>', "app.Halt: x"],
                ["TypeError: x is undefined", "    at charge (/app/pay.js:42:7)"],
                ["2026-12-22 10:00:00 UTC [12] ERROR:  duplicate key value", "2026-12-22 10:00:00 UTC [12] "
                 "DETAIL:  Key (id)=(5) is there.", "2026-12-22 10:00:00 UTC [12] STATEMENT:  insert"]):
            with self.subTest(lines[0]):
                self.assertIn("\n".join(lines), self.logs(*lines))

    def test_services_do_not_cut_each_others_trace(self):
        out = self.logs("api-1 | panic: x", "db-1  | checkpoint complete", "api-1 | \tmain.go:12",
                        prefix="web-1 | ")
        self.assertIn("main.go:12", out)
        self.assertNotIn("checkpoint", out)

    def test_a_very_long_line_is_read_quickly(self):
        import time
        start = time.time()
        for line in ("a" * 60_000, "a.b(" * 15_000, "." * 60_000):
            trim._logs(["ERROR: x", line])
            gate.verdict("npm test | tail", f"{line}\n" + ("." * 80 + "\n") * 300, False, DEFAULT)
        self.assertLess(time.time() - start, 3)

    def test_never_drops_logs_without_a_copy(self):
        (self.dir / "cache").write_text("not a folder")
        self.assertIsNone(trim.trim("docker logs api", "routine\n" * 200, DEFAULT))


class Limit(TempCase):
    TEXT = "".join(f"line {i}\n" for i in range(1, 3001))

    def setUp(self):
        super().setUp()
        self.cfg = config.build(self.root, {"limit": {"max_chars": 6000}})

    def test_off_by_default(self):
        self.assertIsNone(trim.limit("cat big.txt", self.TEXT, DEFAULT))

    def test_hides_the_middle_and_names_it(self):
        out = trim.limit("cat big.txt", self.TEXT, self.cfg)
        self.assertLess(len(out), 6400)
        first, last = map(int, re.search(r"output lines (\d+)-(\d+) hidden", out).groups())
        self.assertIn(f"line {first - 1}\n[", out)
        self.assertIn(f"there.]\nline {last + 1}\n", out)
        self.assertTrue(out.endswith("line 3000\n"))
        path = Path(re.search(r"full output: (\S+)\. Read", out).group(1))
        self.assertEqual(path.read_text(encoding="utf-8"), self.TEXT)

    def test_leaves_these_whole(self):
        for command in ("sed -n '1,900p' big.txt", "NO_TRIM=1 cat big.txt", "head -900 big.txt",
                        "./run.sh", 'echo "cat big.txt"'):
            with self.subTest(command):
                self.assertIsNone(trim.limit(command, self.TEXT, self.cfg))
        self.assertIsNone(trim.limit("cat big.txt", "short\n", self.cfg))
        self.assertIsNone(trim.limit("cat min.js", "x" * 9000, self.cfg))

    def test_never_cuts_without_a_copy(self):
        (self.dir / "cache").write_text("not a folder")
        self.assertIsNone(trim.limit("cat big.txt", self.TEXT, self.cfg))


class Hook(TempCase):
    def event(self, **change):
        response = {"stdout": OK, "stderr": "note", "interrupted": False, "isImage": False,
                    **change.pop("response", {})}
        return {"hook_event_name": "PostToolUse", "tool_name": "Bash",
                "tool_input": {"command": "go test ./..."}, "tool_response": response, **change}

    def test_replaces_stdout_and_keeps_the_other_fields(self):
        out = trim.hook(self.event(), DEFAULT)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        self.assertEqual(out["updatedToolOutput"]["stderr"], "note")
        self.assertIn(trim.MARK, out["updatedToolOutput"]["stdout"])

    def test_leaves_other_results_alone(self):
        for event in (self.event(tool_name="Read"), self.event(tool_response="Exit code 1"),
                      self.event(tool_input={}), self.event(response={"isImage": True}),
                      self.event(response={"interrupted": True}),
                      self.event(response={"backgroundTaskId": "b1"}),
                      self.event(response={"persistedOutputPath": "/x"})):
            self.assertIsNone(trim.hook(event, DEFAULT))


if __name__ == "__main__":
    unittest.main()
