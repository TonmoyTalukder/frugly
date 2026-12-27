from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from helpers import REPO, TempCase, Transcript

from frugly import config, install, measure, rules
from frugly.files import FileError

OTHER = {"type": "command", "command": "my-own-check"}


class Install(TempCase):
    def init(self, *platforms, **kwargs):
        return install.init(self.root, list(platforms or ("claude",)), **kwargs)

    def settings(self):
        return json.loads(self.read(".claude/settings.json"))

    def test_init_twice_changes_nothing_the_second_time(self):
        self.put("go.mod", "module x\n")
        self.init("claude", "agents", "gemini")
        self.assertEqual(json.loads(self.read(".frugly.json")), {"presets": ["go"]})
        self.assertEqual(self.settings()["autoCompactWindow"], 300_000)
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(self.init("claude", "agents", "gemini"), ["nothing to change"])
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertEqual(install.doctor(self.root)[1], 0)

    def test_init_then_uninstall_gives_the_user_files_back(self):
        settings = {"autoCompactWindow": 500_000, "permissions": {"allow": ["Bash(ls)"]},
                    "hooks": {"PostToolUse": [{"matcher": "Bash", "hooks": [OTHER]}], "Stop": []}}
        self.put(".claude/settings.json", json.dumps(settings, indent=2) + "\n")
        for text in ("# Mine\n\nText.\n", "# Mine, no newline at the end"):
            self.put("CLAUDE.md", text)
            messages = self.init()
            self.assertTrue(any("Kept your autoCompactWindow" in m for m in messages))
            self.assertIn(OTHER, self.settings()["hooks"]["PostToolUse"][0]["hooks"])
            install.uninstall(self.root)
            self.assertEqual(self.settings(), settings)
            self.assertEqual(self.read("CLAUDE.md").rstrip("\n"), text.rstrip("\n"))

    def test_uninstall_removes_a_file_that_held_only_the_block(self):
        self.init()
        install.uninstall(self.root)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertNotIn("hooks", self.settings())

    def test_a_shared_group_keeps_the_other_hook(self):
        own = {"type": "command", "command": "frugly hook trim"}
        settings = {"hooks": {"PostToolUse": [{"matcher": "Bash", "hooks": [own, OTHER]}]}}
        self.assertEqual(install.strip_hooks(settings)["hooks"]["PostToolUse"],
                         [{"matcher": "Bash", "hooks": [OTHER]}])

    def test_settings_that_cannot_be_parsed_stop_everything(self):
        self.put(".claude/settings.json", '{"a": 1, // comment\n}')
        with self.assertRaises(FileError):
            self.init()
        self.assertFalse((self.root / ".frugly.json").exists())
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_dry_run_writes_nothing(self):
        self.assertTrue(any("would create" in m for m in self.init(dry_run=True)))
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file()], [])

    def test_a_changed_file_has_a_backup(self):
        self.put("CLAUDE.md", "# Mine\n")
        self.init()
        self.assertEqual(self.read("CLAUDE.md.bak"), "# Mine\n")

    def test_an_earlier_backup_is_never_overwritten(self):
        self.put("CLAUDE.md.bak", "my older notes, the only copy\n")
        self.put("CLAUDE.md", "# Mine\n")
        self.init()
        self.assertEqual(self.read("CLAUDE.md.bak"), "my older notes, the only copy\n")
        self.assertEqual(self.read("CLAUDE.md.1.bak"), "# Mine\n")
        install.uninstall(self.root)
        self.init()  # the same text needs no third copy
        self.assertEqual(len(list(self.root.glob("CLAUDE.md*.bak"))), 3)

    def test_a_damaged_marker_loses_no_text(self):
        text = f"# Mine\n\n{rules.START}\nold\n\nNever deploy on Friday.\n"
        self.put("CLAUDE.md", text)
        for _ in range(2):
            with self.assertRaises(FileError):
                self.init()
        with self.assertRaises(FileError):
            install.uninstall(self.root)
        self.assertEqual(self.read("CLAUDE.md"), text)
        self.assertFalse((self.root / ".claude").exists())
        self.assertTrue(any("has no partner" in line for line in install.doctor(self.root)[0]))

    def test_files_that_cannot_be_read_or_written(self):
        (self.root / "CLAUDE.md").write_bytes(b"# R\xe9gles\n")
        for command in ("init", "uninstall", "doctor"):
            out = self.cli(command)
            self.assertNotIn("Traceback", out.stderr)
            self.assertIn("not UTF-8", out.stdout + out.stderr)
            self.assertNotEqual(out.returncode, 0)
        self.assertFalse((self.root / ".frugly.json").exists())

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs file permissions")
    def test_a_failure_in_the_middle_changes_nothing(self):
        self.put(".claude/settings.json", "{}\n")
        folder = self.root / ".claude"
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        with self.assertRaises(FileError):
            self.init()
        self.assertEqual([p.name for p in self.root.iterdir() if p.is_file()], [])
        folder.chmod(0o755)
        self.put("CLAUDE.md", "# Mine\n").chmod(0o444)
        self.init()
        install.uninstall(self.root)
        self.assertEqual(self.read("CLAUDE.md"), "# Mine\n")

    def test_a_rules_file_that_is_a_link(self):
        for start in ("# X\n", ""):
            with self.subTest(start=start):
                self.put("AGENTS.md", start)
                for name in ("CLAUDE.md", "GEMINI.md"):
                    (self.root / name).unlink(missing_ok=True)
                    (self.root / name).symlink_to("AGENTS.md")
                names = list(install.PLATFORMS)
                install.init(self.root, names, skills=["change-workflow"])
                self.assertIn("load the `change-workflow` skill", self.read("AGENTS.md"))
                self.assertIn("frugly hold", self.read("AGENTS.md"))  # Claude reads it too
                self.assertEqual(self.init(*names), ["nothing to change"])
                self.assertEqual(self.init(), ["nothing to change"])
                lines = install.doctor(self.root)[0]
                self.assertFalse(any("rules block" in m and "warning" in m for m in lines))
                install.uninstall(self.root)
                self.assertTrue((self.root / "CLAUDE.md").is_symlink())
                self.assertEqual(self.read("AGENTS.md"), start)

    def test_a_shared_skills_folder(self):
        (self.root / ".agents/skills").mkdir(parents=True)
        (self.root / ".claude").mkdir()
        (self.root / ".claude/skills").symlink_to("../.agents/skills")
        self.init("claude", "agents", skills=["change-workflow", "ask-first"])
        self.assertTrue(any("Left in place" in m for m in install.uninstall(self.root)))
        self.assertTrue((self.root / ".claude/skills").is_symlink())
        self.assertEqual(list((self.root / ".agents").rglob("SKILL.md")), [])

    def test_toolchains_in_every_folder(self):
        for path in ("package.json", "services/api/go.mod", "tools/x/pyproject.toml", "app/App.csproj",
                     "node_modules/y/Cargo.toml"):
            self.put(path, "{}")
        self.assertIn("Toolchains found: go, node, python, dotnet.", self.init())
        self.assertEqual(sorted(json.loads(self.read(".frugly.json"))["presets"]),
                         ["dotnet", "go", "node", "python"])
        self.put(".frugly.json", '{"presets": ["node"]}')
        lines, status = install.doctor(self.root, strict=True)
        self.assertTrue(any(m.startswith("note") and "go, python, dotnet" in m for m in lines), lines)
        self.assertEqual(status, 0)

    def test_an_existing_configuration_stays_as_it_is(self):
        for text in ("{}", '{\n    "presets": ["go"]}'):
            self.put(".frugly.json", text)
            self.init()
            self.assertEqual(self.read(".frugly.json"), text)

    def test_hooks_that_would_run_twice(self):
        def says(text):
            return any(m.startswith("error") and text in m for m in install.doctor(self.root)[0])
        self.init()
        data = self.settings()
        data["hooks"]["PreCompact"] *= 2
        self.put(".claude/settings.json", json.dumps(data))
        self.assertTrue(says("more than once: gate"))
        self.init()
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)
        user = self.dir / "claude/settings.json"
        user.parent.mkdir()
        user.write_text('{"enabledPlugins": {"frugly@frugly": true}}')
        self.assertTrue(says("run twice for you"))
        self.assertTrue(any("run twice for you" in m for m in self.init()))
        self.assertIn("hooks", self.settings())  # the rest of the team needs them
        install.uninstall(self.root)
        self.assertTrue(any("were not added" in m for m in self.init()))
        self.assertNotIn("hooks", self.settings())
        self.assertEqual(install.doctor(self.root)[1], 0)

    def test_the_choice_without_hooks_is_remembered(self):
        self.init(hooks=False)
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)
        self.init(skills=["api-changes"])
        self.assertNotIn("hooks", self.settings())
        self.init(hooks=True)
        self.assertIn("hooks", self.settings())

    def test_a_setup_for_codex_only(self):
        out = self.cli("init", "--platform", "agents")
        self.assertIn("/hooks", out.stdout)
        self.assertEqual(self.cli("doctor", "--strict").returncode, 0, self.cli("doctor").stdout)
        hooks = json.loads(self.read(".codex/hooks.json"))["hooks"]
        self.assertEqual(sorted(hooks), ["PostToolUse", "SessionStart", "UserPromptSubmit"])  # never PreCompact
        for words in ("frugly graph NAME", "frugly graph --affected", "frugly note", ".frugly/findings.md"):
            self.assertIn(words, self.read("AGENTS.md"))
        self.assertNotIn("frugly hold", self.read("AGENTS.md"))
        self.assertIn("Read narrow", self.read("AGENTS.md"))
        self.put("AGENTS.md", self.read("AGENTS.md").replace("Read narrow", "Old rule"))
        self.assertEqual(self.cli("doctor", "--strict").returncode, 1)
        self.cli("init")  # as doctor says: it keeps to what is set up here
        self.assertEqual(self.cli("doctor", "--strict").returncode, 0)
        self.assertFalse((self.root / "CLAUDE.md").exists() or (self.root / ".claude").exists())
        self.cli("uninstall")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()
                                if p.name not in (".git", ".frugly.json")), [".frugly", "AGENTS.md.bak"])

    def test_doctor_names_the_hooks_that_codex_skips(self):
        self.cli("init", "--platform", "agents")
        settings = self.dir / "codex-home/config.toml"
        settings.parent.mkdir()
        settings.write_text('model = "x"\n')
        self.assertIn("did not trust them yet: idle, recap, search", self.cli("doctor").stdout)
        settings.write_text("".join(f'[hooks.state."{self.root.resolve()}/.codex/hooks.json:{event}:0:0"]\n'
                                    for event in ("user_prompt_submit", "session_start", "post_tool_use")))
        self.assertNotIn("did not trust", self.cli("doctor").stdout)

    def test_doctor_says_that_no_hook_runs_in_codex(self):
        self.put(".frugly.json", '{"hooks": false}')
        self.put(".codex/config.toml", "")
        self.assertNotIn("your Codex", self.cli("doctor").stdout)  # no Codex on this computer
        settings = self.dir / "codex-home/config.toml"
        settings.parent.mkdir()
        settings.write_text('model = "x"\n')
        self.assertIn("no hook of frugly runs in your Codex", self.cli("doctor").stdout)

    def test_a_codex_hook_runs_in_sh(self):
        for groups in install.hook_groups(install.SETTINGS_COMMAND, install.CODEX_HOOKS, codex=True).values():
            for group in groups:
                words = shlex.split(group["hooks"][0]["command"])
                self.assertEqual((words[:2], len(words)), (["sh", "-c"], 3))
                self.assertEqual(subprocess.run(["sh", "-n", "-c", words[2]], capture_output=True).returncode, 0)

    def test_codex_hooks_beside_others(self):
        self.put(".codex/hooks.json", json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [OTHER]}]}}))
        self.init("agents")
        self.assertEqual(self.init("agents"), ["nothing to change"])
        install.uninstall(self.root)
        self.assertEqual(json.loads(self.read(".codex/hooks.json")),
                         {"hooks": {"UserPromptSubmit": [{"hooks": [OTHER]}]}})

    def test_the_codex_plugin_supplies_the_hooks(self):
        home = self.dir / "codex"
        home.mkdir()
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(home)}):
            for text, on in (('[plugins."frugly@x"]\nenabled = true\n', True), ('model = "x"\n', False),
                             ('[plugins."frugly@x"]\nenabled = false\n[a]\n', False)):
                (home / "config.toml").write_text(text)
                self.assertIs(install.codex_plugin_enabled(), on)
                self.init("agents")
                self.assertIs((self.root / ".codex/hooks.json").exists(), not on)

    def test_a_plugin_that_moved_blocks_nothing(self):
        for template in (install.PLUGIN_COMMAND, install.CODEX_PLUGIN_COMMAND):
            env = {**os.environ, "CLAUDE_PLUGIN_ROOT": "/gone", "PLUGIN_ROOT": "/gone"}
            run = subprocess.run(["sh", "-c", template.format(name="idle", event="")], input="{}", text=True,
                                 capture_output=True, env=env, timeout=20)
            self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "", ""))
        for args in (("hook", "other"), ("hook",), ("hook", "trim", "--new")):
            self.assertEqual(self.cli(*args, stdin="{}").returncode, 1)

    def test_a_broken_configuration_gives_a_message(self):
        for text in ('{"nope": 1}', '{"presets": [["go"]]}', '{"checks": ["a{99999999999}"]}',
                     '{"generate": {"skill_line_caps": {"a": "50"}}}', "{broken"):
            self.put(".frugly.json", text)
            for command, status in (("suggest", 2), ("doctor", 1), ("init", 2)):
                with self.subTest(text=text, command=command):
                    out = self.cli(command)
                    self.assertNotIn("Traceback", out.stderr)
                    self.assertEqual(out.returncode, status, out.stdout + out.stderr)

    def test_the_plugin_and_settings_never_both_hold_the_hooks(self):
        self.init()
        data = dict(self.settings(), enabledPlugins={"frugly@frugly": True})
        self.put(".claude/settings.json", json.dumps(data))
        self.assertEqual(install.doctor(self.root)[1], 1)
        self.init()
        self.assertNotIn("hooks", self.settings())
        self.assertEqual(install.doctor(self.root)[1], 0)

    def test_starter_rules_generate(self):
        self.init(rules=True)
        out = self.cli("generate")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.cli("doctor").returncode, 0)

    def cli(self, *args, stdin="", **env):
        return subprocess.run([sys.executable, str(REPO / "bin/frugly"), *args], input=stdin,
                              cwd=self.root, capture_output=True, text=True, timeout=20,
                              encoding="utf-8", env={**os.environ, **env})

    def test_the_gate_hook_exit_status(self):
        t = Transcript(self.dir).bash("go test ./x", "Exit code 1", True)
        event = {"trigger": "auto", "session_id": "s", "transcript_path": t.write(), "cwd": str(self.root)}
        first = self.cli("hook", "gate", stdin=json.dumps(event))
        self.assertEqual(first.returncode, 2)
        self.assertIn("postponed", first.stderr)
        second = self.cli("hook", "gate", stdin=json.dumps(event))
        self.assertEqual(second.returncode, 0)
        self.assertIn("Keep:", second.stdout)

    def test_a_hook_never_blocks_on_bad_input(self):
        self.put(".frugly.json", "{broken")
        for name in ("output", "trim", "gate", "idle", "recap", "wait"):
            for stdin in ("", "[]", "{}", '{"tool_input": 5, "tool_name": "Bash"}'):
                with self.subTest(name=name, stdin=stdin):
                    self.assertNotEqual(self.cli("hook", name, stdin=stdin).returncode, 2)
        self.assertEqual(self.cli("doctor").returncode, 1)

    def test_the_hold_output_is_what_the_gate_reads(self):
        out = self.cli("hold", "last (final) step").stdout
        t = Transcript(self.dir).bash('frugly hold "last (final) step"', out)
        from frugly import gate
        state = gate.analyse(gate.transcript.read(t.write()), config.build(self.root, {}))
        self.assertEqual(state["hold"], "last [final] step")

    def test_a_copy_in_the_repository(self):
        rel = "tools/frugly/bin/frugly"
        for part in ("bin", "src"):
            shutil.copytree(REPO / part, self.root / "tools/frugly" / part,
                            ignore=shutil.ignore_patterns("__pycache__"))
        self.put(".frugly.json", json.dumps({"presets": ["go"], "launcher": rel, "limit": {"max_chars": 2000}}))
        self.init()
        self.assertEqual(install.doctor(self.root, strict=True), (install.doctor(self.root)[0], 0))
        self.assertIn(f"run `{rel} hold", self.read("CLAUDE.md"))
        command = self.settings()["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
        event = json.dumps({"tool_name": "Bash", "hook_event_name": "PostToolUse", "cwd": str(self.root),
                            "tool_input": {"command": "cat x"}, "tool_response": {"stdout": "a line\n" * 900}})

        def hook():
            return subprocess.run(["sh", "-c", command], input=event, text=True, capture_output=True,
                                  env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}, timeout=20)
        self.assertIn("[frugly limit:", hook().stdout)
        self.assertEqual(list((self.root / "tools").rglob("__pycache__")), [])
        shutil.rmtree(self.root / "tools")
        self.assertEqual((hook().returncode, hook().stdout), (0, ""))
        self.assertEqual(install.doctor(self.root)[1], 1)
        install.uninstall(self.root)
        self.assertNotIn("hooks", self.settings())

    def test_line_endings_and_a_byte_order_mark_stay(self):
        path = self.put("CLAUDE.md", "")
        for start in (b"# Mine\r\n\r\nText.\r\n", b"\xef\xbb\xbf# Mine\r\n"):
            path.write_bytes(start)
            self.init()
            self.assertEqual(path.read_bytes().count(b"\n"), path.read_bytes().count(b"\r\n"))
            self.assertEqual(self.init(), ["nothing to change"])
            self.assertEqual(install.doctor(self.root, strict=True)[1], 0)
            install.uninstall(self.root)
            self.assertEqual(path.read_bytes(), start)

    def test_settings_with_a_byte_order_mark(self):
        path = self.put(".claude/settings.json", "")
        path.write_bytes(b'\xef\xbb\xbf{"model": "opus"}')
        self.init()
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf{"))
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)

    def test_doctor_finds_an_outdated_or_changed_setup(self):
        def warns(text):
            return any(line.startswith("warning") and text in line for line in install.doctor(self.root)[0])
        self.init()
        self.put("CLAUDE.md", self.read("CLAUDE.md").replace("Read narrow", "Old rule"))
        self.assertTrue(warns("rules block in CLAUDE.md is changed"))
        self.put(".claude/settings.json",
                 self.read(".claude/settings.json").replace('"matcher": "Bash"', '"matcher": "Nope"'))
        self.assertTrue(warns("output"))
        self.init()
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)
        self.put(".claude/settings.local.json", '{"autoCompactWindow": 900000, "disableAllHooks": true}')
        self.assertTrue(warns("overrides autoCompactWindow"))
        self.assertTrue(warns("disableAllHooks"))

    def test_doctor_strict_fails_on_a_warning(self):
        self.init()
        self.put(".claude/settings.json", json.dumps(dict(self.settings(), autoCompactWindow=900_000)))
        self.assertEqual(install.doctor(self.root)[1], 0)
        self.assertEqual(install.doctor(self.root, strict=True)[1], 1)

    def test_plugin_files_match_the_package(self):
        run = subprocess.run([sys.executable, str(REPO / "scripts/sync_plugin.py"), "--check"],
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


class Config(TempCase):
    def test_errors(self):
        for user in ({"nope": 1}, {"compact": {"window": "300k"}}, {"idle": {"enabled": 1}},
                     {"presets": ["cobol"]}, {"launcher": "/abs/frugly"},
                     {"launcher": "../x/frugly"}, {"launcher": "a;b/frugly"}, {"checks": ["("]},
                     {"compact": 5}, [], {"limit": {"max_chars": 5}}, {"failures": ["("]},
                     {"presets": [["go"]]}, {"recap": {"plan_paths": [1]}}, {"idle": {"seconds": -1}},
                     {"compact": {"window": 0}}, {"checks": ["a{99999999999}"]}):
            with self.subTest(user=user), self.assertRaises(config.ConfigError):
                config.build(self.root, user)

    def test_a_hook_ignores_only_what_it_cannot_use(self):
        good = {"idle": {"enabled": False}, "checks": ["mycheck"], "presets": ["go"]}
        for bad in ({"later": {"x": 1}}, {"search": {"later": 1, "mode": "on"}}, {"compact": 5},
                    {"idle": {"enabled": False, "seconds": "9"}}, {"limit": {"max_chars": 5}},
                    {"launcher": "/abs/frugly"},
                    {"failures": ["("]}, {"checks": ["(", "mycheck"]}, {"presets": ["cobol", "go"]}):
            with self.subTest(bad=bad):
                self.put(".frugly.json", json.dumps({**good, **bad}))
                cfg = config.load_for_hook(self.root)
                self.assertFalse(cfg["idle"]["enabled"])
                self.assertTrue(cfg.is_check("mycheck"))
                self.assertTrue(cfg.is_check("go test ./..."))
                self.assertEqual(cfg["search"]["mode"], "auto")
                self.assertEqual(cfg["limit"]["max_chars"], 0)
                self.assertEqual(cfg.launcher, config.build(self.root, {}).launcher)
                with self.assertRaises(config.ConfigError):  # a command still stops at it
                    config.load(self.root)

    def test_doctor_names_each_mistake(self):
        self.put(".frugly.json", '{"later": 1, "compact": {"window": 0}, "presets": ["go"]}')
        lines, status = install.doctor(self.root)
        text = "\n".join(map(str, lines))
        self.assertEqual(status, 1)
        for part in ("unknown key 'later'", "'compact.window' must be more than 0", "ignore it"):
            self.assertIn(part, text)

    def test_the_settings_of_the_old_trim_are_no_mistake(self):
        self.put(".frugly.json", '{"presets": ["go"], "trim": {"enabled": true, "profiles": [{"name": "x"}]}}')
        self.assertNotIn("trim", config.load(self.root).data)
        lines, status = install.doctor(self.root)
        self.assertEqual((status, sum("trim in .frugly.json does nothing" in line for line in lines)), (0, 1))

    def test_defaults_do_not_change(self):
        config.build(self.root, {"compact": {"window": 1}})
        self.assertEqual(config.build(self.root, {})["compact"]["window"], 300_000)


class Block(unittest.TestCase):
    def test_replaces_an_older_block_in_place(self):
        text = f"a\n\n{rules.START}\nold\n{rules.END}\n\nb\n"
        new = rules.add_block(text, "new\n")
        self.assertNotIn("old\n", new)
        self.assertTrue(new.startswith("a\n") and new.endswith("\nb\n"))
        self.assertEqual(rules.add_block(new, "new\n"), new)

    def test_a_marker_without_its_partner_changes_nothing(self):
        for text in (f"# Mine\n\n{rules.START}\nold\n\n## Deploy\n\nNever on Friday.\n",
                     f"# Mine\n{rules.END}\nMy text.\n",
                     f"{rules.START}\nold\nMine\n{rules.START}\nnew\n{rules.END}\n"):
            for change in (lambda t: rules.add_block(t, "x\n", "CLAUDE.md"),
                           lambda t: rules.remove_block(t, "CLAUDE.md")):
                with self.subTest(text=text), self.assertRaisesRegex(FileError, "CLAUDE.md, line"):
                    change(text)

    def test_two_blocks_become_one(self):
        block = f"{rules.START}\nold\n{rules.END}\n"
        text = f"a\n\n{block}\nmine\n\n{block}\nb\n"
        new = rules.add_block(text, "new\n")
        self.assertEqual((new.count(rules.START), new.count("mine"), new.count("old")), (1, 1, 0))
        self.assertEqual(rules.remove_block(text), "a\n\nmine\n\nb\n")

    def test_a_marker_in_a_sentence_is_text(self):
        text = f"The block starts with `{rules.START}`.\n"
        self.assertIn(text, rules.add_block(text, "x\n"))
        self.assertEqual(rules.remove_block(rules.add_block(text, "x\n")), text)


class Measure(TempCase):
    def test_counts_each_call_once_and_splits(self):
        folder = self.dir / "projects"
        folder.mkdir()
        t = Transcript(folder).call(100_000, when=1000).call(300_000, when=5000)
        t.lines.append(t.lines[0])  # a repeated line of the same call
        t.write()
        records = list(measure.calls([folder]).values())
        result = measure.report(records, split=3000)
        self.assertEqual(result["before"]["calls"], 1)
        self.assertEqual(result["after"]["tokens_per_call"], 300_010)
        self.assertIn("300,010", measure.table(result))

    @unittest.skipUnless(hasattr(time, "tzset"), "needs a time zone that can be set")
    def test_a_day_is_a_day_here(self):
        with mock.patch.dict(os.environ, TZ="XXX-6"):  # six hours before UTC
            time.tzset()
            t = Transcript(self.dir)
            for hour in (2, 23):  # one day here, two in UTC
                t.call(1000, when=datetime(2026, 12, 23, hour).timestamp())
            records = list(measure.calls([Path(t.write()).parent]).values())
            self.assertEqual(measure.summarise(records)["days"], 1)
        time.tzset()

    def test_the_main_thread_and_the_subagents_are_apart(self):
        def record(size, side, written):
            return {"when": 1, "side": side, "session": "s", "input_tokens": 0, "output_tokens": 0,
                    "model": "claude-opus-5-6", "hour": 0, "uses": {"a", "b"},
                    "cache_read_input_tokens": size - written, "cache_creation_input_tokens": written}
        result = measure.summarise([record(200_000, False, 1000), record(100_000, True, 5000),
                                    record(60_000, True, 0)])
        self.assertEqual((result["main_calls"], result["subagent_calls"]), (1, 2))
        self.assertEqual((result["context_mean"], result["subagent_context_mean"]), (200_000, 80_000))
        self.assertEqual(result["writes_per_call"], 2000)
        # 4 dollars for a million, a read costs 5% and a write 125%
        self.assertEqual((result["main_cost"], result["subagent_cost"], result["cost"]), (0.04, 0.06, 0.1))
        self.assertEqual((result["cost_per_call"], result["cost_per_tool_use"]), (0.0336, 0.0168))
        self.assertEqual(measure.summarise([])["subagent_context_mean"], 0)
        self.assertIn("80,000", measure.table({"all": result}))

    def calls(self, model, count, side=False, uses=1):
        return [{"when": 1, "side": side, "session": "s", "input_tokens": 0, "output_tokens": 0, "model": model,
                 "hour": 0, "uses": set(range(uses)), "cache_read_input_tokens": 0,
                 "cache_creation_input_tokens": 100_000} for _ in range(count)]

    def compare(self, before, after):
        return {"before": measure.summarise(before), "after": measure.summarise(after)}

    def test_it_says_that_the_models_changed(self):
        old, new = self.calls("claude-opus-5-5", 4), self.calls("claude-opus-5-6", 4, uses=2)
        text = measure.moved(self.compare(old, new))
        self.assertIn("100% of the cost moved to other models. Before: opus-5-5 100%. After: opus-5-6 100%.", text)
        self.assertEqual(measure.moved(self.compare(old, old)), "")
        self.assertEqual(measure.moved(self.compare(old * 9, old * 9 + new)), "")  # one tenth is no change
        self.assertIn("75% of", measure.moved(self.compare(old + new * 0, old + new * 3)))
        self.assertEqual(measure.moved(self.compare([], new)), "")
        self.assertEqual(measure.moved({"all": measure.summarise(new)}), "")

    def test_a_model_is_compared_with_itself(self):
        old, new = "claude-sonnet-5-5", "claude-sonnet-5-6"
        result = self.compare(self.calls(old, 2) + self.calls(old, 2, side=True), self.calls(old, 1, side=True, uses=2)
                              + self.calls(new, 3, uses=0))
        rows = {" ".join(line.split()[:2]): line.split()[2:] for line in measure.models_table(result).splitlines()}
        self.assertEqual(rows["sonnet-5-5, subagents"], ["2", "1", "0.2500", "0.2500", "0.2500", "0.1250"])
        self.assertEqual(rows["sonnet-5-5, main"], ["2", "-", "0.2500", "-", "0.2500", "-"])
        self.assertEqual(rows["sonnet-5-6, main"], ["-", "3", "-", "0.2500", "-", "-"])  # it used no tool
        self.assertIn("sonnet-5-5, main", measure.models_table({"all": result["before"]}))
        json.dumps(result)

    def test_a_tool_use_counts_once(self):
        t = Transcript(self.dir).bash("ls", "a").bash("ls", "b")
        for line in t.lines:
            line["timestamp"] = "2026-12-23T10:00:00Z"
        t.lines += t.lines  # a resumed session copies the lines
        records = list(measure.calls([Path(t.write()).parent]).values())
        self.assertEqual(measure.summarise(records)["tool_uses"], 2)


if __name__ == "__main__":
    unittest.main()
