"""The findings file: rows that are safe to share, and a log that never stops a hook."""
from __future__ import annotations

import io
import json
import os
import subprocess
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from helpers import TempCase, Transcript

from frugly import cli, config, findings, gate, install, trim

LOG = ".frugly/findings.md"
OK_RUN = "".join(f"ok  \tshop/internal/p{i}\t0.00{i}s\n" for i in range(9))


class Findings(TempCase):
    def setUp(self):
        super().setUp()
        self.put(".frugly.json", '{"presets": ["go", "docker"]}')

    def config(self):
        return config.load(self.root)

    def rows(self) -> list[str]:
        text = self.read(LOG) if (self.root / LOG).is_file() else ""
        return [line.split(" | ", 2)[2].removesuffix(" |") for line in text.splitlines()
                if findings.ROW.match(line)]

    def run_cli(self, *args: str, event: dict | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), \
                mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), \
                mock.patch("sys.stdin", io.StringIO(json.dumps(event or {}))):
            status = cli.main(list(args))
        return status, out.getvalue(), err.getvalue()

    def bash(self, command: str, output: str) -> dict:
        return {"tool_name": "Bash", "hook_event_name": "PostToolUse", "cwd": str(self.root),
                "session_id": "s", "tool_input": {"command": command}, "tool_response": {"stdout": output}}

    def compaction(self, log: Transcript) -> dict:
        return {"trigger": "auto", "session_id": "s", "cwd": str(self.root), "transcript_path": log.write()}

    # --- what is logged

    def test_a_trim(self):
        trim.hook(self.bash("go test ./...", OK_RUN), self.config())
        self.assertRegex(self.rows()[0], r"^trim \| go test: 9 lines hidden, \d+ to \d+ characters$")

    def test_signs_that_a_trim_hid_too_much(self):
        trim.hook(self.bash("NO_TRIM=1 go test ./...", OK_RUN), self.config())
        trim.hook(self.bash("grep p3 ~/.cache/frugly/outputs/output-ab_12.txt", "x"), self.config())
        self.assertEqual(self.rows(), ["trim | the full output was asked for, with NO_TRIM=1",
                                       "trim | a saved full output was opened in the shell"])

    def test_a_postponed_compaction_and_its_end(self):
        log = Transcript(self.dir).bash("go test ./...", "Exit code 1\n--- FAIL: TestA", True)
        self.assertTrue(gate.gate(self.compaction(log), self.config(), now=1000))
        log.bash("go test ./...", "ok", context=420_000)
        self.assertIsNone(gate.gate(self.compaction(log), self.config(), now=1000 + 15 * 60))
        log.call(300_000)
        self.assertIsNone(gate.gate(self.compaction(log), self.config(), now=9000))
        self.assertEqual(self.rows(), [
            "gate | compaction postponed at 410k tokens: a check failed, seen in its exit status, known tool",
            "gate | compaction ran at 420k tokens after it waited 15 min: no check is failing",
            "gate | compaction ran at 300k tokens: no check is failing"])

    def test_a_compaction_by_hand_ends_the_wait(self):
        (self.root / ".git").rmdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        log = Transcript(self.dir).bash("go test ./... | tail", "--- FAIL: TestA")
        self.assertTrue(gate.gate(self.compaction(log), self.config()))
        self.run_cli("hook", "recap", event={"session_id": "s", "cwd": str(self.root)})
        self.assertIn("seen in its output, known tool", self.rows()[0])
        # .frugly.json is the one file: the folder of the log hides itself from Git.
        self.assertEqual(self.rows()[1], "recap | after a compaction by hand, while the gate waited, "
                                         "with 1 uncommitted files")
        self.assertNotIn("waiting_since", gate.load_state("s"))

    def test_the_idle_rule(self):
        now = time.time()
        log = Transcript(self.dir).call(240_000, when=now - 90 * 60 - 5)
        event = {"prompt": "go on", "session_id": "s", "transcript_path": log.write()}
        self.assertTrue(gate.idle(event, self.config(), now))
        self.assertIsNone(gate.idle(event, self.config(), now + 60))
        self.assertEqual(self.rows(), ["idle | a message was held at 240k tokens, after 90 min",
                                       "idle | sent again without /compact, at 240k tokens"])

    def test_an_error_in_a_hook_without_its_message(self):
        with mock.patch.object(trim, "trim", side_effect=ValueError("/srv/secret-project")):
            status, _, _ = self.run_cli("hook", "trim", event=self.bash("go test", "x"))
        self.assertEqual(status, 1)
        self.assertRegex(self.rows()[0], r"^error \| trim: ValueError in trim\.py, line \d+$")

    # --- it is safe to share

    def test_no_row_tells_anything_about_the_project(self):
        self.put(".frugly.json", json.dumps({
            "presets": ["go"], "checks": [r"\bzz-verify\b"], "limit": {"max_chars": 2000},
            "trim": {"profiles": [{"name": "zz-verify", "command": "zz-verify", "drop": ["^zz-ok"]}]}}))
        settings = self.config()
        trim.hook(self.bash("zz-verify zz-path", "zz-ok line that is routine\n" * 20), settings)
        trim.hook(self.bash("cat zz-file", "zz-line\n" * 900), settings)
        log = Transcript(self.dir).bash("zz-verify | tail", "2 checks failed zz-secret")
        self.assertTrue(gate.gate(self.compaction(log), settings))
        held = Transcript(self.dir).bash("frugly hold zz-step", f"{gate.HOLD_SET} (zz-step). Automatic")
        self.assertIn("zz-step", gate.gate(dict(self.compaction(held), session_id="zz-2"), settings))
        self.run_cli("hook", "recap", event={"session_id": "zz-2", "cwd": str(self.root)})
        self.assertGreaterEqual(len(self.rows()), 4)
        text = self.read(LOG)
        self.assertNotIn("zz-", text)
        self.assertNotIn(str(self.dir), text)

    def test_git_does_not_see_it(self):
        (self.root / ".git").rmdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        findings.add(self.config(), "note", "x")
        seen = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain", "-uall"],
                              capture_output=True, text=True, check=True).stdout
        self.assertEqual(seen, "?? .frugly.json\n")

    def test_it_never_follows_a_link(self):
        target = self.dir / "outside.txt"
        target.write_text("mine\n", encoding="utf-8")
        (self.root / ".frugly").mkdir()
        (self.root / LOG).symlink_to(target)
        self.assertFalse(findings.add(self.config(), "note", "x"))
        (self.root / LOG).unlink()
        (self.root / ".frugly/.gitignore").unlink()
        (self.root / ".frugly").rmdir()
        outside = self.dir / "outside"
        outside.mkdir()
        (self.root / ".frugly").symlink_to(outside)
        self.assertFalse(findings.add(self.config(), "note", "x"))
        install.init(self.root, ["claude"])
        self.assertEqual((target.read_text(encoding="utf-8"), list(outside.iterdir())), ("mine\n", []))

    # --- when it is off, broken or full

    def test_off_without_a_setup_or_with_the_setting(self):
        for text in (None, '{"findings": false}'):
            with self.subTest(text=text):
                (self.root / ".frugly.json").unlink(missing_ok=True)
                if text:
                    self.put(".frugly.json", text)
                self.assertFalse(findings.add(self.config(), "note", "x"))
                self.assertFalse((self.root / ".frugly").exists())
                self.assertNotIn("frugly note", "".join(
                    install.starter.rules_for(self.config(), "CLAUDE.md")) if text else "")

    def test_a_log_that_cannot_be_written_stops_nothing(self):
        self.put(".frugly", "a file, not a folder")
        self.assertIsNotNone(trim.hook(self.bash("go test ./...", OK_RUN), self.config()))

    def test_a_full_file(self):
        findings.add(self.config(), "note", "x")
        with mock.patch.object(findings, "MAX_BYTES", 10):
            self.assertFalse(findings.add(self.config(), "note", "y"))
            self.assertIn("full", "\n".join(findings.summary(self.config())))

    # --- people

    def test_notes(self):
        self.assertEqual(self.run_cli("note", "a | b\n| c")[0], 0)
        self.put(LOG, self.read(LOG).rstrip("\n"))  # as an editor can leave it
        self.assertEqual(self.run_cli("note", "second", "one")[0], 0)
        self.assertEqual(self.rows(), ["note | a \\| b \\| c", "note | second one"])
        self.assertEqual(self.run_cli("note", "x" * 501)[0], 2)
        status, out, _ = self.run_cli("findings")
        self.assertEqual(status, 0)
        self.assertIn("Rows: note 2", out)

    def test_a_note_without_a_setup(self):
        (self.root / ".frugly.json").unlink()
        status, _, err = self.run_cli("note", "x")
        self.assertEqual(status, 1)
        self.assertIn("frugly init", err)

    def test_answers_stay(self):
        findings.add(self.config(), "note", "one")
        self.put(LOG, self.read(LOG).replace("**What helped?**", "**What helped?**\n\nThe recap."))
        findings.add(self.config(), "note", "two")
        self.assertIn("The recap.", self.read(LOG))
        self.assertEqual(self.read(LOG).count(findings.TITLE), 1)
        self.assertEqual(len(self.rows()), 2)

    def test_a_worktree_writes_to_the_main_checkout(self):
        tree = self.dir / "tree"
        tree.mkdir()
        (tree / ".git").write_text(f"gitdir: {self.root}/.git/worktrees/tree\n", encoding="utf-8")
        (tree / ".frugly.json").write_text("{}", encoding="utf-8")
        self.assertTrue(findings.add(config.load(tree), "note", "from a worktree"))
        self.assertEqual(self.rows(), ["note | from a worktree"])
        self.assertFalse((tree / ".frugly").exists())

    def test_init_and_uninstall(self):
        lines = install.init(self.root, ["claude"], dry_run=True)
        self.assertFalse((self.root / ".frugly").exists())
        self.assertTrue(any("would create" in line and "findings.md" in line for line in lines))
        install.init(self.root, ["claude"])
        self.assertIn("- Toolchains: go, docker", self.read(LOG))
        findings.add(self.config(), "note", "keep me")
        self.assertEqual(install.init(self.root, ["claude"]), ["nothing to change"])
        self.assertIn("frugly note", self.read("CLAUDE.md"))
        self.assertIn(".frugly/", install.uninstall(self.root)[-1])
        self.assertIn("keep me", self.read(LOG))


if __name__ == "__main__":
    unittest.main()
