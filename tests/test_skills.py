from __future__ import annotations

import json
import re
import unittest

from helpers import REPO, TempCase

from frugly import companions, config, install, skills
from frugly.generate import generate, split_frontmatter

HEAD = ("| Task | Skills | Look at first | Also update | Prove it with |\n|---|---|---|---|---|\n")
FILLED = "---\nname: change-workflow\ndescription: x\n---\n# W\n\n" + HEAD
ENTRY = ".claude/skills/change-workflow/SKILL.md"
ALL = [*skills.STARTERS, *skills.OPTIONAL]


class Skills(TempCase):
    def init(self, *platforms, names=skills.STARTERS, **kwargs):
        return install.init(self.root, list(platforms or ("claude",)), skills=list(names), **kwargs)

    def warnings(self):
        return [m for level, m in skills.check(config.load(self.root)) if level == "warning"]

    def table(self, *rows):
        self.put(ENTRY, FILLED + "".join(f"| {r} |\n" for r in rows))

    def test_templates_are_valid_and_name_no_stack(self):
        stack = re.compile(r"\b(golang|go test|npm|next\.?js|react|laravel|artisan|php|python|pytest|django|"
                           r"java|maven|gradle|cargo|docker|postgres\w*|"
                           r"\w*sql\w*|css|swift\w*|supabase)\b", re.I)
        for name in (*ALL, skills.SETUP):
            with self.subTest(name=name):
                text = skills.template(name)
                meta, _ = split_frontmatter(text, skills.TEMPLATES / name)
                self.assertEqual(meta["name"], name)
                self.assertLessEqual(len(meta["description"]), 250)
                self.assertLessEqual(len(text.splitlines()), 90 if name in skills.IN_THE_PLUGIN else 70)
                self.assertIsNone(stack.search(text))

    def test_init_twice_and_uninstall(self):
        self.init("claude", "agents", names=ALL)
        self.assertIn("change-workflow", self.read("CLAUDE.md"))
        self.assertIn("change-workflow", self.read("AGENTS.md"))
        setup = self.read(".claude/skills/frugly-setup/SKILL.md")
        self.assertIn(f"`{ENTRY}` and `.agents/skills/", setup)
        self.assertNotRegex(setup, r"\{\w+\}")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.init("claude", "agents", names=ALL)
        install.init(self.root, ["claude", "agents"])  # a later init without --skills keeps the rule
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        install.uninstall(self.root)
        self.assertFalse((self.root / ".claude/skills").exists())
        self.assertFalse((self.root / ".agents/skills").exists())

    def test_the_users_skills_stay(self):
        mine = self.put(".claude/skills/ask-first/SKILL.md", "---\nname: ask-first\ndescription: mine\n---\n")
        self.assertIn("Kept your .claude/skills/ask-first/SKILL.md", self.init())
        self.put(".claude/skills/project-notes/builds.md", "# A note\n")
        self.table("a | - | - | - | x")
        messages = install.uninstall(self.root)
        self.assertIn("mine", mine.read_text(encoding="utf-8"))
        for name in ("ask-first", "project-notes", "change-workflow"):
            self.assertTrue((self.root / ".claude/skills" / name / "SKILL.md").exists())
            self.assertIn(f".claude/skills/{name}", messages[-1])
        self.assertFalse((self.root / ".claude/skills/frugly-setup").exists())

    def test_dry_run_and_a_platform_without_skills_write_none(self):
        self.init(dry_run=True)
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file()], [])
        self.assertTrue(any("No skills written" in m for m in self.init("gemini")))
        self.assertNotIn("change-workflow", self.read("GEMINI.md"))

    def test_with_the_generator_the_source_holds_them_once(self):
        self.init(rules=True)
        self.assertFalse((self.root / ENTRY).exists())
        self.assertFalse((self.root / "agent-system/skills/example.md").exists())
        cfg = config.load(self.root)
        self.assertEqual(generate(cfg)[1], 0)
        self.assertIn("load the `change-workflow` skill", self.read("CLAUDE.md"))
        self.assertTrue((self.root / ".claude/skills/frugly-setup/SKILL.md").exists())
        self.assertIn("agent-system/skills/change-workflow.md", self.warnings()[0])

    def test_a_note_survives_the_generator(self):
        self.init(rules=True)
        cfg = config.load(self.root)
        generate(cfg)
        text = self.read(".claude/skills/project-notes/SKILL.md")
        self.assertIn("`agent-system/skills/project-notes/<area>.md`", text)
        self.assertNotIn("in this folder, add", text)
        self.put("agent-system/skills/project-notes/builds.md", "## A note\n")
        source = "agent-system/skills/project-notes.md"
        self.put(source, self.read(source).replace("|---|---|\n", "|---|---|\n| builds | `builds.md` |\n"))
        self.assertEqual(generate(cfg)[1], 0)
        for tree in skills.TREES.values():
            self.assertIn("A note", self.read(f"{tree}/project-notes/builds.md"))
            self.assertIn("| builds |", self.read(f"{tree}/project-notes/SKILL.md"))
        self.assertIn(skills._NOTES_HERE, skills.template("project-notes"))

    def test_doctor_reads_the_table(self):
        self.init()
        self.assertIn("not filled in", self.warnings()[0])
        for path in ("app/(shop)/[id]/page.tsx", "app/Http/Kernel.php", "README.md"):
            self.put(path, "x")
        good = ("A page | `ask-first` | `app/(shop)/[id]/page.tsx`, `app/Http/` | `README.md`, "
                "`db/<name>.sql`, "
                "`/api/v1/x`, `@org/ui`, `src/**/*.ts`, `App\\Models\\User`, `x.New` | `make a \\| tail`")
        self.table(good)
        self.assertEqual(self.warnings(), [])
        self.assertEqual(install.doctor(self.root, strict=True)[1], 0)
        self.assertEqual(skills.rows(self.read(ENTRY))[0][4], "`make a | tail`")
        self.table(good, "B | `gone-skill` | `src/gone.py` | `CHANGES.md` | `x`", "C | - | ` ` |", "D")
        found = "\n".join(self.warnings())
        for text in ("gone-skill", "src/gone.py", "CHANGES.md"):
            self.assertIn(text, found)
        self.assertEqual(len(self.warnings()), 3)

    def plugins(self, path, **on):
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        data["enabledPlugins"] = {f"{name}@market": value for name, value in on.items()}
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_a_skill_from_a_plugin(self):
        self.init()
        self.table("A page | `impeccable:impeccable` | - | - | x")
        self.assertIn("--scope project", self.warnings()[0])
        user, project = self.dir / "claude/settings.json", self.root / ".claude/settings.json"
        self.plugins(user, impeccable=True)  # only for this user: a teammate still lacks it
        self.assertEqual(len(self.warnings()), 1)
        self.plugins(project, impeccable=False)
        self.assertEqual(len(self.warnings()), 1)
        self.plugins(project, impeccable=True)
        self.assertEqual(self.warnings(), [])

    def test_superpowers_and_the_entry_skill(self):
        user, local = self.dir / "claude/settings.json", self.root / ".claude/settings.local.json"
        self.plugins(user, superpowers=True)
        self.assertTrue(any("superpowers is on" in m for m in self.init()))
        self.table("a | - | - | - | x")
        self.assertIn("superpowers is on", self.warnings()[0])
        self.plugins(local, superpowers=False)  # off in this project
        self.assertEqual(self.warnings(), [])
        self.plugins(local, superpowers=True)
        (self.root / ENTRY).unlink()  # the other way to solve it
        self.assertEqual(self.warnings(), [])

    def test_a_broken_settings_file_turns_nothing_on(self):
        for text in ("{broken", "[]", '{"enabledPlugins": 5}', '{"enabledPlugins": ["x"]}'):
            self.put(".claude/settings.json", text)
            self.assertEqual(companions.active(self.root), set())

    def test_the_list_of_companions(self):
        ids = [c["id"] for c in companions.COMPANIONS]
        self.assertEqual(len(ids), len(set(ids)))
        for item in companions.COMPANIONS:
            with self.subTest(item["id"]):
                self.assertTrue(all(item.get(k) for k in ("group", "licence", "source", "fits", "effect")))
                self.assertTrue(item["source"].startswith("https://github.com/"))
                self.assertTrue(item["id"].endswith("@" + companions.OFFICIAL) or item.get("add"))
                if item.get("skill"):
                    self.assertTrue(item["skill"].startswith(companions.name_of(item["id"]) + ":"))
        self.plugins(self.root / ".claude/settings.json", impeccable=True)
        text = "\n".join(skills.listing(config.load(self.root)))
        for name in skills.OPTIONAL:
            self.assertIn(f"  {name}: ", text)
        self.assertIn("impeccable (group: interface, already on here)", text)
        self.assertIn("claude plugin install superpowers@claude-plugins-official --scope project", text)

    def test_the_skill_that_the_plugin_brings(self):
        for name in skills.IN_THE_PLUGIN:
            self.assertEqual((REPO / f"skills/{name}/SKILL.md").read_text(encoding="utf-8"), skills.template(name))
        path = ".claude/skills/pr-review/SKILL.md"
        self.init(names=["pr-review"])  # for people without the plugin
        self.assertTrue((self.root / path).is_file())
        install.uninstall(self.root)
        self.assertFalse((self.root / path).exists())
        self.plugins(self.root / ".claude/settings.json", frugly=True)
        self.assertTrue(any("brings it: pr-review" in m for m in self.init(names=ALL)))
        self.assertFalse((self.root / path).exists())
        self.assertTrue((self.root / ".claude/skills/grill-me/SKILL.md").is_file())

    def test_a_skill_starts_the_copy_of_the_project(self):
        self.put(".frugly.json", '{"launcher": "tools/frugly/bin/frugly"}')
        path = ".claude/skills/pr-review/SKILL.md"
        self.init(names=["pr-review"])
        self.assertIn("`tools/frugly/bin/frugly graph --diff BASE`", self.read(path))
        self.assertIn("`tools/frugly/bin/frugly graph", install.show(config.load(self.root), "pr-review"))
        install.uninstall(self.root)
        self.assertFalse((self.root / path).exists())

    def test_an_optional_skill_added_later(self):
        self.assertFalse(any("Next: name" in m for m in self.init(names=["api-changes"])))
        self.assertFalse((self.root / ENTRY).exists())
        self.assertFalse((self.root / ".claude/skills/frugly-setup").exists())
        self.init()
        self.table("a | - | - | - | x")
        before = self.read(ENTRY)
        self.assertTrue(any("Next: name" in m for m in self.init(names=["design-styles"])))
        self.assertEqual(self.read(ENTRY), before)
        text = "\n".join(skills.listing(config.load(self.root)))
        self.assertIn("design-styles (here): ", text)
        self.assertIn("database-changes: ", text)
        self.table("a | `design-styles`, `api-changes` | - | - | x")
        self.assertEqual(self.warnings(), [])

    def test_choose(self):
        self.assertEqual(skills.choose(""), list(skills.STARTERS))
        self.assertEqual(skills.choose("all"), ALL)
        self.assertEqual(skills.choose("ask-first, spec-and-plan"), ["ask-first", "spec-and-plan"])
        with self.assertRaises(ValueError):
            skills.choose("ask-first,nope")

    def test_a_name_in_the_map_must_be_in_the_file(self):
        from frugly.skills import _wrong_place
        self.put("shop/orders.py", "class Orders:\n    def create(self):\n        pass\n")
        for token, wrong in (("shop/orders.py:Orders.create", ""), ("shop/orders.py", ""),
                             ("shop/orders.py:cancel", "has no"), ("shop/gone.py:create", "does not exist"),
                             ("shop:create", ""), ("make test:unit", ""),
                             ("https://x.dev/a", "")):
            with self.subTest(token=token):
                self.assertIn(wrong, _wrong_place(self.root, token))
                self.assertEqual(bool(wrong), bool(_wrong_place(self.root, token)))


if __name__ == "__main__":
    unittest.main()
