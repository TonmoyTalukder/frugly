"""The documentation must work as written: links, configuration examples and the commands it promises."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import helpers  # noqa: F401  (finds the package)

from frugly import __version__, cli, config, gate, settings

ROOT = Path(__file__).resolve().parents[1]
PAGES = [*sorted(ROOT.glob("*.md")), *sorted((ROOT / "docs").glob("*.md"))]


def anchors(page: Path) -> set[str]:
    text = re.sub(r"^```.*?^```", "", page.read_text(encoding="utf-8"), flags=re.M | re.S)
    return {re.sub(r"[^\w -]", "", head).strip().lower().replace(" ", "-")
            for head in re.findall(r"^#+ (.*)", text, re.M)}


def examples(name: str) -> list[dict]:
    text = (ROOT / "docs" / name).read_text(encoding="utf-8")
    return [json.loads(re.sub(r"^ +", "", block, flags=re.M))
            for block in re.findall(r"^ *```json\n(.*?)^ *```", text, re.M | re.S)]


class Docs(unittest.TestCase):
    def test_links(self):
        for page in PAGES:
            for link in re.findall(r"\]\((?!https?://)([^)\s]+)\)", page.read_text(encoding="utf-8")):
                with self.subTest(page=page.name, link=link):
                    path, _, anchor = link.partition("#")
                    target = page.parent / path if path else page
                    self.assertTrue(target.exists())
                    if anchor:
                        self.assertIn(anchor, anchors(target))

    def test_every_page_is_in_the_index(self):
        index = (ROOT / "docs/README.md").read_text(encoding="utf-8")
        for page in (ROOT / "docs").glob("*.md"):
            self.assertTrue(page.name == "README.md" or f"]({page.name})" in index, page.name)

    def test_configuration_examples(self):
        found = [example for page in ("installation.md", "integration.md", "configuration.md", "beta.md")
                 for example in examples(page)]
        self.assertGreater(len(found), 5)
        for example in found:
            with self.subTest(example=example):
                config.build(ROOT, example)

    def test_the_version_is_the_same_everywhere(self):
        for page in ("README.md", "docs/installation.md", "docs/integration.md", "docs/beta.md"):
            with self.subTest(page=page):
                text = (ROOT / page).read_text(encoding="utf-8")
                found = re.findall(r"\d+\.\d+\.\d+-(?:beta|rc)\.\d+", text)
                self.assertEqual(set(found), {__version__})
        latest = re.search(r"^## (\d\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(latest.group(1), __version__)

    def test_every_setting_is_documented(self):
        text = (ROOT / "docs/configuration.md").read_text(encoding="utf-8")
        for key, value in config.DEFAULTS.items():
            for name in [f"{key}.{sub}" for sub in value] if isinstance(value, dict) else [key]:
                with self.subTest(name=name):
                    self.assertIn(f"| `{name}` |", text)

    def test_every_command_is_documented(self):
        text = (ROOT / "docs/commands.md").read_text(encoding="utf-8")
        commands = next(a for a in cli._parser()._actions if a.dest == "cmd").choices
        for name, parser in commands.items():
            self.assertRegex(text, rf"`frugly {name}\b")
            for option in (o for a in parser._actions for o in a.option_strings if o not in ("-h", "--help")):
                with self.subTest(command=name, option=option):
                    self.assertRegex(text, rf"[` ]{option}\b")
        for name in set(re.findall(r"`frugly ([a-z][a-z-]*)", text)):
            self.assertIn(name, commands)

    def test_the_commands_for_settings(self):
        """Every `frugly set NAME VALUE` that is promised names a setting that takes the value."""
        found = set()
        for page in [*PAGES, *sorted((ROOT / "site").glob("*.html")), ROOT / "skills/frugly/SKILL.md"]:
            text = page.read_text(encoding="utf-8")
            found |= set(re.findall(r"frugly set ([a-z_]+(?:\.[a-z_]+)?) ([\w.,-]+)", text))
        self.assertGreater(len(found), 6)
        for name, value in found:
            if "NAME" in value:  # stands for a name
                continue
            with self.subTest(name=name, value=value):
                self.assertIn(name, settings.names())
                if value != "default":
                    settings.parse(name, [value])

    def test_the_commands_in_the_toolchain_table(self):
        for preset, commands in {
                "go": "go test ./...|go vet ./...|go build ./...|golangci-lint run",
                "node": "npm test|npm run test:unit|pnpm lint|yarn build|bun run typecheck|"
                        "npm run type-check|npm run check|npx jest|npx vitest run|npx playwright test|"
                        "npx eslint .|npx tsc --noEmit|npx biome check .|next build",
                "python": "pytest -q|python -m unittest|python manage.py test|mypy .|ruff check .|tox|nox|"
                          "poetry run pytest|uv run pytest",
                "php": "php artisan test|./vendor/bin/pest|vendor/bin/phpunit|vendor/bin/phpstan analyse|"
                       "vendor/bin/psalm|composer test|sail artisan test|"
                       "docker compose exec app php artisan test",
                "java": "./mvnw test|mvn verify|./gradlew test|./gradlew build|./gradlew :api:test",
                "rust": "cargo test|cargo build|cargo check|cargo clippy|cargo nextest run",
                "dotnet": "dotnet test|dotnet build",
                "ruby": "bundle exec rspec|bin/rails test|rubocop",
                "make": "make test|just test"}.items():
            only = config.build(ROOT, {"presets": [preset]})
            for command in commands.split("|"):
                with self.subTest(preset=preset, command=command):
                    self.assertTrue(only.is_check(command))

    def test_the_examples_for_other_tools(self):
        text = (ROOT / "docs/integration.md").read_text(encoding="utf-8")
        rows = {name: [json.loads(cell.replace("\\|", "|")) for cell in re.findall(r'`(".*?")`', line)]
                for line in text.splitlines()
                if (name := line.split("|")[1].strip() if line.startswith("| ") else "") in (
                    "Flutter", "Elixir", "Swift", "C and C++", "Bazel")}
        for name, check in (("Python", r"\bflake8\b"), ("PHP", r"\bpint --test\b")):
            example = next(e for e in examples("integration.md") if e.get("checks") == [check])
            rows[name] = [check, *example["failures"]]
        for name, command, output, failed in (
                ("Flutter", "flutter test", "00:02 +3 -1: Some tests failed.", True),
                ("Flutter", "flutter test", "00:02 +4: All tests passed!", False),
                ("Flutter", "flutter analyze", "3 issues found. (ran in 1.2s)", True),
                ("Flutter", "flutter analyze", "No issues found! (ran in 1.2s)", False),
                ("Elixir", "mix test", "5 tests, 1 failure", True),
                ("Elixir", "mix test", "5 tests, 0 failures", False),
                ("Swift", "swift test", "Executed 5 tests, with 1 failure (0 unexpected) in 0.1 s", True),
                ("C and C++", "ctest", "50% tests passed, 1 tests failed out of 2", True),
                ("C and C++", "ctest", "100% tests passed, 0 tests failed out of 2", False),
                ("Bazel", "bazel test //...", "//a:t     FAILED in 0.1s", True),
                ("Python", "flake8", "app/a.py:1:1: E302 expected 2 blank lines", True),
                ("PHP", "vendor/bin/pint --test", "  FAIL  ........ 3 files, 1 style issue", True),
                ("PHP", "vendor/bin/pint --test", "  PASS  ........ 3 files", False)):
            with self.subTest(command=command, output=output):
                check, *failures = rows[name]
                cfg = config.build(ROOT, {"presets": [], "checks": [check], "failures": failures})
                self.assertIs(gate.verdict(f"{command} | tail", output, False, cfg), failed)


class LargeReads(unittest.TestCase):
    """scripts/research/reads.py compares the line about reading with the one that was there before."""

    def test_the_two_rules_differ_only_in_that_line(self):
        sys.path.insert(0, str(ROOT / "scripts/research"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts/research"))
        import reads
        now, short = reads._rules(False), reads._rules(True)
        self.assertIn("at most about 120 at a time", now)
        self.assertNotIn("120", short)
        rest = [line for line in now.splitlines() if line in short.splitlines()]
        self.assertEqual("\n".join(rest) + "\n", short.replace(reads.SHORT, ""))
        self.assertIn("paid for again in every later step", reads._alone())


if __name__ == "__main__":
    unittest.main()
