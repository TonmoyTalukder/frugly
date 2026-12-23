"""The link that makes the command of the plugin work in the user's own terminal."""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from helpers import TempCase

from frugly import terminal


class Terminal(TempCase):
    def setUp(self):
        super().setUp()
        self.home = self.dir.resolve() / "home"
        plugins = self.home / ".claude/plugins"
        self.cached = plugins / "cache/frugly/frugly/1.0/bin/frugly"
        self.market = plugins / "marketplaces/frugly/bin/frugly"
        for path in (self.cached, self.market):
            path.parent.mkdir(parents=True)
            path.write_text("#!/bin/sh\n", encoding="utf-8")
        self.command = self.home / ".local/bin/frugly"
        env = mock.patch.dict(os.environ, {
            "HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.home / ".claude"),
            "PATH": os.pathsep.join([str(self.cached.parent), str(self.command.parent)])})
        env.start()
        self.addCleanup(env.stop)

    def test_the_link_survives_an_update(self):
        lines = terminal.link(dry_run=True, source=self.cached)
        self.assertTrue(lines[0].startswith("would create"))
        self.assertFalse(self.command.parent.exists())
        self.assertTrue(terminal.link(source=self.cached)[0].startswith("created"))
        self.assertEqual(Path(os.readlink(self.command)), self.market)  # no version in the path
        self.assertEqual(terminal.link(source=self.cached), [])

    def test_the_codex_plugin(self):
        codex = self.home / ".codex"
        cached = codex / "plugins/cache/frugly/frugly/1.0/bin/frugly"
        market = codex / ".tmp/marketplaces/frugly/bin/frugly"
        for path in (cached, market):
            path.parent.mkdir(parents=True)
            path.write_text("#!/bin/sh\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(codex), "PATH": str(self.command.parent)}):
            for source in (cached, market):
                with self.subTest(source=source):
                    self.assertTrue(terminal.link(source=source)[0].startswith("created"))
                    self.assertEqual(Path(os.readlink(self.command)), market)
                    self.assertEqual(terminal.link(source=self.cached), [])  # the other plugin is there too
                    self.command.unlink()
            self.command.symlink_to(market)
            market.unlink()  # the Codex plugin is gone, the one of Claude Code takes over
            self.assertTrue(terminal.link(source=self.cached)[0].startswith("created"))
            self.assertEqual(Path(os.readlink(self.command)), self.market)

    def test_another_command_stays(self):
        other = self.dir / "pipx/frugly"
        other.parent.mkdir()
        other.write_text("mine", encoding="utf-8")
        with mock.patch.dict(os.environ, {"PATH": f"{self.cached.parent}{os.pathsep}{other.parent}"}):
            self.assertEqual(terminal.link(source=self.cached), [])
            self.assertFalse(self.command.is_symlink())
        self.command.parent.mkdir(parents=True)
        self.command.write_text("mine", encoding="utf-8")
        with mock.patch.dict(os.environ, {"PATH": str(self.cached.parent)}):
            self.assertIn("not on your PATH", terminal.link(source=self.cached)[0])
        self.assertEqual(self.command.read_text(encoding="utf-8"), "mine")

    def test_a_broken_link(self):
        self.command.parent.mkdir(parents=True)
        self.command.symlink_to(self.dir / "gone")
        self.assertIn("it stays", terminal.link(source=self.cached)[0])
        self.command.unlink()
        self.command.symlink_to(self.market.parents[2] / "old/bin/frugly")
        self.assertTrue(terminal.link(source=self.cached)[0].startswith("created"))
        self.assertTrue(self.command.exists())

    def test_a_folder_that_is_not_on_the_path(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.cached.parent)}):
            self.assertIn("not on your PATH yet", terminal.link(source=self.cached)[-1])

    def test_it_says_what_to_run_when_it_cannot_write(self):
        with mock.patch.object(Path, "symlink_to", side_effect=PermissionError(13, "Permission denied")):
            self.assertIn(f"ln -s {self.market} {self.command}", terminal.link(source=self.cached)[0])

    def test_nothing_for_a_clone_or_pipx(self):
        self.assertEqual(terminal.link(), [])
        self.assertFalse(self.command.is_symlink())


if __name__ == "__main__":
    unittest.main()
