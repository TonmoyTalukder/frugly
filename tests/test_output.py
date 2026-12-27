"""After a shell command: the limit for long reads, its saved copy, and what the hook leaves alone."""
from __future__ import annotations

import os
import re
import stat
import unittest
from pathlib import Path

from helpers import DEFAULT, TempCase

from frugly import config, output


class Copy(TempCase):
    def test_it_is_for_this_user_only(self):
        path = output.save_full("secret")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(Path(path).read_text(), "secret")

    def test_it_goes_to_the_scratchpad_when_there_is_one(self):
        self.assertTrue(output.save_full("x", str(self.dir)).startswith(str(self.dir / "frugly")))

    def test_old_copies_are_removed(self):
        old = Path(output.save_full("x"))
        os.utime(old, (1, 1))
        output.save_full("y")
        self.assertFalse(old.exists())


class Limit(TempCase):
    TEXT = "".join(f"line {i}\n" for i in range(1, 3001))

    def setUp(self):
        super().setUp()
        self.cfg = config.build(self.root, {"limit": {"max_chars": 6000}})

    def test_off_by_default(self):
        self.assertIsNone(output.limit("cat big.txt", self.TEXT, DEFAULT))

    def test_hides_the_middle_and_names_it(self):
        out = output.limit("cat big.txt", self.TEXT, self.cfg)
        self.assertLess(len(out), 6400)
        first, last = map(int, re.search(r"output lines (\d+)-(\d+) hidden", out).groups())
        self.assertIn(f"line {first - 1}\n[", out)
        self.assertIn(f"there.]\nline {last + 1}\n", out)
        self.assertTrue(out.endswith("line 3000\n"))
        path = Path(re.search(r"full output: (\S+)\. Read", out).group(1))
        self.assertEqual(path.read_text(encoding="utf-8"), self.TEXT)

    def test_leaves_these_whole(self):
        for command in ("sed -n '1,900p' big.txt", "head -900 big.txt",
                        "./run.sh", 'echo "cat big.txt"'):
            with self.subTest(command):
                self.assertIsNone(output.limit(command, self.TEXT, self.cfg))
        self.assertIsNone(output.limit("cat big.txt", "short\n", self.cfg))
        self.assertIsNone(output.limit("cat min.js", "x" * 9000, self.cfg))

    def test_never_cuts_without_a_copy(self):
        (self.dir / "cache").write_text("not a folder")
        self.assertIsNone(output.limit("cat big.txt", self.TEXT, self.cfg))


class Hook(TempCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.build(self.root, {"limit": {"max_chars": 6000}})

    def event(self, **change):
        response = {"stdout": Limit.TEXT, "stderr": "note", "interrupted": False, "isImage": False,
                    **change.pop("response", {})}
        return {"hook_event_name": "PostToolUse", "tool_name": "Bash",
                "tool_input": {"command": "cat big.txt"}, "tool_response": response, **change}

    def test_replaces_stdout_and_keeps_the_other_fields(self):
        out = output.hook(self.event(), self.cfg)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        self.assertEqual(out["updatedToolOutput"]["stderr"], "note")
        self.assertIn("[frugly limit:", out["updatedToolOutput"]["stdout"])

    def test_a_passing_test_run_stays_as_it_is(self):
        run = "".join(f"ok  \texample.com/p{i}\t0.01s\n" for i in range(900))
        event = self.event(tool_input={"command": "go test ./..."}, response={"stdout": run})
        self.assertIsNone(output.hook(event, self.cfg))

    def test_leaves_other_results_alone(self):
        for event in (self.event(tool_name="Read"), self.event(tool_response="Exit code 1"),
                      self.event(tool_input={}), self.event(response={"isImage": True}),
                      self.event(response={"interrupted": True}),
                      self.event(response={"backgroundTaskId": "b1"}),
                      self.event(response={"persistedOutputPath": "/x"})):
            self.assertIsNone(output.hook(event, self.cfg))


if __name__ == "__main__":
    unittest.main()
