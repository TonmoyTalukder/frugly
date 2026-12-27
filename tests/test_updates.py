"""Automatic updates: a choice of the user, written where Claude Code reads it."""
from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from helpers import TempCase

from frugly import cli, files, updates


class Updates(TempCase):
    def setUp(self):
        super().setUp()
        self.home = self.dir / "claude"
        self.settings = self.home / "settings.json"
        (self.home / "plugins").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        for name in (*updates.BLOCKERS, "FORCE_AUTOUPDATE_PLUGINS", "CLAUDE_CODE_ENTRYPOINT"):
            os.environ.pop(name, None)

    def known(self, **more) -> None:
        (self.home / "plugins/known_marketplaces.json").write_text(
            json.dumps({"frugly": {"source": updates.SOURCE, **more}}), encoding="utf-8")

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = cli.main(list(args))
        return status, out.getvalue()

    def test_on_and_off(self):
        self.known()
        self.settings.write_text('{"theme": "dark", "extraKnownMarketplaces": {"other": {"source": {}}}}',
                                 encoding="utf-8")
        self.assertIs(updates.is_on(), False)
        self.assertIn("are on", self.run_cli("auto-update", "on")[1])
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["theme"], "dark")
        self.assertEqual(data["extraKnownMarketplaces"], {
            "other": {"source": {}}, "frugly": {"source": updates.SOURCE, "autoUpdate": True}})
        self.assertTrue((self.home / "settings.json.bak").is_file())
        self.assertIn("already", self.run_cli("auto-update", "on")[1])
        self.assertIn("are off", self.run_cli("auto-update", "off")[1])
        self.assertIs(updates.is_on(), False)

    def test_the_choice_from_the_plugin_menu_counts(self):
        self.known(autoUpdate=True)
        self.assertIs(updates.is_on(), True)
        updates.set_to(False)  # the settings win over the menu
        self.assertIs(updates.is_on(), False)

    def test_init_names_it_and_never_turns_it_on(self):
        self.known()
        self.assertIn("frugly auto-update on", self.run_cli("init")[1])
        self.assertIs(updates.is_on(), False)
        self.assertFalse(self.settings.exists())
        updates.set_to(True)
        self.assertNotIn("auto-update", self.run_cli("init")[1])

    def test_without_the_plugin(self):
        self.assertIsNone(updates.is_on())
        self.assertNotIn("auto-update", self.run_cli("init")[1])
        status, out = self.run_cli("auto-update", "on")
        self.assertEqual(status, 2)
        self.assertIn("by hand", out)
        self.assertFalse(self.settings.exists())
        self.assertNotIn("codex", self.run_cli("auto-update")[1])

    def in_codex(self) -> None:
        (self.dir / "codex-home/.tmp/marketplaces/frugly").mkdir(parents=True)

    def test_codex_alone_gets_its_own_commands(self):
        self.in_codex()
        status, out = self.run_cli("auto-update", "on")
        self.assertEqual(status, 2)
        shown = self.run_cli("auto-update")
        self.assertEqual(shown[0], 0)
        for text in (out, shown[1]):
            self.assertLess(text.index("codex plugin marketplace upgrade frugly"),
                            text.index("codex plugin add frugly@frugly"))
            self.assertIn("/hooks", text)
        self.assertFalse(self.settings.exists())

    def test_the_command_fits_how_frugly_was_installed(self):
        for path, command in (("/home/a/.local/share/pipx/venvs/frugly/lib/x/updates.py", "pipx install --force "),
                              ("/home/a/.local/share/uv/tools/frugly/lib/x/updates.py", "uv tool install --force "),
                              ("/home/a/projects/pipx/frugly/updates.py", "by hand")):
            with self.subTest(path=path), mock.patch.object(updates, "HERE", Path(path)):
                self.assertIn(command, updates.by_hand())
                self.assertNotIn("codex", updates.by_hand())
        self.in_codex()
        with mock.patch.object(updates, "HERE", Path("/a/pipx/venvs/frugly/updates.py")):
            self.assertIn("pipx install", updates.by_hand())  # the command and the plugin are two installations
            self.assertIn("codex plugin add", updates.by_hand())

    def test_with_both_it_says_that_codex_is_not_updated(self):
        self.known()
        self.in_codex()
        for text in (updates.set_to(True), updates.set_to(True), updates.status()):
            self.assertIn("codex plugin marketplace upgrade frugly", text[-1])
        self.assertNotIn("codex", "".join(updates.set_to(False)))

    def test_damaged_settings_stay(self):
        self.known()
        self.settings.write_text("{broken", encoding="utf-8")
        with self.assertRaises(files.FileError):
            updates.set_to(True)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{broken")

    def test_it_says_when_something_stops_the_updates(self):
        self.known()
        with mock.patch.dict(os.environ, {"DISABLE_AUTOUPDATER": "1"}):
            self.assertIn("DISABLE_AUTOUPDATER", updates.set_to(True)[-1])
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}):
                self.assertEqual(len(updates.status()), 1)  # set by the app, not by the user
                self.settings.write_text('{"env": {"DISABLE_AUTOUPDATER": "1"}}', encoding="utf-8")
                self.known(autoUpdate=True)
                self.assertIn("DISABLE_AUTOUPDATER", updates.status()[-1])


if __name__ == "__main__":
    unittest.main()
