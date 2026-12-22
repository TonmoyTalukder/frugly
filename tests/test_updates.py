"""Automatic updates: a choice of the user, written where Claude Code reads it."""
from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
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
