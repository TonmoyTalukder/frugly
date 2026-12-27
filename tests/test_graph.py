"""The graph of the code: what it reads from each language, how it stays correct, and what it answers."""
import os
import sqlite3
import subprocess
import time
from unittest import mock

from helpers import TempCase

from frugly import answers, graph, structure


class Parse(TempCase):
    def names(self, language, text):
        return {(name, kind, line, last, parent) for name, kind, line, last, parent in graph.parse(text, language)[0]
                if kind != "value"}

    def test_each_language(self):
        for language, text, wanted in (
                ("python", "class Order:\n    def total(self):\n        return 1\n\n\ndef load():\n    pass\n",
                 {("Order", "class", 1, 3, ""), ("total", "func", 2, 3, "Order"), ("load", "func", 6, 7, "")}),
                ("go", "func (o *Order) Total() int {\n\treturn 1\n}\n\ntype Order struct {\n\tID int\n}\n",
                 {("Total", "func", 1, 3, "Order"), ("Order", "type", 5, 7, "")}),
                ("script", "export async function load(a) {\n  return a\n}\n\nexport class Cart {\n  add(item) {\n"
                           "    return item\n  }\n}\n",
                 {("load", "func", 1, 3, ""), ("Cart", "class", 5, 9, ""), ("add", "func", 6, 8, "Cart")}),
                ("php", "class Order\n{\n    public function total(): int\n    {\n        return 1;\n    }\n}\n",
                 {("Order", "class", 1, 7, ""), ("total", "func", 3, 6, "Order")}),
                ("rust", "pub struct Order {\n    id: u32,\n}\n\npub fn load() -> Order {\n    todo!()\n}\n",
                 {("Order", "struct", 1, 3, ""), ("load", "func", 5, 7, "")}),
                ("ruby", "class Order\n  def total\n    1\n  end\nend\n",
                 {("Order", "class", 1, 5, ""), ("total", "func", 2, 4, "Order")}),
                ("java", "public class Order {\n    public int total(int a) {\n        return a;\n    }\n}\n",
                 {("Order", "class", 1, 5, ""), ("total", "func", 2, 4, "Order")}),
                ("docs", "# Orders\ntext\n## Refunds\nmore\n# Next\n",
                 {("Orders", "section", 1, 4, ""), ("Refunds", "section", 3, 4, ""), ("Next", "section", 5, 5, "")})):
            with self.subTest(language=language):
                self.assertEqual(self.names(language, text), wanted)

    def test_a_document_uses_only_the_code_in_it(self):
        self.assertEqual(graph.parse("The order calls `loadOrder` here.\n", "docs")[1], {"loadOrder"})


class Imports(TempCase):
    def test_they_lead_to_a_file(self):
        paths = ["app/orders.py", "app/money.py", "app/sub/a.py", "web/src/cart/index.ts", "web/src/api.ts",
                 "web/src/page.vue", "pkg/store/a.go", "pkg/store/b.go", "app/Models/Order.php",
                 "src/org/shop/Order.java", "lib/util.c", "lib/util.h", "docs/a.md", "docs/b.md"]
        find = structure.finder(paths)
        for source, module, wanted in (
                ("app/orders.py", "app.money", ["app/money.py"]), ("app/sub/a.py", "..money", ["app/money.py"]),
                ("app/orders.py", ".money", ["app/money.py"]), ("app/orders.py", "os.path", []),
                ("web/src/page.vue", "./cart", ["web/src/cart/index.ts"]),
                ("web/src/page.vue", "@/src/api", ["web/src/api.ts"]), ("web/src/page.vue", "react", []),
                ("cmd/main.go", "example.com/shop/pkg/store", ["pkg/store/a.go", "pkg/store/b.go"]),
                ("cmd/main.go", "encoding/json", []), ("app/x.php", "App\\Models\\Order", ["app/Models/Order.php"]),
                ("src/org/shop/A.java", "org.shop.Order", ["src/org/shop/Order.java"]),
                ("docs/a.md", "b.md", ["docs/b.md"])):
            with self.subTest(module=module):
                self.assertEqual(find(source, module), wanted)


class Structure(TempCase):
    def test_areas(self):
        links = {(a, b): 1.0 for group in ((1, 2, 3, 4), (5, 6, 7, 8)) for a in group for b in group if a < b}
        found = structure.areas({**links, (4, 5): 0.1})
        self.assertEqual(len({found[n] for n in (1, 2, 3, 4)}), 1)
        self.assertEqual(len(set(found.values())), 2)
        self.assertEqual(structure.areas({}), {})

    def test_a_file_that_holds_everything_together_is_shared(self):
        paths = {n: f"web/pages/part{n % 6}/P{n}.jsx" for n in range(30)}
        paths |= {90: "web/ui/Button.jsx", 91: "web/Routes.jsx", 92: "web/pages/part0/Big.jsx"}
        links = {(n, 90) for n in range(25)} | {(91, n) for n in range(30)} | {(92, n) for n in range(0, 30, 6)}
        self.assertEqual(structure.shared(links, paths), {90, 91})
        self.assertEqual(structure.shared(links, {n: f"src/{n}.py" for n in paths}), set())  # one folder: no parts

    def test_shared_is_judged_by_the_layout_of_the_project(self):
        # the routes are deep in one folder, but a good part of the code; the shop is one feature, a tenth of it
        paths = {n: f"src/app/api/thing{n}/route.ts" for n in range(40)}
        paths |= {n: f"src/shop/part{n % 6}/{n}.ts" for n in range(100, 120)}
        paths |= {n: f"src/types/{n}.ts" for n in range(300, 440)}
        paths |= {200: "src/lib/proxy.ts", 201: "src/shop/helper.ts", 202: "src/types/all.ts"}
        links = {(n, 200) for n in range(40)} | {(n, 201) for n in range(100, 120)}
        links |= {(n, 202) for n in range(300, 440)}
        self.assertEqual(structure.shared(links, paths), {200})

    def test_files_that_use_only_shared_files_make_areas_by_folder(self):
        paths = {n: f"src/api/{'orders' if n < 12 else 'users'}/part{n}/route.ts" for n in range(24)} | {24: "src/x.ts"}
        found = {}
        structure.settle(found, set(paths), paths)
        self.assertEqual([len({found[n] for n in part}) for part in (range(12), range(12, 24), range(24))], [1, 1, 2])
        self.assertNotIn(24, found)

    def test_a_topic_is_found_in_many_spellings(self):
        leave = ["src/hooks/useLeaveRequests.ts", "src/types/leave-request.ts", "src/features/leave-requests/List.tsx",
                 "src/app/api/leave_requests/route.ts"]
        other = [f"src/{part}/{name}.ts" for part in ("hooks", "types", "features")
                 for name in ("orders", "users", "bills")]
        topics = structure.Topics(leave + other)
        self.assertEqual(topics.name(leave), "leave requests")
        self.assertEqual(topics.name([*leave, "src/hooks/orders.ts", "src/types/orders.ts", "src/features/orders.ts"]),
                         "leave requests + orders")
        self.assertEqual(topics.name(other), "")  # `src` and `hooks` are no topic

    def test_a_large_group_without_a_topic_is_split(self):
        names = ("orders", "users", "bills", "rooms")
        paths = {i * 20 + n: f"src/{name}/part{n}/{name}{n}.ts" for i, name in enumerate(names) for n in range(20)}
        links = {(i * 20 + n, i * 20 + m): 1.0 for i in range(4) for n in range(20) for m in range(n)}
        links |= {(n, n + 20): 1.0 for n in range(60)}
        topics = structure.Topics(list(paths.values()))
        found = structure.split(dict.fromkeys(paths, 0), links, paths, topics)
        self.assertEqual([len({found[i * 20 + n] for n in range(20)}) for i in range(4)] + [len(set(found.values()))],
                         [1, 1, 1, 1, 4])
        one = dict.fromkeys(range(20), 0)
        self.assertEqual(structure.split(one, links, paths, topics, large=10), one)

    def test_a_file_without_an_area_goes_to_its_folder(self):
        paths = {**{n: f"web/shop/{n}.js" for n in range(5)}, 5: "web/shop/five.js", 6: "web/shop/six.js",
                 7: "web/shop/deep/seven.js", 8: "main.js", 9: "web/other/nine.js"}
        found = {**dict.fromkeys(range(5), 1), 6: 2}
        structure.settle(found, {5, 7, 8, 9}, paths)
        self.assertEqual({n: found.get(n) for n in (5, 6, 7, 8, 9)}, {5: 1, 6: 1, 7: 1, 8: None, 9: None})

    def test_cycles(self):
        self.assertEqual(structure.cycles({("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("e", "e")}),
                         [["a", "b", "c"]])


SHOP = {
    "shop/orders.py": "from shop.money import show_money\n\n\nclass Orders:\n    def create_order(self, total):\n"
                      "        return show_money(total)\n",
    "shop/money.py": "def show_money(cents):\n    return format_cents(cents)\n\n\ndef format_cents(cents):\n"
                     "    return str(cents)\n",
    "shop/api.py": "from shop.orders import Orders\n\n\ndef post_order(request):\n"
                   "    # Orders is used here\n    return Orders().create_order(request)\n",
    "tests/test_money.py": "from shop.money import show_money\n\n\ndef test_show():\n    assert show_money(1)\n",
}


class Project(TempCase):
    def setUp(self):
        super().setUp()
        (self.root / ".git").rmdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        for rel, text in SHOP.items():
            self.put(rel, text)

    def build(self):
        code = graph.build(self.root)
        self.addCleanup(code.close)
        return code

    def text(self, lines):
        return "\n".join(lines)


class Sandbox(Project):
    """Codex runs a command where it can write only inside the project, or nowhere."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.put("shop/money.py", SHOP["shop/money.py"]))})
        self.no_cache = patch  # a file, so nothing can be below it

    def test_the_graph_goes_into_the_project(self):
        with self.no_cache:
            code = self.build()
            self.assertEqual(code.path.parent, self.root / ".frugly")
            self.assertEqual(len(code.defs("show_money")), 1)
            self.assertEqual(self.build().update(), 0)  # it is still there
            with graph.existing(self.root).db as db:
                self.assertTrue(db.execute("SELECT 1 FROM defs").fetchone())
        status = subprocess.run(["git", "-C", str(self.root), "status", "--short"], capture_output=True, text=True)
        self.assertNotIn(".frugly", status.stdout)

    def test_the_graph_stays_in_memory(self):
        self.put(".frugly", "a file")
        with self.no_cache:
            code = self.build()
            self.assertEqual(code.path, graph.MEMORY)
            self.assertEqual(len(code.defs("show_money")), 1)
        self.assertFalse((self.root / ":memory:").exists())

    def test_never_through_a_link(self):
        (self.dir / "elsewhere").mkdir()
        (self.root / ".frugly").symlink_to(self.dir / "elsewhere")
        with self.no_cache:
            self.assertEqual(self.build().path, graph.MEMORY)
        self.assertEqual(list((self.dir / "elsewhere").iterdir()), [])

    def test_it_starts_from_the_graph_that_it_can_read(self):
        self.build().close()
        home = graph.path_for(self.root)
        copy = graph.Graph(self.root, graph.MEMORY, copy=home)
        self.addCleanup(copy.close)
        self.assertTrue(copy.ready())
        self.assertEqual(copy.update(), 0)  # nothing is read again


class Store(Project):
    def test_only_what_changed_is_read_again(self):
        code = self.build()
        self.assertEqual(code.update(), 0)
        self.put("shop/money.py", "\n\n" + SHOP["shop/money.py"])
        self.assertEqual(code.update(), 1)
        self.assertEqual(code.defs("show_money")[0]["line"], 3)
        (self.root / "shop/api.py").unlink()
        self.assertEqual(code.update(), 1)
        self.assertEqual(code.defs("post_order"), [])

    def test_an_answer_never_shows_a_place_that_moved(self):
        code = self.build()
        self.put("shop/money.py", "# one more line\n" + SHOP["shop/money.py"])
        self.assertEqual(code.defs("show_money")[0]["line"], 2)

    def test_what_git_ignores_stays_out(self):
        self.put(".gitignore", "secret/\n")
        self.put("secret/keys.py", "def hidden_key():\n    pass\n")
        self.put("node_modules/a/index.js", "function hiddenModule() {\n}\n")
        self.put("shop/made.py", "# Code generated by x. DO NOT EDIT.\ndef made_function():\n    pass\n")
        code = self.build()
        for name in ("hidden_key", "hiddenModule", "made_function"):
            self.assertEqual(code.defs(name), [], name)

    def test_a_link_is_not_followed(self):
        outside = self.dir / "outside.py"
        outside.write_text("def outside_name():\n    pass\n", encoding="utf-8")
        (self.root / "shop/link.py").symlink_to(outside)
        self.assertEqual(self.build().defs("outside_name"), [])

    def test_the_file_holds_no_source_text_and_is_private(self):
        self.put("shop/money.py", SHOP["shop/money.py"] + "KEY = 'very secret text'\n")
        code = self.build()
        code.close()
        path = graph.path_for(self.root)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertNotIn(b"very secret text", path.read_bytes())

    def test_a_graph_of_another_version_is_built_again(self):
        code = self.build()
        code.set_meta("version", "0")
        code.db.commit()
        self.assertIsNone(graph.existing(self.root))
        self.assertTrue(self.build().defs("show_money"))

    def test_a_broken_file_is_no_graph(self):
        graph.path_for(self.root).write_bytes(b"this is not a database at all" * 100)
        self.assertIsNone(graph.existing(self.root))

    def test_a_hook_reads_while_the_background_writes(self):
        self.build()
        writer = sqlite3.connect(graph.path_for(self.root))
        self.addCleanup(writer.close)
        writer.execute("DELETE FROM defs")  # not committed
        reader = graph.existing(self.root)
        self.addCleanup(reader.close)
        self.assertTrue(reader.defs("show_money"))

    def test_unused_graphs_are_removed(self):
        self.build().close()
        path = graph.path_for(self.root)
        graph.clean()
        self.assertTrue(path.exists())
        graph.clean(time.time() + (graph.KEEP_DAYS + 1) * 86400)
        self.assertFalse(path.exists())

    def test_without_git(self):
        with mock.patch.object(graph.subprocess, "run", side_effect=OSError):
            self.assertEqual(sorted(graph.source_files(self.root)), sorted(SHOP))

    def test_the_background_build(self):
        self.put("json.py", "raise SystemExit('a module of the project was imported')\n")
        started, real = [], subprocess.Popen
        with mock.patch.object(graph.subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k))):
            graph.start(self.root)
        self.addCleanup(started[0].wait, 30)  # it still writes when the graph is ready, and the folder goes after this
        for _ in range(100):
            code = graph.existing(self.root)
            if code:
                break
            time.sleep(0.1)
        self.assertIsNotNone(code, "the background build made no graph")
        self.addCleanup(code.close)
        self.assertTrue(code.defs("show_money"))

    def test_a_reader_leaves_a_half_made_graph_alone(self):
        path = graph.path_for(self.root)
        other = sqlite3.connect(path)
        self.addCleanup(other.close)
        other.execute("CREATE TABLE files (path TEXT)")  # another process has just started
        other.execute("INSERT INTO files VALUES ('a.py')")
        other.commit()
        self.assertIsNone(graph.existing(self.root))
        self.assertEqual(other.execute("SELECT path FROM files").fetchall(), [("a.py",)])

    def test_a_locked_graph_is_not_a_new_one(self):
        self.build().close()
        path = graph.path_for(self.root)
        other = sqlite3.connect(path)
        self.addCleanup(other.close)
        other.execute("PRAGMA journal_mode=DELETE")
        other.execute("BEGIN EXCLUSIVE")
        with self.assertRaises(sqlite3.OperationalError):
            graph.Graph(self.root, path, wait=0)
        self.assertIsNone(graph.existing(self.root, wait=0))
        other.rollback()
        code = graph.existing(self.root)
        self.addCleanup(code.close)
        self.assertTrue(code.defs("show_money"))


class Answers(Project):
    def test_one_name(self):
        text = self.text(answers.answer(self.build(), ["show_money"]))
        self.assertIn("show_money (func)  shop/money.py:1-2", text)
        self.assertIn("shop/orders.py:6 (Orders.create_order)", text)
        self.assertIn("calls: format_cents shop/money.py:5-6", text)
        self.assertNotIn("orders.py:1", text)  # the import is no use

    def test_a_name_with_its_class(self):
        self.put("shop/bills.py", "class Bills:\n    def create_order(self):\n        pass\n")
        code = self.build()
        self.assertEqual([r["path"] for r in code.defs("Bills.create_order")], ["shop/bills.py"])
        self.assertEqual(len(code.defs("create_order")), 2)

    def test_words(self):
        self.assertIn("shop/money.py: format_cents 5-6",
                      self.text(answers.answer(self.build(), ["how are cents formatted"])))
        self.assertIn("nothing found", self.text(answers.answer(self.build(), ["zebra"])))

    def test_the_way_between_two(self):
        text = self.text(answers.path_between(self.build(), "post_order", "format_cents"))
        self.assertEqual([line.split()[0] for line in text.splitlines()],
                         ["post_order", "Orders.create_order", "show_money", "format_cents"])
        self.assertIn("not found: nothing_here",
                      self.text(answers.path_between(self.build(), "nothing_here", "post_order")))

    def test_what_a_change_reaches(self):
        text = self.text(answers.affected(self.build(), "format_cents", 3))
        self.assertIn("step 1: 1 in the code, 0 in tests\n  shop/money.py: show_money 1-2", text)
        self.assertIn("step 2: 1 in the code, 1 in tests\n  shop/orders.py: Orders.create_order 5-6\n"
                      "  tests: tests/test_money.py", text)
        self.assertIn("step 3: 1 in the code, 0 in tests\n  shop/api.py: post_order 4-6", text)

    def test_the_map(self):
        self.put("shop/money.py", "from shop.api import post_order\n" + SHOP["shop/money.py"])
        text = self.text(answers.overview(self.build()))
        self.assertIn("4 files", text)
        self.assertIn("circles of imports: 1\n  shop/api.py, shop/money.py, shop/orders.py", text)
        self.assertIn("most used: ", text)


class Command(Project):
    def run_cli(self, *args):
        env = {**os.environ, "PYTHONPATH": os.path.dirname(os.path.dirname(graph.__file__))}
        import sys
        return subprocess.run([sys.executable, "-m", "frugly", "graph", *args], cwd=self.root, env=env,
                              capture_output=True, text=True)

    def test_it(self):
        first = self.run_cli("show_money")
        self.assertIn("shop/money.py:1-2", first.stdout)
        self.assertIn("This happens once", first.stderr)
        self.assertEqual(self.run_cli("show_money").stderr, "")
        self.assertIn("search: the graph, because this project has no map yet", self.run_cli().stdout)
        self.assertIn("create_order", self.run_cli("--affected", "show_money", "--depth", "1").stdout)
        self.assertIn("format_cents", self.run_cli("--path", "post_order", "format_cents").stdout)
        self.assertEqual(self.run_cli("--remove").stdout, "removed\n")
        self.assertIn("there is no graph", self.run_cli("--remove").stdout)

    def test_outside_a_project_it_reads_nothing(self):
        subprocess.run(["rm", "-r", str(self.root / ".git")], check=True)
        run = self.run_cli("show_money")
        self.assertEqual((run.returncode, run.stdout), (2, ""))
        self.assertIn("is no project", run.stderr)
