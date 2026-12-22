from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from helpers import TempCase

from frugly import config, install
from frugly.generate import (
    MARKER,
    SourceError,
    generate,
    is_generated,
    quote,
    split_frontmatter,
)

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None
try:
    import yaml  # a second opinion when it is installed; CI installs it
except ImportError:
    yaml = None

HARD = 'Use for ANY change: a "quoted" word, a \\ backslash, # hash and ünï.'


class Generate(TempCase):
    def setUp(self):
        super().setUp()
        self.put("agent-system/rules/00-a.md", "## Rule A\n\nDo a.\n")
        self.put("agent-system/skills/crud.md",
                 f"---\nname: crud\ndescription: {quote(HARD)}\n---\n# Crud\n\nSteps.\n")
        self.put("agent-system/skills/crud/01-schema.md", "# Schema\n\nText.\n")
        self.put("agent-system/agents/dev.md",
                 f"---\nname: dev\ndescription: {quote(HARD)}\nskills: [crud]\nmodel: sonnet\n"
                 'codex_model: gpt-x\n---\n# Dev\n\nA \\d regex and """quotes""".\n')

    def run_generate(self, options=None, **kwargs):
        return generate(config.build(self.root, {"generate": options or {}}), **kwargs)

    def test_writes_both_layouts_and_then_reports_no_drift(self):
        messages, status = self.run_generate()
        self.assertEqual(status, 0, messages)
        self.assertEqual(self.read(".claude/skills/crud/SKILL.md"), self.read(".agents/skills/crud/SKILL.md"))
        self.assertIn("Text.", self.read(".claude/skills/crud/01-schema.md"))
        for doc in ("CLAUDE.md", "AGENTS.md"):
            self.assertIn("Do a.", self.read(doc))
            self.assertIn("## Token budget", self.read(doc))
        self.assertEqual(self.run_generate(check=True)[1], 0)

    def test_a_description_with_a_colon_is_valid_yaml_and_toml(self):
        self.run_generate()
        line = self.read(".claude/skills/crud/SKILL.md").splitlines()[2]
        self.assertEqual(line, f"description: {quote(HARD)}")
        self.assertIn(f"\ndescription: {quote(HARD)}\n", self.read(".claude/agents/dev.md"))
        if yaml:
            for rel in (".claude/skills/crud/SKILL.md", ".claude/agents/dev.md"):
                head = self.read(rel).split("\n---\n")[0].removeprefix("---\n")
                self.assertEqual(yaml.safe_load(head)["description"], HARD)
        if tomllib:
            agent = tomllib.loads(self.read(".codex/agents/dev.toml"))
            self.assertEqual(agent["description"], HARD)
            self.assertEqual(agent["model"], "gpt-x")
            self.assertIn('A \\d regex and """quotes""".', agent["developer_instructions"])

    def test_an_unquoted_source_description_is_quoted_in_the_output(self):
        self.put("agent-system/skills/crud.md", "---\nname: crud\ndescription: Use here: a, b\n---\n# C\n")
        self.run_generate()
        self.assertIn('description: "Use here: a, b"', self.read(".claude/skills/crud/SKILL.md"))

    def test_check_reports_drift_and_writes_nothing(self):
        self.run_generate()
        path = self.put("CLAUDE.md", self.read("CLAUDE.md") + "hand edit\n")
        messages, status = self.run_generate(check=True)
        self.assertEqual((messages, status), (["drift: CLAUDE.md"], 1))
        self.assertIn("hand edit", path.read_text())

    def test_a_hand_written_file_is_not_replaced_without_force(self):
        self.put("CLAUDE.md", "# Mine\n")
        self.assertEqual(self.run_generate()[1], 1)
        self.assertEqual(self.read("CLAUDE.md"), "# Mine\n")
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(self.run_generate(force=True)[1], 0)
        self.assertIn(MARKER, self.read("CLAUDE.md"))

    def test_force_keeps_a_backup(self):
        self.put("CLAUDE.md", "# my text\n")
        messages, _ = self.run_generate(force=True)
        self.assertIn("wrote: CLAUDE.md (previous version: CLAUDE.md.bak)", messages)
        self.assertEqual(self.read("CLAUDE.md.bak"), "# my text\n")
        self.assertEqual(len(list(self.root.rglob("*.bak"))), 1)

    def test_a_file_that_only_mentions_the_marker_is_the_users(self):
        skill = f'---\nname: regen\n---\nFiles that say "{MARKER}" are output.\n'
        self.put(".claude/skills/regen/SKILL.md", skill)
        self.put("CLAUDE.md", f"Never touch a file with {MARKER} in it.\nMy text\n")
        self.assertEqual(self.run_generate()[1], 1)
        self.assertIn("My text", self.read("CLAUDE.md"))
        (self.root / "CLAUDE.md").unlink()
        self.assertEqual(self.run_generate()[1], 0)
        self.assertEqual(self.read(".claude/skills/regen/SKILL.md"), skill)

    def test_every_output_is_known_as_generated(self):
        self.run_generate({"gemini": True})
        files = [p for p in self.root.rglob("*") if p.is_file() and "agent-system" not in p.parts]
        self.assertGreater(len(files), 8)
        for path in files:
            self.assertTrue(is_generated(path), path)
        self.run_generate()
        self.assertFalse((self.root / "GEMINI.md").exists())

    def test_what_is_not_understood_is_an_error(self):
        for line in ("description: >\n  Use when: x", "description: Use when\n  asks", "description: |",
                     "description: x\nallowed-tools: [Read", "description: a # b",
                     "description: x\ndescription: y", "description: x\nembeds:\n- crud",
                     'description: "a" b'):
            with self.subTest(line=line), self.assertRaises(SourceError):
                split_frontmatter(f"---\nname: s\n{line}\n---\nx", Path("s.md"))

    def test_limits_reach_claude_and_the_user_hears_about_codex(self):
        self.put("agent-system/skills/deploy.md", "---\nname: deploy\ndescription: d\n"
                 "disable-model-invocation: true\ntier: 2\nallowed-tools: Read, Bash(git log:*)\n---\n# D\n")
        self.put("agent-system/agents/rev.md", "---\nname: rev\ndescription: r\ntools: Read, Grep\n"
                 'disallowedTools: ["Bash(a, b)", Write]\npermissionMode: plan\n---\nReview.\n')
        messages, status = self.run_generate()
        self.assertEqual(status, 0)
        skill, agent = self.read(".claude/skills/deploy/SKILL.md"), self.read(".claude/agents/rev.md")
        self.assertIn("\ndisable-model-invocation: true\n"
                      "allowed-tools: \"Read, Bash(git log:*)\"\n---\n", skill)
        self.assertIn("\ntools: Read, Grep\ndisallowedTools: Bash(a, b), Write\n"
                      "permissionMode: plan\n", agent)
        self.assertNotIn("disable-model", self.read(".agents/skills/deploy/SKILL.md"))
        self.assertIn("note: nothing uses tier of skills/deploy.md", messages)
        self.assertTrue(any("only Claude Code gets disable-model-invocation" in m for m in messages))
        self.assertEqual(self.run_generate(check=True)[1], 0)

    def test_folders_and_files_that_are_links(self):
        (self.root / ".agents/skills").mkdir(parents=True)
        (self.root / ".claude").mkdir()
        (self.root / ".claude/skills").symlink_to("../.agents/skills")
        self.put("AGENTS.md", "")
        (self.root / "CLAUDE.md").symlink_to("AGENTS.md")
        self.put("agent-system/skills/b.md", "---\nname: b\ndescription: d\nuser-invocable: false\n---\nx\n")
        self.assertEqual(self.run_generate()[1], 0)
        self.assertEqual(self.run_generate(check=True), (["generated files are up to date"], 0))
        self.assertIn("frugly hold", self.read("AGENTS.md"))
        (self.root / "agent-system/skills/b.md").unlink()
        self.assertEqual(self.run_generate()[1], 0)
        self.assertFalse((self.root / ".agents/skills/b").exists())
        self.assertTrue((self.root / ".claude/skills").is_symlink())

    def test_a_hidden_file_in_a_topic_folder_is_ignored(self):
        self.put("agent-system/skills/crud/.DS_Store", "x")
        self.assertEqual(self.run_generate()[1], 0)

    def test_from_init_to_the_generator(self):
        for name in ("agents", "rules", "skills"):
            shutil.rmtree(self.root / "agent-system" / name)
        (self.root / "agent-system").rmdir()
        platforms = list(install.PLATFORMS)
        install.init(self.root, platforms, skills=["change-workflow"])
        install.init(self.root, platforms, rules=True)
        cfg = config.load(self.root)
        self.assertEqual(generate(cfg)[1], 0)  # the files held only the rules block of init
        for doc in ("CLAUDE.md", "AGENTS.md"):
            self.assertIn("load the `change-workflow` skill", self.read(doc))
        self.assertIn(MARKER, self.read("GEMINI.md"))
        self.assertNotIn("change-workflow", self.read("GEMINI.md"))
        self.assertNotIn("frugly hold", self.read("AGENTS.md"))
        self.assertEqual(install.doctor(self.root)[1], 0, install.doctor(self.root)[0])

    def test_removes_stale_generated_files_only(self):
        self.run_generate()
        self.put(".claude/skills/crud/notes.md", "mine\n")
        self.put(".claude/skills/other/SKILL.md", "installed from elsewhere\n")
        (self.root / "agent-system/skills/crud/01-schema.md").unlink()
        self.assertEqual(self.run_generate(check=True)[1], 1)
        self.run_generate()
        self.assertFalse((self.root / ".claude/skills/crud/01-schema.md").exists())
        self.assertEqual(self.read(".claude/skills/crud/notes.md"), "mine\n")
        self.assertTrue((self.root / ".claude/skills/other/SKILL.md").exists())

    def test_the_token_rules_can_be_left_out(self):
        self.run_generate({"token_rules": False})
        self.assertNotIn("## Token budget", self.read("CLAUDE.md"))
        self.assertIn("Do a.", self.read("CLAUDE.md"))

    def test_embeds(self):
        self.put("agent-system/skills/host.md",
                 "---\nname: host\ndescription: h\nembeds: [crud]\n---\n# Host\n\nBody.\n")
        self.run_generate()
        text = self.read(".claude/skills/host/SKILL.md")
        self.assertIn("# Host\n\n> **This skill includes `crud`.**", text)
        self.assertIn("## Embedded: Crud", text)
        self.assertIn("Steps.", text)

    def test_errors_write_nothing(self):
        cases = {
            "line cap": ({"root_line_cap": 5}, None),
            "description cap": ({"description_char_cap": 10}, None),
            "unknown cap": ({"skill_line_caps": {"nope": 5}}, None),
            "skill cap": ({"skill_line_caps": {"crud": 3}}, None),
            "unknown skill": ({}, (
                "agents/bad.md", "---\nname: bad\ndescription: d\nskills: [nope]\n---\nx")),
            "name": ({}, ("skills/two.md", "---\nname: one\ndescription: d\n---\nx")),
            "topic": ({}, ("skills/lost/a.md", "x")),
            "frontmatter": ({}, ("skills/two.md", "no frontmatter")),
        }
        for name, (options, extra) in cases.items():
            with self.subTest(name):
                path = self.put(f"agent-system/{extra[0]}", extra[1]) if extra else None
                with self.assertRaises(SourceError):
                    self.run_generate(options)
                self.assertFalse((self.root / "CLAUDE.md").exists())
                if path:
                    path.unlink()
                    if path.parent.name == "lost":
                        path.parent.rmdir()


if __name__ == "__main__":
    unittest.main()
