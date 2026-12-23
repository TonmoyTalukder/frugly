"""Faults that a review of 0.1.0-beta.6 found. For each one, at least one test fails without the fix."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import DEFAULT, REPO, TempCase, Transcript

from frugly import __version__, agents, cli, config, gate, install, recap, search, settings, team, updates
from frugly.generate import generate

OLD, NEW = "0.1.0-beta.1", "9.0.0"


class Case(TempCase):
    def setUp(self):
        super().setUp()
        self.put("a.py", "x")

    def init(self, *platforms, **kwargs):
        return install.init(self.root, list(platforms or ("claude",)), **kwargs)

    def here(self, folder=".claude/agents"):
        return sorted(p.stem for p in (self.root / folder).glob("*"))

    def set_value(self, **values):
        path = self.root / ".frugly.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **values}), encoding="utf-8")

    def files(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def subagent(self, name, folder=None):
        path = (folder or self.root / ".claude") / "agents" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: {name}\ndescription: x\n---\nMine.\n", encoding="utf-8")

    def run_cli(self, *args, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return cli.main(list(args)), out.getvalue(), err.getvalue()

    def message(self, text="hello there"):
        return self.run_cli("hook", "idle", stdin=json.dumps(
            {"session_id": "s1", "cwd": str(self.root), "prompt": text, "transcript_path": "/nonexistent"}))

    def after_an_update(self, *docs):
        """The project as an older frugly left it, and nobody was told yet."""
        for doc in docs or ("CLAUDE.md",):
            self.put(doc, self.read(doc).replace("Read narrow", "Old rule"))


class UnknownEngineer(Case):
    def setUp(self):
        super().setUp()
        self.init()
        self.set_value(engineers="auto,cloud-engineer,-debugger")

    def test_a_command_says_it_and_writes_nothing(self):
        before = self.files()
        for args in (["init", "--no-link"], ["suggest"], ["set", "hooks", "off"]):
            with self.subTest(args=args):
                status, _, error = self.run_cli(*args)
                self.assertEqual(status, 2)
                self.assertIn("cloud-engineer", error)
                self.assertEqual(self.files(), before)

    def test_doctor_names_it_and_goes_on(self):
        status, out, _ = self.run_cli("doctor")
        self.assertEqual(status, 1)
        self.assertRegex(out, "error: .*cloud-engineer")
        self.assertIn("rules block in CLAUDE.md", out)

    def test_a_hook_keeps_the_names_that_it_knows(self):
        self.assertEqual(config.load_for_hook(self.root)["engineers"], "auto,-debugger")
        self.assertEqual(self.message()[0], 0)
        for value, want in (("cloud-engineer", "auto"), ("off,debugger", "auto"), ("debugger,x", "debugger")):
            self.set_value(engineers=value)
            self.assertEqual(config.load_for_hook(self.root)["engineers"], want)

    def test_a_command_repairs_it(self):
        settings.change(self.root, "engineers", ["debugger"])
        self.assertEqual(self.here(), ["debugger"])


class Notice(Case):
    def ask(self, root=None):
        return updates.notice(config.load_for_hook(root or self.root))

    def test_an_error_does_not_lose_it(self):
        self.init(engineers="off")
        self.after_an_update()
        good = self.read(".claude/settings.json")
        self.put(".claude/settings.json", "{bad")
        self.assertEqual(self.ask(), "")
        self.put(".claude/settings.json", good)
        self.assertIn("CLAUDE.md", self.ask())
        self.assertEqual(self.ask(), "")

    def test_an_error_does_not_lose_the_row_of_the_map(self):
        self.init()
        self.put(".claude/skills/change-workflow/SKILL.md", "| Task | Skills | Files |\n|---|---|---|\n"
                 "| Fix the order total | - | `a.py` |\n| Other | - | `b.py` |\n")
        self.after_an_update()
        for broken in ({"side_effect": RuntimeError("x")}, {"return_value": ""}):
            with mock.patch.object(updates, "notice", **broken):
                status, out, _ = self.message("please fix the order total")
            self.assertEqual(status, 0)
            self.assertIn("a.py", out)
            search.forget({"session_id": "s1"})

    def test_all_worktrees_share_it(self):
        self.init(engineers="off")
        self.after_an_update()
        trees = []
        for name in ("one", "two"):
            tree = self.dir / name
            tree.mkdir()
            (self.root / ".git/worktrees" / name).mkdir(parents=True)
            (tree / ".git").write_text(f"gitdir: {self.root}/.git/worktrees/{name}\n", encoding="utf-8")
            for rel in (".frugly.json", "CLAUDE.md"):
                (tree / rel).write_text(self.read(rel), encoding="utf-8")
            trees.append(tree)
        self.assertNotEqual(self.ask(trees[0]), "")
        self.assertEqual(self.ask(trees[1]), "")
        self.assertEqual(self.ask(), "")

    def copy_of(self, version, *files):
        self.put("tools/frugly/bin/frugly", "")
        self.put("tools/frugly/src/frugly/__init__.py", f'"""x"""\n\n__version__ = "{version}"\n')
        for name in files:
            self.put(f"tools/frugly/src/frugly/{name}", "")
        self.set_value(launcher="tools/frugly/bin/frugly")

    def test_an_older_copy_in_the_repository(self):
        self.init(engineers="off")
        self.set_value(engineers="debugger")
        self.copy_of(OLD)
        text = self.ask()
        self.assertRegex(text, f"version {OLD}.*first replace that copy.*tools/frugly/bin/frugly init")
        lines = self.init()
        self.assertTrue(any(OLD in line and "Replace the copy" in line for line in lines))
        self.assertEqual(self.here(), [])  # they would run a command that the copy does not have
        self.assertTrue(any(line.startswith("warning") and OLD in line for line in install.doctor(self.root)[0]))
        self.copy_of(OLD, "team.py")
        self.init()
        self.assertEqual(self.here(), ["debugger"])

    def test_a_copy_of_this_version(self):
        self.init(engineers="off")
        self.copy_of(__version__)
        self.init()
        self.assertEqual(self.ask(), "")

    def test_it_says_what_goes(self):
        self.put("CHANGELOG.md", "x")
        self.init()
        self.assertIn("release-engineer", self.here())
        (self.root / "CHANGELOG.md").unlink()
        text = self.ask()
        self.assertIn("remove 1 engineer that this project does not need any more (release-engineer)", text)
        self.assertNotIn("add ", text)


class YourOwn(Case):
    def test_a_code_reviewer_is_a_pr_reviewer(self):
        for own, same in (("code-reviewer", True), ("reviewer", True), ("react-code-reviewer", True),
                          ("pull-request-reviewer", True), ("security-code-reviewer", False), ("ui-reviewer", False),
                          ("code-writer", False), ("code-explorer", False)):
            with self.subTest(own=own):
                self.assertIs(team._same_job("pr-reviewer", own), same)
        self.assertTrue(team._same_job("security-reviewer", "security-code-reviewer"))
        self.subagent("code-reviewer")
        self.assertIn("No pr-reviewer, because you have code-reviewer.", self.init())
        self.assertNotIn("pr-reviewer", self.here())

    def test_one_in_a_folder(self):
        self.subagent("checks/code-reviewer")
        self.init()
        self.assertNotIn("pr-reviewer", self.here())

    def test_a_personal_one(self):
        self.subagent("debugger", self.dir / "claude")
        note = next(line for line in self.init() if "for all your projects" in line)
        self.assertIn("debugger", note)
        self.assertNotIn("debugger", self.here())
        self.assertFalse(any("do not match" in line for line in install.doctor(self.root)[0]))
        settings.change(self.root, "engineers", ["auto,debugger"])
        self.assertIn("debugger", self.here())

    def test_a_personal_one_takes_nothing_from_the_others(self):
        for kwargs in ({}, {"rules": True}):
            with self.subTest(**kwargs):
                self.init(**kwargs)
                self.subagent("debugger", self.dir / "claude")
                before = self.files()
                self.init()
                self.assertEqual(self.files(), before)
                (self.dir / "claude/agents/debugger.md").unlink()


class Generator(Case):
    def source(self, lines):
        self.put("agent-system/rules/00.md", "## R\n" + "- rule\n" * lines)

    def test_engineers_that_do_not_fit_stay_out(self):
        self.source(1)
        self.init(engineers="off")
        free = 200 - len(generate(config.load(self.root)) and self.read("CLAUDE.md").splitlines())
        self.source(free - 4)
        self.assertEqual(generate(config.load(self.root))[1], 0)
        lines = self.init(engineers="debugger,test-engineer")
        self.assertTrue(any("No new engineers: test-engineer, debugger" in line and "root_line_cap" in line
                            for line in lines))
        self.assertEqual(self.here("agent-system/agents"), [])
        self.assertEqual(generate(config.load(self.root))[1], 0)
        self.assertFalse(any("do not match" in line for line in install.doctor(self.root)[0]))
        settings.change(self.root, "generate.root_line_cap", ["260"])
        self.init()
        self.assertEqual(self.here("agent-system/agents"), ["debugger", "test-engineer"])
        self.assertEqual(generate(config.load(self.root))[1], 0)

    def test_an_engineer_from_before_the_source_goes_too(self):
        self.init("claude", "agents")
        self.init("claude", "agents", rules=True)
        settings.change(self.root, "engineers", ["auto,-debugger"])
        self.assertEqual(generate(config.load(self.root))[1], 0)
        for folder in (".claude/agents", ".codex/agents", "agent-system/agents"):
            self.assertNotIn("debugger", self.here(folder))
            self.assertIn("test-engineer", self.here(folder))

    def test_what_somebody_changed_before_the_source_stays(self):
        self.init(engineers="debugger")
        path = self.root / ".claude/agents/debugger.md"
        path.write_text(path.read_text(encoding="utf-8") + "- Mine.\n", encoding="utf-8")
        self.init(rules=True)
        self.init(engineers="off")
        self.assertIn("Mine.", path.read_text(encoding="utf-8"))

    def test_uninstall_names_what_it_leaves(self):
        self.init(rules=True, engineers="debugger")
        generate(config.load(self.root))
        last = install.uninstall(self.root)[-1]
        self.assertTrue(last.startswith("Left in place"))
        for name in ("agent-system/", "CLAUDE.md", "AGENTS.md", ".claude/agents/", ".codex/agents/"):
            self.assertIn(name, last)

    def test_uninstall_names_no_generator_without_one(self):
        self.init()
        self.assertNotIn("enerat", " ".join(install.uninstall(self.root)))


class OlderVersion(Case):
    def test_it_leaves_rules_engineers_and_hooks(self):
        self.init("claude", "agents", engineers="debugger")
        self.put(".claude/agents/debugger.md", self.read(".claude/agents/debugger.md").replace(__version__, NEW))
        self.after_an_update("CLAUDE.md", "AGENTS.md")
        for rel in (".claude/settings.json", ".codex/hooks.json"):
            self.put(rel, self.read(rel).replace("hook recap", "hook recap --new"))
        before = self.files()
        lines = self.init("claude", "agents")
        self.assertEqual(self.files(), before)
        self.assertEqual(sum(NEW in line for line in lines), 1)
        found = install.doctor(self.root)[0]
        self.assertEqual([line for line in found if line.startswith("warning")], [
            f"warning: this project was set up by frugly {NEW}, and yours is {__version__}. Update frugly"])

    def test_the_hooks_can_still_be_turned_off(self):
        self.init(engineers="debugger")
        self.put(".claude/agents/debugger.md", self.read(".claude/agents/debugger.md").replace(__version__, NEW))
        settings.change(self.root, "hooks", ["off"])
        self.assertNotIn("frugly hook", self.read(".claude/settings.json"))


class Root(Case):
    def setUp(self):
        super().setUp()
        self.dir, self.root = self.dir.resolve(), self.root.resolve()  # on macOS, the temporary folder is a symlink
        self.put(".frugly.json", '{"compact": {"stage": 7}}')
        self.inner = self.root / "libs/inner"
        self.inner.mkdir(parents=True)

    def stage(self, session, cwd=None):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(session)}):
            found = config.load_for_hook(cwd or self.inner)
        return found["compact"]["stage"], found.root

    def test_another_repository_inside_the_project(self):
        for name, make in (("repository", lambda: (self.inner / ".git").mkdir()),
                           ("submodule", lambda: (self.inner / ".git").write_text("gitdir: ../../.git/modules/x\n"))):
            with self.subTest(name=name):
                make()
                self.assertEqual(self.stage(self.root), (7, self.root))
                self.assertEqual(self.stage(self.root, self.root / "libs"), (7, self.root))
                # A session that starts in there is about that repository, not about the one around it.
                self.assertEqual(self.stage(self.inner), (200_000, self.inner))
                (self.inner / ".frugly.json").write_text('{"compact": {"stage": 9}}', encoding="utf-8")
                self.assertEqual(self.stage(self.root), (9, self.inner))
                (self.inner / ".frugly.json").unlink()
                if name == "repository":
                    (self.inner / ".git").rmdir()

    def test_a_worktree_is_its_own_checkout(self):
        (self.inner / ".git").write_text(f"gitdir: {self.root}/.git/worktrees/x\n", encoding="utf-8")
        self.assertEqual(self.stage(self.root)[1], self.inner)

    def test_a_worktree_through_a_symlink(self):
        (self.dir / "link").symlink_to(self.root)
        (self.inner / ".git").write_text(f"gitdir: {self.dir}/link/.git/worktrees/x\n", encoding="utf-8")
        self.assertEqual(config.main_checkout(self.inner), self.root)

    def test_a_repository_somewhere_else(self):
        other = self.dir / "other"
        (other / ".git").mkdir(parents=True)
        self.assertEqual(self.stage(self.root, other), (200_000, other))

    def starts(self, folder):
        """Whether the shell guard of the search hook starts frugly."""
        run = subprocess.run(["sh", "-c", install.SEARCH_GUARD + "echo started"], capture_output=True, text=True,
                             cwd=folder, timeout=10, env={**os.environ, "CLAUDE_PROJECT_DIR": str(folder)}, check=False)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        return "started" in run.stdout

    def test_the_search_hook_starts_from_a_folder_below(self):
        self.assertTrue(self.starts(self.root))
        self.assertTrue(self.starts(self.inner))
        self.put(".frugly.json", '{"search": {"mode": "off"}}')
        self.assertFalse(self.starts(self.inner))
        (self.root / ".frugly.json").unlink()
        self.assertFalse(self.starts(self.inner))
        self.assertFalse(self.starts(Path("/")))


class SameMoment(Case):
    """Two hooks of one session at once. Reading is slow here, so without a lock both see the old state."""

    def both(self, *jobs):
        found = [None] * len(jobs)

        def run(i):
            found[i] = jobs[i]()
        threads = [threading.Thread(target=run, args=(i,)) for i in range(len(jobs))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return found

    @staticmethod
    def slow(function):
        def slowly(*args, **kwargs):
            result = function(*args, **kwargs)
            time.sleep(0.05)
            return result
        return slowly

    def test_two_held_messages(self):
        main = self.dir / "s1.jsonl"
        main.write_text("", encoding="utf-8")
        folder = self.dir / "s1/subagents"
        folder.mkdir(parents=True)
        for name in ("aaa", "bbb"):
            (folder / f"agent-{name}.jsonl").write_text(json.dumps({
                "type": "assistant", "timestamp": "2026-12-23T01:00:00Z", "message": {
                    "id": "m", "model": "claude-test", "content": [],
                    "usage": {"input_tokens": 1, "cache_read_input_tokens": 200_000, "cache_creation_input_tokens": 0,
                              "output_tokens": 5}}}) + "\n", encoding="utf-8")

        def send(name):
            return lambda: agents.reuse({"tool_name": "SendMessage", "tool_input": {"to": name}, "session_id": "s1",
                                         "transcript_path": str(main)}, DEFAULT)
        with mock.patch.object(gate, "load_state", self.slow(gate.load_state)):
            self.assertTrue(all(self.both(send("aaa"), send("bbb"))))
        self.assertEqual(self.both(send("aaa"), send("bbb")), [None, None])

    def test_two_steps_of_a_search(self):
        self.init(engineers="off")
        cfg = config.load(self.root)

        def step(name):
            return lambda: search.hook({"session_id": "s1", "cwd": str(self.root), "tool_calls": [
                {"tool_name": "Read", "tool_input": {"file_path": str(self.root / name)}, "tool_response": "x"}]}, cfg)
        with mock.patch.object(search, "load_state", self.slow(search.load_state)), \
                mock.patch.object(search, "_graph", return_value=None):
            self.both(step("a.py"), step("b.py"))
        self.assertEqual(gate.load_state("s1-search")["count"], 2)

    def test_two_sessions_that_learn(self):
        cfg = config.build(self.root, {})
        case = {"places": [["a.py", 1, 2]], "shown": True, "steps": 1, "chars": 0}
        with mock.patch.object(search, "load_limit", self.slow(search.load_limit)):
            self.both(*[lambda: search._learn(cfg, dict(case))] * 2)
        self.assertEqual(len(search.load_limit(cfg)["shown"]), 2)

    def between(self, change):
        """Another hook writes while this one reads the transcript."""
        read = gate.transcript.read

        def reading(path):
            gate.save_state("s", {**gate.load_state("s"), **change})
            return read(path)
        return mock.patch.object(gate.transcript, "read", reading)

    def test_the_idle_rule_and_the_gate_keep_what_others_wrote(self):
        talk = Transcript(self.dir).call(410_000, when=time.time() - 7200)
        with self.between({"window": 123}):
            self.assertIsNotNone(gate.idle({"session_id": "s", "prompt": "go on", "transcript_path": talk.write()},
                                           DEFAULT))
        self.assertEqual(gate.load_state("s")["window"], 123)
        talk.bash("go test ./x", "Exit code 1\n--- FAIL: TestX (0.00s)\nFAIL", True)
        event = {"trigger": "auto", "session_id": "s", "transcript_path": talk.write()}
        load = gate.load_state

        def late(*args, **kwargs):  # the gate reads its state after the transcript
            state = load(*args, **kwargs)
            gate.save_state("s", {**state, "other": 1})
            return state
        with mock.patch.object(gate, "analyse", self.slow(gate.analyse)), mock.patch.object(gate, "load_state", late):
            self.assertIsNotNone(gate.gate(event, DEFAULT))
        self.assertEqual(gate.load_state("s").get("other"), 1)
        recap._log({"session_id": "s"}, DEFAULT, 0)
        self.assertNotIn("waiting_since", gate.load_state("s"))
        self.assertEqual(gate.load_state("s")["window"], 123)

    def test_a_lock_that_somebody_holds_does_not_stop_a_hook(self):
        with gate.lock_state("s"), mock.patch.object(gate.time, "sleep"):
            self.assertTrue(gate.update_state("s", window=1))
        self.assertEqual(gate.load_state("s"), {"window": 1})


class Site(unittest.TestCase):
    def test_an_option_is_no_folder(self):
        for args in (["--check"], ["-h"], ["_site", "more"]):
            with self.subTest(args=args):
                run = subprocess.Popen([sys.executable, str(REPO / "scripts/build_site.py"), *args], cwd="/",
                                       stderr=subprocess.PIPE, text=True)
                self.assertIn("usage", run.communicate(timeout=60)[1])
                self.assertEqual(run.returncode, 1)


if __name__ == "__main__":
    unittest.main()
