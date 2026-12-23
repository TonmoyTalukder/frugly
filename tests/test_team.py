"""The team: subagents for the roles of a software company."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

from helpers import TempCase

from frugly import __version__, agents, config, install, rules, settings, skills, team, updates
from frugly.files import FileError
from frugly.generate import generate, split_frontmatter

ROLES = list(team.ROLES)
READERS = {"product-analyst", "software-architect", "pr-reviewer", "security-reviewer"}
STACK = re.compile(r"\b(golang|go test|npm|next\.?js|react|laravel|artisan|php|python|pytest|django|java|maven|"
                   r"gradle|cargo|docker|kubernetes|postgres\w*|\w*sql\w*|css|swift\w*|kotlin|flutter|supabase|"
                   r"openai|claude code|codex)\b", re.I)


class Templates(unittest.TestCase):
    def test_each_role_has_a_file_and_each_file_a_role(self):
        self.assertEqual(sorted(p.stem for p in team.TEMPLATES.glob("*.md")), sorted(ROLES))

    def test_they_are_short_and_name_no_stack(self):
        for name in ROLES:
            with self.subTest(name=name):
                text = team.template(name)
                meta, body = split_frontmatter(text, team.TEMPLATES / name)
                self.assertEqual(meta["name"], name)
                self.assertRegex(meta["description"], r"^Use ")
                self.assertLessEqual(len(meta["description"]), 180)  # every session sends it
                self.assertLessEqual(len(text), 2400)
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
            for skill in re.findall(r"\.claude/skills/([\w-]+)/", text):
                self.assertIn(skill, skills.STARTERS, name)
            for skill in re.findall(r"frugly skill ([\w-]+)", text):
                self.assertTrue(skills.show(skill, config.build(Path("/nowhere"), {})), name)
            for role in re.findall(r"use ([a-z]+(?:-[a-z]+)*-engineer)", text):
                self.assertIn(role, ROLES, name)


class Install(TempCase):
    def setUp(self):
        super().setUp()
        self.put("pages/package.json", '{"dependencies": {"react-dom": "19"}}')  # so that some engineers fit

    def init(self, *platforms, names="all", **kwargs):
        return install.init(self.root, list(platforms or ("claude",)), engineers=names, **kwargs)

    def here(self, folder=".claude/agents"):
        return sorted(p.stem for p in (self.root / folder).glob("*"))

    def test_init_twice_and_uninstall(self):
        self.init("claude", "agents")
        self.assertEqual(self.here(), sorted(ROLES))
        self.assertNotIn("codex_", self.read(".claude/agents/pr-reviewer.md"))
        self.assertEqual(agents.without_tools(self.root), [])
        for doc in ("CLAUDE.md", "AGENTS.md"):
            self.assertIn("**The right engineer.**", self.read(doc))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        install.init(self.root, ["claude", "agents"])  # the choice is remembered
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertEqual(install.doctor(self.root)[1], 0)
        self.assertFalse(any("rules block" in line and "warning" in line for line in install.doctor(self.root)[0]))
        install.uninstall(self.root)
        self.assertFalse((self.root / ".claude/agents").exists())
        self.assertFalse((self.root / ".codex/agents").exists())

    @unittest.skipUnless(tomllib, "needs Python 3.11")
    def test_codex_can_read_its_files(self):
        self.init("agents")
        self.assertFalse((self.root / ".claude/agents").exists())
        for name in ROLES:
            with self.subTest(name=name):
                data = tomllib.loads(self.read(f".codex/agents/{name}.toml"))
                self.assertEqual(data["name"], name)
                self.assertEqual(data.get("sandbox_mode"), "read-only" if name in READERS else None)
                self.assertIn(".agents/skills/change-workflow/SKILL.md", data["developer_instructions"])
                self.assertNotIn(".claude/", data["developer_instructions"])

    def test_what_somebody_changed_stays(self):
        mine = self.put(".claude/agents/debugger.md", "---\nname: debugger\ndescription: mine\n---\nMine.\n")
        self.assertIn("Kept as you changed them: .claude/agents/debugger.md.", self.init())
        changed = self.root / ".claude/agents/pr-reviewer.md"
        changed.write_text(changed.read_text(encoding="utf-8") + "- One more thing.\n", encoding="utf-8")
        self.init(names="off")
        self.assertEqual(self.here(), ["debugger", "pr-reviewer"])
        messages = install.uninstall(self.root)
        self.assertIn("Mine.", mine.read_text(encoding="utf-8"))
        for name in ("debugger", "pr-reviewer"):
            self.assertIn(f".claude/agents/{name}.md", messages[-1])

    def test_init_adds_what_fits_and_the_setting_changes_it(self):
        install.init(self.root, ["claude"])
        self.assertIn("frontend-engineer", self.here())
        self.assertNotIn("backend-engineer", self.here())
        self.assertNotIn("engineers", self.read(".frugly.json"))
        settings.change(self.root, "engineers", ["auto,-frontend-engineer,", "ai-engineer"])
        self.assertIn("ai-engineer", self.here())
        self.assertNotIn("frontend-engineer", self.here())
        settings.change(self.root, "engineers", ["debugger"])
        self.assertEqual(self.here(), ["debugger"])
        settings.change(self.root, "engineers", ["off"])
        self.assertFalse((self.root / ".claude/agents").exists())
        self.assertNotIn("right engineer", self.read("CLAUDE.md"))
        before = self.read(".frugly.json")
        for wrong in ("wizard", "off,debugger", "auto,-wizard"):
            with self.assertRaises(FileError):
                settings.change(self.root, "engineers", [wrong])
        self.assertEqual(before, self.read(".frugly.json"))

    def test_an_engineer_of_the_project_wins(self):
        for name in ("react-frontend-engineer", "backend-debugger", "auth-security-reviewer", "ui-reviewer"):
            self.put(f".claude/agents/{name}.md", f"---\nname: {name}\ndescription: x\n---\nx\n")
        notes = install.init(self.root, ["claude"])
        for name in ("frontend-engineer", "debugger", "security-reviewer"):
            self.assertNotIn(name, self.here())
        self.assertIn("ui-ux-engineer", self.here())  # one that reviews does not build
        self.assertIn("No frontend-engineer, because you have react-frontend-engineer.", notes)
        install.init(self.root, ["claude"])
        self.assertIn("ui-ux-engineer", self.here())

    def test_a_newer_frugly_brings_newer_text(self):
        self.init(names="debugger")
        path = self.root / ".claude/agents/debugger.md"
        text = path.read_text(encoding="utf-8")
        old = team.MARK.sub("", text) + "\nAn old line.\n"
        path.write_text(team._signed(old).replace(__version__, "0.1.0-beta.1"), encoding="utf-8")
        install.init(self.root, ["claude"])
        self.assertEqual(path.read_text(encoding="utf-8"), text)
        path.write_text(text.replace(__version__, "0.1.0-beta.1"), encoding="utf-8")  # only the version differs
        self.assertEqual(install.init(self.root, ["claude"])[0], "nothing to change")

    def test_an_older_frugly_does_not_undo_it(self):
        self.init(names="debugger")
        path = self.root / ".claude/agents/debugger.md"
        text = team._signed(team.MARK.sub("", path.read_text(encoding="utf-8")) + "\nNew.\n")
        text = text.replace(__version__, "9.0.0")
        path.write_text(text, encoding="utf-8")
        self.assertTrue(any("9.0.0" in line for line in self.init(names="all")))
        self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertEqual(self.here(), ["debugger"])
        self.assertLess(team._order("0.1.0-beta.6"), team._order("0.1.0-beta.10"))
        self.assertLess(team._order("0.1.0-beta.10"), team._order("0.1.0"))

    def test_with_the_generator_the_source_holds_them_once(self):
        for _ in range(2):
            install.init(self.root, ["claude", "agents"], rules=True)
            self.assertIn("frontend-engineer", self.here("agent-system/agents"))
            cfg = config.load(self.root)
            self.assertEqual(generate(cfg)[1], 0)
            self.assertEqual(generate(cfg, check=True)[1], 0)
        self.assertIn("**The right engineer.**", self.read("CLAUDE.md"))
        self.assertIn("tools: Bash, Glob, Grep, Read", self.read(".claude/agents/pr-reviewer.md"))
        self.assertIn('sandbox_mode = "read-only"', self.read(".codex/agents/pr-reviewer.toml"))

    def test_gemini_has_no_subagents_here(self):
        self.assertFalse(any("ngineer" in line for line in install.init(self.root, ["gemini"])))

    def test_suggest_lists_them(self):
        self.init(names="debugger")
        text = "\n".join(skills.listing(config.load(self.root)))
        self.assertIn("* debugger (here): always", text)
        self.assertIn("  ai-engineer: ", text)

    def test_the_rule_is_there_only_with_them(self):
        self.assertNotIn(rules.TEAM_RULE, rules.budget_rules())
        self.assertIn(rules.TEAM_RULE, rules.budget_rules(team=True))
        self.assertLessEqual(len(rules.TEAM_RULE), 1100)


class Fits(TempCase):
    """Which engineers a project gets. Each case is a project of one kind, in another language."""

    def crew(self, files, git=True):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            if git:
                (root / ".git").mkdir()
            return set(team.choose("auto", root)[0]) - set(team.ALWAYS)

    def test_kinds(self):
        server = {"backend-engineer", "security-reviewer", "performance-engineer", "reliability-engineer"}
        screens = {"frontend-engineer", "ui-ux-engineer", "product-analyst", "security-reviewer"}
        go = {"go.mod": "module x\nrequire github.com/gin-gonic/gin v1\n", "main.go": "package main"}
        react = {"package.json": '{"dependencies": {"react": "19", "react-dom": "19"}}', "src/api/client.ts": "x"}
        nextjs = {"package.json": '{"dependencies": {"next": "16"}}', "app/api/me/route.ts": "x", "app/page.tsx": "x"}
        cases = {
            "server": (go, server),
            "server without a framework": ({"go.mod": "module x", "internal/handler/user.go": "x"}, server),
            "server with one file of routes": ({"shop/routes.py": "x", "shop/orders.py": "x"}, server),
            "server with data": ({**go, "db/migrations/1.sql": "x"}, server | {"database-engineer"}),
            "screens": (react, screens),
            "screens with routes that pass on": (nextjs, screens),
            "web framework with its own data": ({**nextjs, "prisma/schema.prisma": "x"},
                                                screens | server | {"database-engineer"}),
            "server and screens": ({f"api/{k}": v for k, v in go.items()} | {f"web/{k}": v for k, v in react.items()},
                                   server | screens),
            "Laravel": ({"composer.json": '{"require": {"laravel/framework": "^12"}}',
                         "resources/views/a.blade.php": "x", "database/migrations/1.php": "x"},
                        server | screens | {"database-engineer"}),
            "Django": ({"requirements.txt": "Django==6.0\n", "shop/templates/a.html": "x", "shop/migrations/1.py": "x"},
                       server | screens | {"database-engineer"}),
            "Spring": ({"pom.xml": "<artifactId>spring-boot-starter-web</artifactId>"}, server),
            "app": ({"pubspec.yaml": "dependencies:\n  flutter:\n    sdk: flutter\n", "lib/main.dart": "x"},
                    {"mobile-engineer", "ui-ux-engineer", "product-analyst", "security-reviewer"}),
            "tool": ({"Cargo.toml": '[package]\nname = "x"\n', "src/main.rs": "x"}, {"systems-engineer"}),
            "library": ({"pyproject.toml": '[project]\nname = "x"\n', "x/a.py": "x", "tests/index.html": "x"},
                        {"systems-engineer"}),
            "models and notebooks": ({"requirements.txt": "torch\npandas\n", "a.ipynb": "{}"},
                                     {"ai-engineer", "data-engineer", "performance-engineer"}),
            "infrastructure": ({"main.tf": "x", "CHANGELOG.md": "x"}, {"devops-engineer", "release-engineer"}),
            "documents": ({"docs/a.md": "x", "docs/b.md": "x", "docs/c.md": "x"}, {"technical-writer"}),
        }
        for name, (files, want) in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.crew(files), want | {"pr-reviewer"})

    def test_without_git_there_is_no_pr_reviewer(self):
        self.assertNotIn("pr-reviewer", self.crew({"a.py": "x"}, git=False))

    def test_every_engineer_and_kind_has_a_place(self):
        self.assertEqual(set(team.ALWAYS) | set(team.NEEDS), set(ROLES))
        self.assertEqual(set(team.SAME), set(ROLES))
        self.assertLessEqual({kind for needs in team.NEEDS.values() for kind in needs}, set(team.KINDS))


class Skill(TempCase):
    def test_a_skill_that_nobody_added(self):
        cfg = config.load(self.root)
        self.assertEqual(skills.show("api-changes", cfg), skills.template("api-changes"))
        self.put(".claude/skills/api-changes/SKILL.md", "Our own.\n")
        self.assertEqual(skills.show("api-changes", cfg), "Our own.\n")
        for name in ("wizard", "change-workflow"):
            with self.assertRaises(ValueError):
                skills.show(name, cfg)

    def test_the_command_starts_as_in_this_repository(self):
        self.assertIn("`tools/frugly skill database-changes`", team.for_claude("database-engineer", "tools/frugly"))


class Notice(TempCase):
    def ask(self, **kwargs):
        return updates.notice(config.load(self.root, **kwargs))

    def test_once_after_an_update(self):
        self.put("a.py", "x")
        self.assertEqual(self.ask(), "")  # frugly is not set up here
        install.init(self.root, ["claude"], engineers="off")
        self.assertEqual(self.ask(), "")  # nothing is new
        (config.cache_dir("projects") / next(config.cache_dir("projects").iterdir()).name).write_text("0.1.0-beta.1")
        (self.root / ".frugly.json").write_text("{}", encoding="utf-8")
        text = self.ask()
        self.assertRegex(text, r"\d engineers.*debugger.*CLAUDE\.md.*ask whether")
        self.assertLess(len(text), 900)
        self.assertFalse((self.root / ".claude/agents").exists())  # only words
        self.assertEqual(self.ask(), "")


if __name__ == "__main__":
    unittest.main()
