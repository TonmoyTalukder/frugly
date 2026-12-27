"""Settings changed from the terminal: the right type, the right file, and nothing written after an error."""
from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from helpers import TempCase

from frugly import cli, config, install, settings


class Settings(TempCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(settings.VARIABLE, None)

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = cli.main(list(args))
        return status, out.getvalue()

    def ok(self, *args: str) -> str:
        status, out = self.run_cli(*args)
        self.assertEqual(status, 0, out)
        return out

    def fails(self, *args: str) -> str:
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        status, out = self.run_cli(*args)
        self.assertEqual(status, 2, out)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        return out

    def file(self, rel: str = config.FILENAME) -> dict:
        return json.loads(self.read(rel))

    def test_the_window_goes_where_claude_code_reads_it(self):
        self.put("go.mod", "module x")
        install.init(self.root, ["claude"])
        self.assertIn("300,000 -> 200,000", self.ok("compact-window", "200k"))
        self.assertEqual(self.file()["compact"], {"window": 200_000})
        self.assertEqual(self.file()["presets"], ["go"])
        self.assertEqual(self.file(install.SETTINGS)["autoCompactWindow"], 200_000)
        self.assertIn("hooks", self.file(install.SETTINGS))
        self.assertIn("200,000 tokens (from .claude/settings.json)", self.ok("compact-window"))
        self.ok("set", "compact.window", "250_000")
        self.assertEqual(self.file(install.SETTINGS)["autoCompactWindow"], 250_000)
        self.ok("compact-window", "default")
        self.assertNotIn("compact", self.file())
        self.assertEqual(self.file(install.SETTINGS)["autoCompactWindow"], 300_000)
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)
        self.assertEqual(list(self.root.rglob("*.bak")), [])

    def test_a_window_for_one_person(self):
        install.init(self.root, ["claude"])
        self.ok("compact-window", "default", "--local")
        self.assertFalse((self.root / install.LOCAL_SETTINGS).exists())
        self.put(install.LOCAL_SETTINGS, '{"theme": "dark"}')
        before = self.read(config.FILENAME), self.read(install.SETTINGS)
        self.assertIn("150,000 tokens (from .claude/settings.local.json)",
                      self.ok("compact-window", "150k", "--local"))
        self.assertEqual(self.file(install.LOCAL_SETTINGS), {"theme": "dark", "autoCompactWindow": 150_000})
        self.assertEqual(before, (self.read(config.FILENAME), self.read(install.SETTINGS)))
        self.assertIn("150,000 tokens", self.ok("compact-window", "400k"))  # says that the own one still wins
        self.ok("compact-window", "default", "--local")
        self.assertEqual(self.file(install.LOCAL_SETTINGS), {"theme": "dark"})
        self.fails("compact-window", "--local")

    def test_what_else_decides_about_the_window(self):
        install.init(self.root, ["claude"])
        self.assertIn("never waits", self.ok("compact-window", "800k"))
        with mock.patch.dict(os.environ, {settings.VARIABLE: "120000"}):
            self.assertIn(settings.VARIABLE, self.ok("compact-window"))

    def test_wrong_sizes(self):
        install.init(self.root, ["claude"])
        self.assertIn("Did you mean 200k?", self.fails("compact-window", "200"))
        for size in ("99k", "0", "big", "1.5", "200kb", "--5"):
            with self.subTest(size=size):
                self.fails("set", "--", "compact.window", size)

    def test_codex_only(self):
        install.init(self.root, ["agents"])
        self.assertIn("for Claude Code", self.ok("compact-window", "200k"))
        self.assertFalse((self.root / install.SETTINGS).exists())

    def test_each_type(self):
        install.init(self.root, ["claude"])
        for name, words, value in (("idle.enabled", ["off"], False),
                                   ("idle.min_context", ["1.5M"], 1_500_000),
                                   ("presets", ["go,node"], ["go", "node"]),
                                   ("checks", [r"^make a\b", "a,b"], [r"^make a\b", "a,b"]),
                                   ("generate.title", ["Our rules"], "Our rules")):
            with self.subTest(name=name):
                self.ok("set", name, *words)
                self.assertEqual(settings.value_of(self.file(), name), value)
                self.assertIn(f"* {name} ", self.ok("set"))
                self.ok("set", name, "default")
                self.assertNotIn(f"* {name} ", self.ok("set"))

    def test_the_files_that_depend_on_a_setting_follow(self):
        install.init(self.root, ["claude"])
        self.assertIn("frugly note", self.read("CLAUDE.md"))
        self.ok("set", "findings", "off")
        self.assertNotIn("frugly note", self.read("CLAUDE.md"))
        self.ok("set", "hooks", "off")
        self.assertNotIn("hooks", self.file(install.SETTINGS))
        self.ok("set", "hooks", "on")
        self.assertIn("hooks", self.file(install.SETTINGS))
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)

    def test_errors_change_nothing(self):
        self.assertIn("frugly init", self.fails("set", "findings", "off"))
        install.init(self.root, ["claude"])
        self.assertIn("Did you mean compact.window?", self.fails("set", "compact.windw", "200k"))
        for args in (["findings", "maybe"], ["presets", "cobol"], ["checks", "("], ["generate.skill_line_caps", "x"],
                     ["limit.max_chars", "5"], ["launcher", "/abs/frugly"], ["findings", "on", "off"]):
            with self.subTest(args=args):
                self.fails("set", *args)

    def test_a_setting_that_was_taken_out_says_so(self):
        install.init(self.root, ["claude"])
        self.assertIn("limit.max_chars", self.fails("set", "trim.enabled", "off"))

    def test_a_wrong_value_can_be_repaired(self):
        self.put(config.FILENAME, '{"findings": "yes"}')
        self.ok("set", "findings", "off")
        self.assertIs(self.file()["findings"], False)

    def test_every_setting_can_be_shown(self):
        out = self.ok("set")
        for name in settings.names():
            self.assertIn(f" {name} ", out)
            self.ok("set", name)


if __name__ == "__main__":
    unittest.main()
