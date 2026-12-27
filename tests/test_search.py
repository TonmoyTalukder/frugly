"""The count of look-ups in a row, what the agent is told at the limit, and how the limit moves."""
import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

from helpers import TempCase

from frugly import cli, config, findings, graph, search, settings
from frugly.gate import load_state


class Calls(TempCase):
    def test_what_only_looks(self):
        for command, wanted in (
                ("grep -rn applyScope src", (True, ["applyScope"], [])),
                ("cd app && grep -rn -A 3 'applyScope(' --include '*.go' . | head -20", (True, ["applyScope"], [])),
                ("sed -n 1,40p src/a.py", (True, [], ["src/a.py"])),
                ("cat src/a.py src/b.py 2>/dev/null", (True, [], ["src/a.py", "src/b.py"])),
                ("find . -name '*OrderScope*'", (True, ["OrderScope"], [])),
                ("git log --oneline -5", (True, [], [])), ("git grep loadOrder", (True, ["loadOrder"], [])),
                ("sed -i s/a/b/ src/a.py", (False, [], [])), ("grep -r x . > out.txt", (False, [], [])),
                ("find . -name '*.tmp' -delete", (False, [], [])), ("git commit -m 'grep it'", (False, [], [])),
                ("go test ./... | grep FAIL", (False, [], [])), ("echo done", (False, [], [])),
                ("python3 x.py", (False, [], []))):
            with self.subTest(command=command):
                self.assertEqual(search.of_command(command), wanted)

    def test_other_tools(self):
        self.assertEqual(search.of_call("Read", {"file_path": "/a/b.py"}), (True, [], ["/a/b.py"]))
        self.assertEqual(search.of_call("Grep", {"pattern": "loadOrder|saveOrder"})[1], ["loadOrder", "saveOrder"])
        self.assertIsNone(search.of_call("TodoWrite", {})[0])
        for tool in ("Edit", "Agent", "mcp__x__y"):
            self.assertIs(search.of_call(tool, {})[0], False)


class Case(TempCase):
    def setUp(self):
        super().setUp()
        (self.root / ".git").rmdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.put("shop/orders.py", "from shop.money import show_money\n\n\ndef create_order(total):\n"
                                   "    return show_money(total)\n")
        self.put("shop/money.py", "def show_money(cents):\n    return str(cents)\n")
        self.put("shop/other.py", "def unrelated():\n    return 1\n")
        self.put(".frugly.json", "{}")
        self.started = []
        patch = mock.patch.object(graph, "start", self.started.append)
        patch.start()
        self.addCleanup(patch.stop)

    def config(self, **values):
        return config.build(self.root, {"search": values})

    def response(self, values):
        path = values.get("file_path", "")
        if not path.endswith(".py"):
            return ""
        lines = self.read(path.removeprefix(f"{self.root}/")).splitlines()
        return "\n".join(f"{i}\t{line}" for i, line in enumerate(lines, 1))

    def step(self, tool="Read", cfg=None, chance=255, agent=None, now=1000.0, **values):
        values = values or {"file_path": str(self.root / "shop/orders.py")}
        event = {"session_id": "s", "cwd": str(self.root), "tool_calls": [
            {"tool_name": tool, "tool_input": values, "tool_response": self.response(values)}]}
        if agent:
            event["agent_id"] = agent
        found = search.hook(event, cfg or self.config(), now, chance)
        return found and found["hookSpecificOutput"]["additionalContext"]

    def state(self):
        return load_state("s-search")

    def log(self):
        path = self.root / ".frugly/findings.md"
        return [line for line in path.read_text(encoding="utf-8").splitlines() if "| search |" in line] \
            if path.exists() else []


class Hook(Case):
    def test_the_places_come_at_the_limit(self):
        graph.build(self.root).close()
        self.assertEqual([self.step() for _ in range(4)], [None] * 4)
        text = self.step()
        self.assertIn("5 look-ups in a row", text)
        self.assertIn("- shop/money.py:1-2 show_money", text)
        self.assertNotIn("orders.py", text)  # read already
        self.assertNotIn("other.py", text)
        self.assertNotIn("subagent", text)
        self.assertIsNone(self.step())

    def test_the_exact_lines_come_with_it(self):
        graph.build(self.root).close()
        text = [self.step() for _ in range(5)][-1]
        self.assertIn("shop/money.py 1-2:\n1\tdef show_money(cents):\n2\t    return str(cents)", text)
        self.assertLess(len(text), search.MOST_CODE + 2000)

    def test_a_file_that_the_agent_may_not_read_is_not_shown(self):
        graph.build(self.root).close()
        for i, (rule, shown) in enumerate((
                ("Read(shop/money.py)", False), ("Read(./shop/**)", False), ("Read(money.py)", False),
                ("Read", False), ("Edit(*.py)", False), ("Read(**/money.*)", False), ("Read(shop)", False),
                (f"Read(/{self.root}/shop/*)", False), ("Read(/shop/m?ney.py)", False), ("Read([a-z]*)", False),
                ("Read(//**)", False),
                ("Read(secret/**)", True), ("Read(./.env)", True), ("Bash(rm:*)", True), ("Read(~/.ssh/**)", True))):
            with self.subTest(rule=rule):
                self.put(".claude/settings.json", json.dumps({"permissions": {"deny": [rule]}}))
                search.new_message({"session_id": "s", "prompt": str(i)}, self.config())
                search.forget({"session_id": "s"})
                text = [self.step() for _ in range(5)][-1]
                self.assertIn("- shop/money.py:1-2 show_money", text)
                self.assertEqual("def show_money" in text, shown)
        self.put(".claude/settings.json", "{ broken")
        self.assertIsNone(search._denied(self.root))

    def test_after_a_compaction_every_file_counts_again(self):
        self.step()
        self.assertEqual(self.state()["ranges"], {"shop/orders.py": [[1, 5]]})
        search.forget({"session_id": "s"})
        self.assertNotIn("ranges", self.state())

    def test_other_work_and_a_message_begin_again(self):
        for change in (lambda: self.step("Edit", file_path="a"),
                       lambda: search.new_message({"session_id": "s", "prompt": "and now?"}, self.config())):
            for _ in range(4):
                self.step()
            change()
            self.assertEqual(self.state().get("count", 0), 0)

    def test_calls_at_once_count_one_by_one(self):
        read = {"tool_name": "Read", "tool_input": {"file_path": "shop/orders.py"}, "tool_response": ""}
        event = {"session_id": "s", "cwd": str(self.root), "tool_calls": [read] * 4}
        self.assertIsNone(search.hook(event, self.config()))
        self.assertEqual(self.state()["count"], 4)
        event["tool_calls"] = [read, {"tool_name": "TodoWrite", "tool_input": {}}]
        self.assertIsNotNone(search.hook(event, self.config(adapt=False)))
        self.assertEqual(self.state()["count"], 5)

    def test_without_an_answer_it_names_a_subagent(self):
        for _ in range(4):
            self.step()
        self.assertIn("subagent", self.step())  # there is no graph yet

    def test_a_subagent_counts_for_itself(self):
        for _ in range(4):
            self.step()
        self.assertEqual([self.step(agent="a1") for _ in range(6)], [None] * 6)  # and it gets no such advice
        self.assertEqual(self.state()["count"], 4)

    def test_a_long_search_is_told_again(self):
        graph.build(self.root).close()
        texts = [self.step() for _ in range(15)]
        self.assertEqual([i for i, text in enumerate(texts, 1) if text], [5, 15])
        self.assertIn("subagent", texts[-1])

    def test_one_in_four_is_only_watched(self):
        graph.build(self.root).close()
        for _ in range(4):
            self.step()
        self.assertIsNone(self.step(chance=10))
        self.step(file_path=str(self.root / "shop/money.py"))
        self.step("Edit", file_path="a")
        self.assertIn("5 look-ups in a row: 1 places not shown, to compare; 1 of them opened, 1 more look-ups",
                      self.log()[-1])
        self.assertEqual(len(search.load_limit(self.config())["kept"]), 1)

    def test_what_it_notes_holds_no_names(self):
        graph.build(self.root).close()
        for _ in range(7):
            self.step()
        self.step("Edit", file_path="a")
        self.assertIn("5 look-ups in a row: 1 places shown, 2 more look-ups", self.log()[-1])
        self.assertNotIn("money", "".join(self.log()))

    def test_the_state_holds_no_text_of_the_message(self):
        search.new_message({"session_id": "s", "prompt": "please fix the OrderTotal for Miller"}, self.config())
        self.assertEqual(self.state()["words"], ["fix", "OrderTotal", "Miller"])

    def test_the_graph_starts_in_the_background(self):
        self.step()
        self.step()
        self.assertEqual(self.started, [self.root])
        self.step(now=1000.0 + search.REFRESH + 1)
        self.assertEqual(len(self.started), 2)

    def test_no_graph_outside_a_repository(self):
        subprocess.run(["rm", "-r", str(self.root / ".git")], check=True)
        self.step()
        self.assertEqual(self.started, [])

    def test_off(self):
        off = self.config(mode="off")
        self.assertEqual([self.step(cfg=off) for _ in range(6)], [None] * 6)
        self.assertEqual(self.state(), {})
        (self.root / ".frugly.json").unlink()  # nobody set this project up
        self.assertEqual([self.step() for _ in range(6)], [None] * 6)
        self.assertEqual((self.state(), self.started), ({}, []))

    def test_a_python_without_sqlite(self):
        import sys
        with mock.patch.dict(sys.modules, {"frugly.graph": None}):
            import frugly
            saved = frugly.__dict__.pop("graph")
            try:
                self.assertIn("subagent", [self.step() for _ in range(5)][-1])
            finally:
                frugly.graph = saved

    def test_odd_events_do_no_harm(self):
        for calls in (None, [], [None], [{}], [{"tool_name": "Read", "tool_input": None}], "x"):
            with self.subTest(calls=calls):
                self.assertIsNone(search.hook({"tool_calls": calls}, self.config()))

    def test_it_never_stops_the_agent(self):
        """Status 2, or a decision, would end the turn."""
        with mock.patch.object(search, "hook", side_effect=RuntimeError), \
                mock.patch("sys.stdin", mock.Mock(read=lambda: json.dumps({"cwd": str(self.root)}))), \
                mock.patch("sys.stderr"):
            self.assertEqual(cli.main(["hook", "search"]), 1)


class Evidence(Case):
    """What counts as a sign for the next place."""

    def notes(self, *calls):
        state = {}
        for tool, values, response in calls:
            search.note(state, {"cwd": str(self.root)}, self.root, tool, values, search.of_call(tool, values), response)
        return state

    def test_what_a_search_lists(self):
        for tool, values, response in (
                ("Grep", {"pattern": "x"}, "shop/a.py:12:def x\nshop/b.py-14-more"),
                ("Bash", {"command": "grep -rn x ."}, "./shop/a.py:12:def x\n./shop/b.py:14:x"),
                ("Bash", {"command": "rg -n x"}, f"{self.root}/shop/a.py:12:def x\n{self.root}/shop/b.py:14:x")):
            with self.subTest(values=values):
                self.assertEqual(self.notes((tool, values, response))["hits"],
                                 [["shop/a.py", 12, 1], ["shop/b.py", 14, 1]])
        one = self.notes(("Grep", {"pattern": "x", "path": f"{self.root}/shop/a.py"}, "12:def x\n30:x"))
        self.assertEqual(one["hits"], [["shop/a.py", 12, 1], ["shop/a.py", 30, 1]])

    def test_what_was_read(self):
        read = {"file_path": f"{self.root}/shop/a.py"}
        state = self.notes(("Read", read, "10\tdef loadOrder():\n11\t    return find_order"),
                           ("Bash", {"command": "sed -n 40,60p shop/a.py"}, "text"),
                           ("Bash", {"command": "cat shop/b.py"}, "one\ntwo"))
        self.assertEqual(state["ranges"], {"shop/a.py": [[10, 11], [40, 60]], "shop/b.py": [[1, 2]]})
        self.assertEqual(state["read"], ["loadOrder", "find_order"])

    def test_the_notes_stay_small(self):
        many = [("Read", {"file_path": f"{self.root}/f{i}.py"}, f"1\tname_{i} other_{i}" * 20) for i in range(900)]
        state = self.notes(*many, ("Grep", {"pattern": "x"}, "\n".join(f"a/{i}.py:1:x" for i in range(5000))))
        self.assertLess(len(json.dumps(state)), 40_000)

    def test_the_order(self):
        """A line that the search listed comes before a name that was only read."""
        self.put("shop/listed.py", "def listed_one():\n    return 1\n")
        self.put("shop/other.py", "def other_one():\n    return 1\n")
        self.put("tests/test_shop.py", "def test_listed_one():\n    listed_one()\n")
        code = graph.build(self.root)
        self.addCleanup(code.close)
        state = self.notes(
            ("Grep", {"pattern": "_one"}, "shop/listed.py:1:def listed_one():\nshop/listed.py:2:x\nshop/listed.py:2:y\n"
                                          "tests/test_shop.py:2:    listed_one()"),
            ("Read", {"file_path": f"{self.root}/shop/orders.py"}, "4\tdef create_order(total):\n5\t    other_one()"))
        found = [f"{p['path']}:{p['line']}" for p in search.places(code, state)]
        self.assertEqual(found[0], "shop/listed.py:1")
        self.assertIn("shop/other.py:1", found)
        self.assertNotIn("tests/test_shop.py:1", found[:2])

    def test_a_part_that_was_read_does_not_come_again(self):
        self.put("shop/big.py", "def first_part():\n    a = 1\n    return a\n\n\n"
                                 "def second_part():\n    return first_part()\n")
        code = graph.build(self.root)
        self.addCleanup(code.close)
        state = self.notes(("Read", {"file_path": f"{self.root}/shop/big.py"}, "1\tdef first_part():\n2\ta\n3\tb"),
                           ("Grep", {"pattern": "second_part"}, "shop/big.py:6:def second_part():"))
        found = [(p["path"], p["name"]) for p in search.places(code, state)]
        self.assertIn(("shop/big.py", "second_part"), found)
        self.assertNotIn(("shop/big.py", "first_part"), found)


MAP = """---
name: change-workflow
description: x
---
| Task | Skills | Look at first | Also update | Prove it with |
|---|---|---|---|---|
| Add a payment method | `api-changes` | `shop/orders.py:create_order` | `docs/pay.md` | `make test` |
| Change how money is shown | - | `shop/money.py` | - | `make unit` |
"""


class Way(Case):
    """The map or the graph: the size of the code decides first, then what the searches cost."""

    def setUp(self):
        super().setUp()
        self.put(".claude/skills/change-workflow/SKILL.md", MAP)

    def chosen(self, **values):
        cfg = self.config(**values)
        return search.way(cfg, search.load_limit(cfg), search._files(cfg), bool(search.the_map(cfg)))[0]

    def search_once(self, steps, **values):
        for _ in range(steps):
            self.step(**values)
        self.step("Edit", file_path="a")

    def test_the_size_decides_first(self):
        self.put("docs/a.md", "# Not code\n")
        self.assertEqual(search._files(self.config()), 3)
        self.assertEqual((self.chosen(), self.chosen(files=3), self.chosen(files=4)), ("map", "graph", "map"))
        self.assertEqual((self.chosen(mode="graph"), self.chosen(mode="map", files=1)), ("graph", "map"))

    def test_without_a_map_it_is_the_graph(self):
        for text in (MAP.replace("| Task", "| Other"), f"{MAP}<!-- frugly:unfilled -->"):
            self.put(".claude/skills/change-workflow/SKILL.md", text)
            self.assertEqual(self.chosen(), "graph")
        self.put(".claude/skills/my-map/SKILL.md", MAP)
        self.assertEqual(self.chosen(map="my-map"), "map")

    def test_a_small_project_gets_the_fitting_row(self):
        self.step("Grep", pattern="moneyShown")
        texts = [self.step() for _ in range(4)]
        texts.insert(0, None)
        self.assertEqual(texts[:4], [None] * 4)
        self.assertIn("`change-workflow` skill has the map", texts[4])
        self.assertIn("- Change how money is shown. Look at first: `shop/money.py`; Prove it with: `make unit`",
                      texts[4])
        self.assertNotIn("payment", texts[4])
        self.assertEqual(self.started, [])  # and no graph is built

    def message(self, prompt, **values):
        found = search.new_message({"session_id": "s", "prompt": prompt}, self.config(**values))
        return found and found["hookSpecificOutput"]["additionalContext"]

    def test_the_row_comes_with_the_message(self):
        text = self.message("Why is the money shown with a comma?")
        self.assertIn("- Change how money is shown. Look at first: `shop/money.py`", text)
        self.assertNotIn("payment", text)
        self.assertIsNone(self.message("and the money that is shown there?"))  # it has that row
        self.assertIsNone([self.step() for _ in range(5)][-1])
        search.forget({"session_id": "s"})  # a compaction took it away
        self.assertIsNotNone(self.message("the money is shown twice"))
        self.assertIn("payment", self.message("Add a payment method", files=1))  # with the graph too

    def test_a_message_that_fits_no_row_gets_nothing(self):
        for prompt in ("yes, do it", "make test fails", "/compact the money is shown",
                       "<task-notification>money shown</task-notification>", ""):
            with self.subTest(prompt=prompt):
                self.assertIsNone(self.message(prompt))
        self.assertIsNone(self.message("the money is shown twice", mode="off"))

    def test_it_says_nothing_when_the_map_is_open(self):
        for tool, values in (("Skill", {"skill": "change-workflow"}),
                             ("Read", {"file_path": f"{self.root}/.claude/skills/change-workflow/SKILL.md"})):
            with self.subTest(tool=tool):
                search.save_state("s-search", {})
                with mock.patch.object(self, "response", return_value=""):
                    self.step(tool, **values)
                search.new_message({"session_id": "s", "prompt": "and now?"}, self.config())
                texts = [self.step() for _ in range(15)]
                self.assertEqual([i for i, t in enumerate(texts, 1) if t], [15])
                self.assertIn("subagent", texts[14])

    def test_long_searches_change_it_to_the_graph(self):
        for _ in range(search.BATCH):
            self.assertEqual(self.chosen(), "map")
            self.search_once(8)
        self.assertEqual(self.chosen(), "graph")
        self.assertIn("map -> graph, 40 searches took 30", self.log()[-2])
        self.assertIn("the graph, because searches with the map alone", search.about(self.config())[0])
        self.assertEqual(self.chosen(mode="map"), "map")  # your own choice wins

    def test_short_searches_keep_the_map(self):
        for _ in range(search.BATCH + 5):
            self.search_once(3)
        self.assertEqual(self.chosen(), "map")
        self.assertEqual(len(search.load_limit(self.config())["costs"]), search.BATCH)

    def test_a_graph_that_saves_nothing_changes_it_to_the_map(self):
        cfg = self.config(files=1)
        for i in range(2 * search.BATCH):
            case = {"places": [1], "shown": i % 4 > 0, "steps": 9 if i % 4 else 1, "chars": 4000}
            search._learn(cfg, case, "graph", mapped=True)
        self.assertEqual(self.chosen(files=1), "map")
        self.assertEqual(search.load_limit(cfg)["bar"], 2 * search.BAR)  # it needs more to go back
        self.assertIn("graph -> map", self.log()[-1])

    def test_the_graph_names_the_map_too(self):
        graph.build(self.root).close()
        text = [self.step(cfg=self.config(files=1)) for _ in range(5)][-1]
        self.assertIn("- shop/money.py:1-2 show_money", text)
        self.assertIn("The map of the project: the `change-workflow` skill", text)

    def test_wrong_settings(self):
        for values in ({"mode": "on"}, {"map": "../x"}):
            with self.assertRaises(config.ConfigError):
                self.config(**values)


class Limit(Case):
    def cases(self, shown, kept):
        return {"start": 5, "limit": 5, "shown": shown, "kept": kept}

    def test_it_moves_only_for_a_clear_difference(self):
        low, high, any_ = [20_000, 30_000], [90_000, 100_000], [20_000, 90_000]
        for shown, kept, wanted in ((low * 30, high * 10, 4), (high * 30, low * 10, 7), (any_ * 30, any_ * 10, 5),
                                    (low * 15, high * 5, 5), (low * 40, [], 5), (low * 30, high * 9, 5)):
            with self.subTest(shown=shown[:2], kept=kept[:2]):
                self.assertEqual(search.decide(self.cases(shown, kept))["limit"], wanted)

    def test_it_collects_until_it_is_clear_and_then_starts_again(self):
        some = self.cases([20_000, 90_000] * 30, [20_000, 90_000] * 10)
        self.assertEqual(search.decide(some), some)
        full = search.decide(self.cases([20_000, 90_000] * 150, [20_000, 90_000] * 50))
        self.assertEqual((full["limit"], full["shown"], full["kept"]), (5, [], []))

    def test_chance_alone_rarely_moves_it(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "research"))
        import learner
        self.assertLess(sum(learner.share_of_moves(1.0, 300)), 0.05)
        earlier, later = learner.share_of_moves(0.6, 100)  # a saving of 40%
        self.assertGreater(earlier, 0.8)
        self.assertLess(later, 0.02)

    def test_it_stays_in_its_range(self):
        low = {**self.cases([1] * 60, [90_000] * 20), "limit": search.LOWEST}
        high = {**self.cases([90_000] * 60, [1] * 20), "limit": search.HIGHEST}
        self.assertEqual(search.decide(low)["limit"], search.LOWEST)
        self.assertEqual(search.decide(high)["limit"], search.HIGHEST)

    def test_it_is_kept_for_the_project(self):
        cfg = self.config()
        for i in range(2 * search.BATCH):
            search._learn(cfg, {"places": [1], "shown": i % 4 > 0, "steps": 1 if i % 4 else 9, "chars": 4000})
        self.assertEqual(search.load_limit(cfg)["limit"], 4)
        self.assertIn("limit 5 -> 4", self.log()[-1])
        self.assertIn("after 4 look-ups in a row (started at 5)", search.about(cfg)[1])
        self.assertEqual(search.load_limit(self.config(limit=8))["limit"], 8)  # a new start value counts
        self.assertEqual(search.load_limit(self.config(adapt=False))["limit"], 5)

    def test_a_broken_file_gives_the_start_value(self):
        for text in ("", "[]", '{"start": 5, "limit": 500, "shown": [], "kept": []}',
                     '{"start": 5, "limit": 6, "shown": ["x"], "kept": []}'):
            search._limit_file(self.root).write_text(text, encoding="utf-8")
            self.assertEqual(search.load_limit(self.config())["limit"], 5)

    def test_the_range_of_the_setting(self):
        for limit in (0, 2, 21):
            with self.assertRaises(config.ConfigError):
                self.config(limit=limit)

    def test_the_part_is_known(self):
        self.assertIn("search", findings.PARTS)


class GraphFirst(Case):
    def message(self, text="why is the total wrong?"):
        found = search.new_message({"session_id": "s", "prompt": text}, self.config(mode="first"))
        return found and found["hookSpecificOutput"]["additionalContext"]

    def test_it_says_so_once_until_a_compaction(self):
        self.assertIn("graph NAME` says where", self.message())
        self.assertEqual(self.started, [self.root])  # there is no graph yet
        self.assertIsNone(self.message())
        search.forget({"session_id": "s"})
        self.assertIn("frugly: this project has a knowledge graph", self.message())

    def test_it_says_nothing_with_auto(self):
        self.assertIsNone(search.new_message({"session_id": "s", "prompt": "why?"}, self.config()))

    def test_the_graph_answers_beside_the_first_search(self):
        graph.build(self.root).close()
        cfg = self.config(mode="first")
        self.assertIsNone(self.step(cfg=cfg))  # it reads a file that it knows already
        text = self.step("Grep", cfg, chance=0, pattern="show_money")  # never held back, there is nothing to compare
        self.assertIn("shop/money.py:1-2 show_money", text)
        search.new_message({"session_id": "s", "prompt": "next"}, cfg)
        self.assertEqual(search.load_limit(cfg)["shown"], [])

    def test_about(self):
        self.assertIn("ask it before it searches", "\n".join(search.about(self.config(mode="first"))))
        self.assertIn("only the commands answer", search.about(self.config(mode="off"))[0])


class Codex(Case):
    """Codex has no hook for a whole step, and its events have a `turn_id`."""

    def event(self, **more) -> dict:
        return {"session_id": "c", "turn_id": "t", "cwd": str(self.root), "transcript_path": None, **more}

    def test_the_commands_when_the_user_names_frugly(self):
        def say(prompt: str, **more) -> str:
            found = search.new_message(self.event(prompt=prompt, **more), config.load(self.root)) or {}
            return found.get("hookSpecificOutput", {}).get("additionalContext", "")
        self.assertNotIn("the user asks for frugly", say("Fix the total"))
        text = say("Use Frugly to find what calls create_order")
        for words in ("graph NAME`", "--affected NAME`", "note ", ".frugly/findings.md"):
            self.assertIn(words, text)
        self.assertNotIn("the user asks for frugly", say("use frugly again"))  # it is in the conversation
        self.put(".frugly.json", '{"search": {"mode": "off"}}')
        self.assertIn("the user asks for frugly", say("use frugly", session_id="d"))  # the user's word counts more

    def test_a_row_for_each_question(self):
        self.put(".frugly.json", "{}")
        with mock.patch.dict("os.environ", {"CLAUDE_PROJECT_DIR": str(self.root)}):
            for words in (["show_money"], ["--affected", "show_money"], []):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.main(["graph", *words]), 0)
        log = self.read(".frugly/findings.md")
        for text in ("asked: a name or words", "asked: what a change reaches", "asked: the map"):
            self.assertIn(text, log)
        self.assertNotIn("show_money", log)  # fixed words only, so the file is safe to share

    def test_not_in_claude_code(self):
        event = {"session_id": "e", "cwd": str(self.root), "prompt": "use frugly", "transcript_path": None}
        self.assertNotIn("the user asks for", json.dumps(search.new_message(event, config.load(self.root))))

    def test_a_hook_for_each_call(self):
        self.put(".frugly.json", '{"search": {"mode": "graph", "limit": 3, "adapt": false}}')
        graph.build(self.root).close()
        texts = [search.hook(self.event(hook_event_name="PostToolUse", tool_name="Bash", tool_response="",
                                        tool_input={"command": f"grep -rn {name} ."}), config.load(self.root))
                 for name in ("create_order", "show_money", "stamp_duty")]
        self.assertEqual(texts[:2], [None, None])
        self.assertEqual(texts[2]["hookSpecificOutput"]["hookEventName"], "PostToolUse")


class Guard(TempCase):
    def test_python_starts_only_where_it_is_set_up(self):
        """The hook runs after every step, so a project that does not use it must not wait for it."""
        import os

        from frugly import install
        command = install.hook_groups("echo {name}")["PostToolBatch"][0]["hooks"][0]["command"]

        def run():
            return subprocess.run(["sh", "-c", command], capture_output=True, text=True,
                                  env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)})
        self.assertEqual((run().returncode, run().stdout), (0, ""))
        self.put(".frugly.json", '{"presets": ["go"]}')
        self.assertEqual(run().stdout, "search\n")
        settings.change(self.root, "search.mode", ["off"])
        self.assertEqual((run().returncode, run().stdout), (0, ""))
        settings.change(self.root, "search.mode", ["map"])
        self.assertEqual(run().stdout, "search\n")
