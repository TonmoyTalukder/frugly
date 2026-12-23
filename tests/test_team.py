"""The team: subagents for the roles of a software company."""
from __future__ import annotations

import re
import unittest

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

from helpers import TempCase

from frugly import agents, config, install, rules, skills, team
from frugly.generate import generate, split_frontmatter

ROLES = list(team.ROLES)
READERS = {"product-analyst", "software-architect", "pr-reviewer", "security-reviewer"}
STACK = re.compile(r"\b(golang|go test|npm|next\.?js|react|laravel|artisan|php|python|pytest|django|java|maven|"
                   r"gradle|cargo|docker|kubernetes|postgres\w*|\w*sql\w*|css|swift\w*|kotlin|flutter|supabase|"
                   r"openai|claude code|codex)\b", re.I)


class Templates(unittest.TestCase):
    def test_each_role_has_a_file_and_each_file_a_role(self):
        self.assertEqual(sorted(p.stem for p in team.TEMPLATES.glob("*.md")), sorted(ROLES))
        self.assertLessEqual(set(team.USUAL), set(ROLES))

    def test_they_are_short_and_name_no_stack(self):
        for name in ROLES:
            with self.subTest(name=name):
                text = team.template(name)
                meta, body = split_frontmatter(text, team.TEMPLATES / name)
                self.assertEqual(meta["name"], name)
                self.assertRegex(meta["description"], r"^Use ")
                self.assertLessEqual(len(meta["description"]), 180)  # every session sends it
                self.assertLessEqual(len(text), 2300)
                self.assertIsNone(STACK.search(text))
                for part in ("## Start", "## How you work", "## Limits", "## What you return", "read that range"):
                    self.assertIn(part, body)

    def test_the_tools_are_few_and_readers_cannot_edit(self):
        for name in ROLES:
            with self.subTest(name=name):
                meta, body = split_frontmatter(team.template(name), team.TEMPLATES / name)
                tools = set(meta["tools"].split(", "))
                self.assertEqual(tools, set(agents.BASE) | (set() if name in READERS else agents.EDITS))
                self.assertEqual(meta.get("codex_sandbox_mode"), "read-only" if name in READERS else None)
                self.assertIn(meta["model"], ("sonnet", "inherit"))
                self.assertIs(name in READERS, "Change nothing." in body)

    def test_a_skill_or_a_role_that_a_file_names_exists(self):
        for name in ROLES:
            text = team.template(name)
            for skill in re.findall(r"\.claude/skills/([\w-]+)/SKILL\.md", text):
                self.assertIn(skill, (*skills.STARTERS, *skills.OPTIONAL), name)
            for role in re.findall(r"use ([a-z]+(?:-[a-z]+)*-engineer)", text):
                self.assertIn(role, ROLES, name)


class Install(TempCase):
    def init(self, *platforms, names=team.USUAL, **kwargs):
        return install.init(self.root, list(platforms or ("claude",)), agents=list(names), **kwargs)

    def test_init_twice_and_uninstall(self):
        self.init("claude", "agents", names=ROLES)
        self.assertEqual(len(list((self.root / ".claude/agents").glob("*.md"))), len(ROLES))
        self.assertNotIn("codex_", self.read(".claude/agents/pr-reviewer.md"))
        self.assertEqual(agents.without_tools(self.root), [])
        for doc in ("CLAUDE.md", "AGENTS.md"):
            self.assertIn("**The right engineer.**", self.read(doc))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.init("claude", "agents", names=ROLES)
        install.init(self.root, ["claude", "agents"])  # a later init without --agents keeps the rule
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertEqual(install.doctor(self.root)[1], 0)
        self.assertFalse(any("rules block" in line and "warning" in line for line in install.doctor(self.root)[0]))
        install.uninstall(self.root)
        self.assertFalse((self.root / ".claude/agents").exists())
        self.assertFalse((self.root / ".codex/agents").exists())

    @unittest.skipUnless(tomllib, "needs Python 3.11")
    def test_codex_can_read_its_files(self):
        self.init("agents", names=ROLES)
        self.assertFalse((self.root / ".claude/agents").exists())
        for name in ROLES:
            with self.subTest(name=name):
                data = tomllib.loads(self.read(f".codex/agents/{name}.toml"))
                self.assertEqual(data["name"], name)
                self.assertEqual(data.get("sandbox_mode"), "read-only" if name in READERS else None)
                self.assertIn(".agents/skills/change-workflow/SKILL.md", data["developer_instructions"])
                self.assertNotIn(".claude/", data["developer_instructions"])

    def test_the_users_own_stays(self):
        mine = self.put(".claude/agents/debugger.md", "---\nname: debugger\ndescription: mine\n---\nMine.\n")
        self.assertIn("Kept your .claude/agents/debugger.md", self.init())
        changed = self.root / ".claude/agents/pr-reviewer.md"
        changed.write_text(changed.read_text(encoding="utf-8") + "- One more thing.\n", encoding="utf-8")
        messages = install.uninstall(self.root)
        self.assertIn("Mine.", mine.read_text(encoding="utf-8"))
        self.assertTrue(changed.exists())
        self.assertFalse((self.root / ".claude/agents/test-engineer.md").exists())
        for name in ("debugger", "pr-reviewer"):
            self.assertIn(f".claude/agents/{name}.md", messages[-1])

    def test_nothing_without_a_word(self):
        install.init(self.root, ["claude"], skills=list(skills.STARTERS))
        self.assertFalse((self.root / ".claude/agents").exists())
        self.assertNotIn("right engineer", self.read("CLAUDE.md"))
        self.assertTrue(any("No subagents written" in m for m in self.init("gemini")))

    def test_with_the_generator_the_source_holds_them_once(self):
        self.init(rules=True)
        self.assertFalse((self.root / ".claude/agents").exists())
        cfg = config.load(self.root)
        self.assertEqual(generate(cfg)[1], 0)
        self.assertEqual(generate(cfg, check=True)[1], 0)
        self.assertIn("**The right engineer.**", self.read("CLAUDE.md"))
        self.assertIn("tools: Bash, Glob, Grep, Read", self.read(".claude/agents/pr-reviewer.md"))
        self.assertIn('sandbox_mode = "read-only"', self.read(".codex/agents/pr-reviewer.toml"))

    def test_the_names(self):
        self.assertEqual(team.choose(""), list(team.USUAL))
        self.assertEqual(team.choose("all"), ROLES)
        self.assertEqual(team.choose("debugger, ai-engineer"), ["debugger", "ai-engineer"])
        with self.assertRaises(ValueError):
            team.choose("debugger,wizard")

    def test_suggest_lists_them(self):
        self.init(names=["debugger"])
        text = "\n".join(skills.listing(config.load(self.root)))
        self.assertIn("debugger (here): always", text)
        self.assertIn("ai-engineer: ", text)

    def test_the_rule_is_there_only_with_them(self):
        self.assertNotIn(rules.TEAM_RULE, rules.budget_rules())
        self.assertIn(rules.TEAM_RULE, rules.budget_rules(team=True))
        self.assertLessEqual(len(rules.TEAM_RULE), 1100)


if __name__ == "__main__":
    unittest.main()
