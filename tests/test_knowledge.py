"""The named links of the graph, the parsers that someone can fetch, and the picture."""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from unittest import mock, skipUnless

from helpers import REPO, TempCase
from many_languages import PROJECTS

from frugly import answers, documents, graph, impact, knowledge, picture, syntax

HERE = syntax.home() if syntax.mark() != "patterns" else None  # before the tests change the cache folder

SHOP = {
    "shop/money.py": "def round_cents(value):\n    # WHY: the bank refuses half cents\n    return round(value)\n",
    "shop/base.py": "class Base:\n    def guard(self):\n        return 1\n",
    "shop/orders.py": (
        "from .base import Base\nfrom .money import round_cents\n\n\nclass Orders(Base):\n"
        "    def create(self, item):\n        self.check(item)\n        return round_cents(item)\n\n"
        "    def check(self, item):\n        self.guard()\n        return item\n"),
    "shop/other.py": "class Other:\n    def check(self):\n        return 2\n",
    "docs/orders.md": "# Orders\n\nEvery sum goes through `round_cents` in `shop/money.py`.\n",
    "web/Page.tsx": "import { Cart } from './Cart'\nexport function Page() {\n  return <Cart />\n}\n",
    "web/Cart.tsx": "export function Cart() {\n  return null\n}\n",
}


class Ports(TempCase):
    """What a file takes from others by name, under another name, or without a call."""

    def build(self, **files):
        for rel, text in files.items():
            self.put(rel if "." in rel else rel.replace("__", "/").replace("_x", ".ts"), text)
        code = graph.build(self.root)
        self.addCleanup(code.close)
        return code

    def step(self, code, name):
        text = "\n".join(answers.affected(code, name, 1))
        return text, {p for p in re.findall(r"[\w/.]+\.(?:tsx?|py)", text.partition("step 1")[2])}

    def shop(self):
        return self.build(
            lib__limits_x="export const LIMITS = { big: 3 };\nexport const useStore = make(() => 1);\n",
            lib__other_x="export const LIMITS = { small: 1 };\n",
            lib__index_x="export { LIMITS as Bounds } from './limits';\nexport * from './card';\n",
            lib__card_x="function Card() {\n  return 1;\n}\nexport default memo(Card);\nexport function pay() {\n  return 2;\n}\n",
            app__a_x="import {\n  LIMITS, // the bank says so\n} from '../lib/limits';\nexport function a() {\n  return LIMITS.big;\n}\n",
            app__b_x="import { Bounds } from '../lib';\nexport const top = Bounds.big;\n",
            app__c_x="import { LIMITS } from '../lib/other';\nexport const c = LIMITS.small;\n",
            app__d_x="import Tile from '../lib/card';\nimport { pay as give } from '../lib';\n"
                     "export function d() {\n  return Tile() + give();\n}\nexport const plan = { run: give };\n",
            app__e_x="const Late = lazy(() => import('../lib/card'));\nexport function e() {\n  return Late;\n}\n",
            app__f_x="// LIMITS is a word here\nimport { a } from './a';\nexport const f = a;\nconst text = 'LIMITS';\n")

    def test_a_constant_is_followed_to_every_file_that_imports_it(self):
        text, files = self.step(self.shop(), "lib/limits.ts:LIMITS")
        self.assertEqual(files, {"app/a.ts", "app/b.ts", "lib/index.ts"}, text)
        self.assertIn("app/b.ts: line 2, in no function", text)
        self.assertIn("app/a.ts: a 4-6", text)

    def test_a_name_that_each_file_chooses_and_a_page_that_loads_later(self):
        text, files = self.step(self.shop(), "Card")
        self.assertEqual(files - {"lib/card.ts"}, {"app/d.ts", "app/e.ts"}, text)

    def test_a_renamed_function_is_linked(self):
        code = self.shop()
        text, files = self.step(code, "pay")
        self.assertEqual(files, {"app/d.ts"}, text)
        self.assertIn(("d", "calls"), {(e["name"], e["link"]) for e in code.edges(code.defs("pay")[0])})
        self.assertIn(("d", "calls"), {(e["name"], e["link"]) for e in code.edges(code.defs("Card")[0])})

    def test_a_name_from_a_library_is_not_the_one_of_the_project(self):
        code = self.build(lib__theme_x="export function useTheme() {\n  return 1;\n}\n",
                          app__a_x="import { useTheme } from 'next-themes';\nexport function a() {\n  return useTheme();\n}\n",
                          app__b_x="import { useTheme } from '@shop/lib';\nexport function b() {\n  return useTheme();\n}\n")
        self.assertEqual([(e["name"], e["sure"]) for e in code.edges(code.defs("useTheme")[0])], [("b", False)])

    def test_the_same_word_for_another_thing_is_left_out(self):
        code = self.build(
            lib__state_x="export const billStatus = ['paid'];\nexport const other = 1;\n",
            app__a_x="import { billStatus } from '../lib/state';\nexport function a() {\n  return billStatus;\n}\n",
            app__b_x="import { other } from '../lib/state';\nexport function b() {\n  const billStatus = other;\n  return billStatus;\n}\n",
            app__c_x="export const billStatus = 3;\nexport function c() {\n  return billStatus;\n}\n",
            app__d_x="export async function d() {\n  return (await import('../lib/state')).billStatus;\n}\n",
            app__e_x="import * as state from '../lib/state';\nexport function e() {\n  return state.billStatus;\n}\n")
        text, files = self.step(code, "lib/state.ts:billStatus")
        self.assertEqual(files, {"app/a.ts", "app/d.ts", "app/e.ts"}, text)

    def test_named_but_not_called_is_said(self):
        text, files = self.step(self.shop(), "a")
        self.assertIn("app/f.ts", files)
        self.assertIn("step 1, not by calls alone", text)

    def test_python(self):
        code = self.build(**{
            "shop/__init__.py": "from .money import RATE\n", "shop/money.py": "RATE = 3\nLOW = 1\n",
            "one.py": "from shop.money import RATE as rate\n\n\ndef one():\n    return rate\n",
            "two.py": "from shop import RATE\n\nBOTH = RATE + 1\n", "three.py": "import os\n\nRATE = os.sep\n"})
        text, files = self.step(code, "shop/money.py:RATE")
        self.assertEqual(files, {"one.py", "two.py", "shop/__init__.py"}, text)

    def test_tests_with_their_own_version_are_named(self):
        code = self.build(lib__pay_x="export function payOut() {\n  return 2;\n}\n",
                          app__a_x="import { payOut } from '../lib/pay';\nexport function a() {\n  return payOut();\n}\n",
                          app__a_test_x="import { a } from './a';\nvi.mock('../lib/pay', () => ({ payOut: vi.fn() }));\ntest('x', () => a());\n")
        self.assertIn("tests with their own version of it: app/a_test.ts", "\n".join(answers.affected(code, "payOut", 1)))


@skipUnless(HERE, "the parsers are not here: frugly graph --parser")
class PortsWithTheParser(Ports):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(syntax, "home", return_value=HERE)
        patch.start()
        self.addCleanup(patch.stop)


class Links(TempCase):
    def setUp(self):
        super().setUp()
        for rel, text in SHOP.items():
            self.put(rel, text)

    def build(self):
        code = graph.build(self.root)
        self.addCleanup(code.close)
        return code

    def links(self, code):
        def name(number):
            node = code.node(number)
            return graph._full(node["name"], node["parent"]) or node["path"]
        return {(name(a), kind, name(b)) 
                for a, b, kind in code.db.execute("SELECT a, b, kind FROM edges WHERE kind != 'imports'")}

    WANTED = frozenset({
        ("Orders", "inherits", "Base"), ("Orders.create", "calls", "Orders.check"), ("Orders.create", "calls", "round_cents"),
        ("Orders.check", "calls", "Base.guard"), ("Orders", "mentions", "round_cents"),
        ("Orders", "mentions", "shop/money.py"), ("Page", "renders", "Cart")})

    def test_with_patterns(self):
        self.assertEqual(self.links(self.build()), self.WANTED)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_with_the_parser(self):
        with mock.patch.object(syntax, "home", return_value=HERE):
            self.assertEqual(self.links(self.build()), self.WANTED)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_parser_that_came_later_reads_all_files_again(self):
        self.put("shop/use.py", "from .orders import Orders\n\n\ndef run():\n    shop = Orders()\n    shop.check(1)\n")
        self.build()
        with mock.patch.object(syntax, "home", return_value=HERE):
            links = self.links(self.build())
        self.assertIn(("run", "calls", "Orders.check"), links)  # the type of `shop` says which `check`

    def test_the_answer_names_the_links(self):
        text = "\n".join(answers.explain(self.build(), "round_cents"))
        self.assertIn("called by 1: shop/orders.py:8 (Orders.create)", text)
        self.assertIn("note shop/money.py:2 WHY: the bank refuses half cents", text)
        self.assertIn("described in: docs/orders.md:3 (Orders)", text)

    def test_a_method_with_the_same_name_is_not_mixed_up(self):
        lines = answers.explain(self.build(), "Other.check")
        self.assertNotIn("shop/orders.py:7", "\n".join(lines))

    def test_a_change_reaches_the_callers(self):
        text = "\n".join(answers.affected(self.build(), "round_cents"))
        self.assertIn("Orders.create", text)

    def test_the_file_still_holds_no_source_text(self):
        code = self.build()
        code.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.assertNotIn(b"half cents", code.path.read_bytes())

    def test_links_of_a_changed_file_go_away_at_once(self):
        code = self.build()
        self.put("shop/orders.py", "def nothing():\n    return 0\n")
        self.assertTrue(code.fresh(["shop/orders.py"]))
        self.assertEqual(code.edges(code.defs("round_cents")[0])[0]["link"], "mentions")

    def test_an_added_document_is_in_the_graph(self):
        self.put("docs/spec.png", "x")
        documents.add(self.root, "docs/spec.png", "The sum uses round_cents before the order is stored.")
        found = [e for e in self.build().edges(self.build().defs("round_cents")[0]) if e["kind"] == "page"]
        self.assertEqual([e["path"] for e in found], ["docs/spec.png"])


class SameName(TempCase):
    """Several things with one name, as in real projects."""
    def setUp(self):
        super().setUp()
        self.put("lib/store.ts", "interface Api {\n  remove(key: string): void\n}\n\nclass Real implements Api {\n"
                 "  remove(key: string) {\n    localStorage.removeItem(key)\n  }\n}\n\n"
                 "const none: Api = {\n  remove() {\n    return\n  },\n}\n\nexport const store: Api = ok ? new Real() : none\n")
        self.put("lib/a.ts", "export function remove(row: number) {\n  return row\n}\n")
        for i in range(15):
            self.put(f"app/page{i}.ts", f"import {{ store }} from '../lib/store'\n\nexport function leave{i}() {{\n"
                                        "  store.remove('user')\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            self.code = graph.build(self.root)
        self.addCleanup(self.code.close)
        guard = mock.patch.object(syntax, "home", return_value=HERE)
        guard.start()
        self.addCleanup(guard.stop)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_the_used_one_is_first_and_its_list_is_complete(self):
        first, users = answers.explain(self.code, "remove")[:2]
        self.assertEqual(first, "Api.remove (func)  lib/store.ts:2")
        self.assertIn("called by 15: ", users)
        self.assertNotIn("more", users)
        self.assertEqual(users.count("app/page"), 15)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_the_class_shows_the_calls_to_its_interface(self):
        text = "\n".join(answers.explain(self.code, "Real.remove"))
        self.assertIn("as Api.remove, called by 15: ", text)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_name_can_hold_its_file(self):
        self.assertEqual(answers.explain(self.code, "lib/a.ts:remove")[0], "remove (func)  lib/a.ts:1-3")
        self.assertEqual([r["path"] for r in self.code.defs("a.ts:remove")], ["lib/a.ts"])
        self.assertEqual(answers.explain(self.code, "lib/b.ts:remove"), [])
        self.assertIn("lib/a.ts:1-3", "\n".join(answers.answer(self.code, ["lib/a.ts:remove"])))

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_change_follows_one_of_them_and_says_so(self):
        text = "\n".join(answers.affected(self.code, "remove"))
        self.assertIn("not this one: ", text)
        self.assertIn("step 1: 15 in the code", text)
        self.assertNotIn("app/page", "\n".join(answers.affected(self.code, "lib/a.ts:remove")))


class Check(TempCase):
    """What a text search finds beside the links."""

    def ask(self, name, how=answers.explain):
        code = graph.build(self.root)
        self.addCleanup(code.close)
        return "\n".join(how(code, name))

    def test_agreement_is_said(self):
        self.put("money.py", "def round_cents(value):\n    return value\n")
        self.put("shop.py", "from money import round_cents\n\n\ndef pay():\n    return round_cents(3)\n")
        self.assertIn("called by 1: shop.py:5 (pay)\n  text search: finds no other place", self.ask("round_cents"))

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_change_also_follows_who_only_names_it(self):
        self.put("money.py", "def round_cents(value):\n    return value\n")
        self.put("shop.py", "from money import round_cents\n\n\ndef pay():\n    return round_cents(3)\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            self.assertIn("text search: finds no other place\nstep 1: 1", self.ask("round_cents", answers.affected))
            self.put("list.py", "from money import round_cents\n\n\ndef hand_on():\n    return round_cents\n")
            text = self.ask("round_cents", answers.affected)
            self.assertRegex(text, r"step 1, not by calls alone .*: 1 in the code, 0 in tests\n  list.py: hand_on 4-5")

    def test_a_call_without_a_link_is_shown(self):
        self.put("store.py", "class Store:\n    def save_all(self):\n        return 1\n\n\n"
                             "class Cache:\n    def save_all(self):\n        return 2\n")
        self.put("job.py", "import store\n\n\ndef run(x):\n    x.save_all()\n\n\n"
                           "def hand_on(x):\n    return x.save_all\n")
        text = self.ask("save_all")
        self.assertIn("used by: no certain link", text)
        self.assertIn("without a link. Look at them: job.py:5 (run)", text)
        self.assertIn("named without a call in 1 places: job.py:9 (hand_on)", text)

    def test_nothing_is_said_once(self):
        self.put("a.py", "def alone_here():\n    return 1\n\n\n# alone_here() is old\n")
        self.assertIn("used by: nothing found, also not by a text search", self.ask("alone_here"))

    def test_an_import_says_which_one_is_meant(self):
        self.put("web/lib/utils.ts", "export function classes(a: string) {\n  return a\n}\n")
        self.put("web/Button.tsx", "function classes(a: string) {\n  return a\n}\nexport function Button() {\n"
                                   "  return classes('x')\n}\n")
        self.put("web/Page.tsx", "import { Button } from './Button'\nimport { classes } from './lib/utils'\n"
                                 "export function Page() {\n  classes('y')\n  return <Button />\n}\n")
        self.assertIn("called by 1: web/Page.tsx:4 (Page)", self.ask("web/lib/utils.ts:classes"))
        self.assertIn("called by 1: web/Button.tsx:5 (Button)", self.ask("web/Button.tsx:classes"))

    def test_a_module_of_a_package(self):
        self.put("shop/__init__.py", "")
        self.put("shop/orders.py", "def create():\n    return 1\n")
        self.put("tests/test_orders.py", "from shop import orders\n\n\ndef test_it():\n    orders.create()\n")
        self.assertIn("called by 1: tests/test_orders.py:5", self.ask("create"))


class Diff(TempCase):
    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *args], cwd=self.root, check=True,
                       capture_output=True)

    def setUp(self):
        super().setUp()
        self.git("init", "-b", "main")
        self.put("shop/money.py", "RATE = 2\n\n\ndef round_cents(value):\n    return round(value)\n\n\n"
                                  "def old_way(value):\n    return value\n\n\ndef quiet(value):\n    return value\n")
        self.put("shop/orders.py", "from .money import old_way, round_cents\n\n\ndef total(items):\n"
                                   "    return round_cents(sum(items))\n\n\ndef other(value):\n    return old_way(value)\n")
        self.put("shop/gone.py", "def gone_soon():\n    return 1\n")
        self.put("shop/api.py", "from .orders import total\n\n\ndef show():\n    return total([1])\n")
        self.put("tests/test_api.py", "from shop.api import show\n\n\ndef test_show():\n    assert show()\n")
        self.git("add", ".")
        self.git("commit", "-m", "one")

    def report(self, *args, depth=2):
        code = graph.build(self.root)
        self.addCleanup(code.close)
        return "\n".join(impact.report(code, *args, depth=depth))

    def test_nothing_changed(self):
        self.assertIn("nothing changed since main", self.report())

    def test_a_branch_with_work_that_is_not_committed(self):
        self.git("checkout", "-b", "work")
        path = self.root / "shop/money.py"
        path.write_text(path.read_text().replace("round(value)", "round(value, 2)"))
        self.git("commit", "-am", "two")
        text = path.read_text().replace("def old_way(value):\n    return value\n\n\n", "")
        path.write_text(text.replace("def quiet(value):\n    return value", "def quiet(value):\n    return value + 1"))
        self.put("shop/fresh.py", "def brand_new():\n    return 1\n")
        self.put("notes.txt", "x\n")
        (self.root / "shop/gone.py").unlink()
        text = self.report(depth=3)
        self.assertIn("compared with main", text)
        self.assertIn("shop/money.py: round_cents 4-5, quiet 8-9", text)
        self.assertIn("brand_new 1-2 (new)", text)
        self.assertIn("deleted: shop/gone.py", text)
        self.assertIn("not code, so not followed: notes.txt", text)
        self.assertIn("old_way (was in shop/money.py): shop/orders.py:9 (other)", text)
        self.assertIn("step 2: 1 in the code, 0 in tests\n    shop/api.py: show 4-5", text)
        self.assertIn("tests that reach them: tests/test_api.py", text)
        self.assertRegex(text, r"no test found .*: quiet shop/money.py:8-9, brand_new shop/fresh.py:1-2$")

    def test_a_changed_caller_carries_its_test(self):
        for rel, old, new in (("shop/orders.py", "sum(items)", "sum(items, 0)"), ("shop/api.py", "[1]", "[1, 2]")):
            path = self.root / rel
            path.write_text(path.read_text().replace(old, new))
        self.assertNotIn("no test found", self.report())

    def test_a_base_that_is_not_there(self):
        with self.assertRaisesRegex(impact.NoBase, "no commit 'x'"):
            self.report("x")
        with self.assertRaises(impact.NoBase):
            self.report("--output=x")


class Inner(TempCase):
    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_change_reaches_the_component_around_an_inner_function(self):
        self.put("money.ts", "export function toCents(v: number) {\n  return v * 100\n}\n")
        self.put("Card.tsx", "import { toCents } from './money'\n\nexport function Card() {\n  const row = () => toCents(1)\n"
                             "  return <b>{row()}</b>\n}\n")
        self.put("Page.tsx", "import { Card } from './Card'\n\nexport function Page() {\n  return <Card />\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            text = "\n".join(answers.affected(code, "toCents"))
        self.assertIn("Card.tsx: Card.row 4-4, Card 3-6", text)
        self.assertIn("Page.tsx: Page 3-5", text)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_call_that_stands_in_no_function(self):
        self.put("proxy.ts", "export function makeHandler(name: string) {\n  return name\n}\n")
        self.put("orders/route.ts", "import {\n  makeHandler,\n} from '../proxy'\n\nconst update = makeHandler('orders')\n\n"
                                    "export function PATCH() {\n  return update\n}\n")
        self.put("tests/proxy.test.ts", "import { makeHandler } from '../proxy'\n\nconst made = makeHandler('x')\n")
        self.put("notes.md", "# Notes\n\n`makeHandler('orders')` makes a handler.\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            text = "\n".join(answers.affected(code, "makeHandler"))
        self.assertIn("step 1: 1 in the code, 1 in tests\n  orders/route.ts: line 5, in no function\n"
                      "  tests: tests/proxy.test.ts", text)
        self.assertNotIn("notes.md", text)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_variable_with_the_same_name_is_named_and_not_followed(self):
        self.put("money.ts", "export function shopHeaders() {\n  return 1\n}\n")
        self.put("use.ts", "import { shopHeaders } from './money'\n\nexport function send() {\n  return shopHeaders()\n}\n")
        self.put("other.ts", "export function fetchAll(x: number) {\n  const shopHeaders = x\n  return [shopHeaders]\n}\n")
        self.put("page.ts", "import { fetchAll } from './other'\n\nexport function show() {\n  return fetchAll(1)\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            text = "\n".join(answers.affected(code, "shopHeaders"))
        self.assertIn("step 1: 1 in the code", text)
        self.assertIn("not followed: other.ts:2 (fetchAll)", text)
        self.assertNotIn("page.ts", text)


class GoLinks(TempCase):
    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_types_of_another_package_and_interfaces(self):
        self.put("app/orders/service.go", "package orders\n\ntype Repo interface {\n\tSaveOrder(id int) error\n}\n\n"
                 "type Service struct {\n\trepo Repo\n}\n\nfunc (s *Service) Create(id int) error {\n"
                 "\treturn s.repo.SaveOrder(id)\n}\n")
        self.put("app/stock/service.go", "package stock\n\ntype Service struct{}\n\nfunc (s *Service) Create(id int) error {\n"
                 "\treturn nil\n}\n")
        self.put("app/store/pg.go", "package store\n\ntype Pg struct{}\n\nfunc (p *Pg) SaveOrder(id int) error {\n\treturn nil\n}\n")
        self.put("http/handler.go", "package http\n\nimport orderapp \"example.com/shop/app/orders\"\n\n"
                 "type Handler struct {\n\tservice *orderapp.Service\n}\n\nfunc (h *Handler) Post() {\n\th.service.Create(1)\n}\n")
        self.put("http/jobs.go", "package http\n\nfunc (h *Handler) Job() {\n\th.service.Create(2)\n}\n")
        self.put("web/handler.go", "package web\n\nimport \"example.com/shop/app/stock\"\n\ntype Handler struct {\n\tservice *stock.Service\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            made = next(r for r in code.defs("Create") if "orders" in r["path"])
            self.assertEqual(sorted(e["name"] for e in code.edges(made)), ["Job", "Post"])
            other = next(r for r in code.defs("Create") if "stock" in r["path"])
            self.assertEqual(code.edges(other), [])
            self.assertEqual([(e["name"], e["sure"]) for e in code.edges(code.defs("Repo")[0])], [("Pg", False)])
            reached = "\n".join(answers.affected(code, "Pg.SaveOrder"))
            self.assertIn("Service.Create", reached)  # it calls the interface that Pg implements

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_type_and_its_method_in_two_files_of_a_folder(self):
        self.put("app/pages/service.go", "package pages\n\ntype Service struct{}\n")
        self.put("app/pages/save_page.go", "package pages\n\nfunc (s *Service) SavePage(id int) error {\n\treturn nil\n}\n")
        self.put("app/other/service.go", "package other\n\ntype Service struct{}\n\nfunc (s *Service) SavePage(id int) error {\n"
                 "\treturn nil\n}\n\nfunc (s *Service) CloseBook() {}\n")
        self.put("http/handler.go", "package http\n\ntype saver interface {\n\tSavePage(id int) error\n}\n\n"
                 "type Handler struct {\n\tservice saver\n}\n\nfunc (h *Handler) Put() {\n\th.service.SavePage(1)\n}\n")
        self.put("shop/handler.go", "package shop\n\ntype closer interface {\n\tSavePage(id int) error\n\tCloseBook()\n}\n\n"
                 "type Desk struct {\n\tbook closer\n}\n\nfunc (d *Desk) Close() {\n\td.book.SavePage(1)\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            text = "\n".join(answers.affected(code, "app/pages/save_page.go:SavePage"))
        self.assertIn("http/handler.go: Handler.Put", text)
        self.assertNotIn("shop/handler.go", text)  # only the other Service has all the methods of that interface

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_who_registers_a_handler_does_not_call_it(self):
        self.put("app/service.go", "package app\n\ntype Service struct{}\n\nfunc (s *Service) SaveOrder() {}\n")
        self.put("http/handler.go", "package http\n\nimport \"example.com/shop/app\"\n\ntype Handler struct {\n\tservice *app.Service\n}\n\n"
                 "func (h *Handler) Post() {\n\th.service.SaveOrder()\n}\n\nfunc (h *Handler) PostTwice() {\n\th.Post()\n}\n")
        self.put("route/orders.go", "package route\n\nimport \"example.com/shop/http\"\n\n"
                 "func Register(r Router, h *http.Handler) {\n\tr.Post(\"/orders\", h.Post)\n}\n\n"
                 "func Start(r Router, h *http.Handler) {\n\tRegister(r, h)\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            lines = answers.affected(code, "SaveOrder", 3)
        self.assertEqual(lines[lines.index("step 2: 1 in the code, 0 in tests"):], [
            "step 2: 1 in the code, 0 in tests", "  http/handler.go: Handler.PostTwice 13-15",
            f"step 2{answers.OTHER}: 1 in the code, 0 in tests", "  route/orders.go: Register 5-7",
            "step 3: 0 in the code, 0 in tests",
            f"step 3{answers.OTHER}: 1 in the code, 0 in tests", "  route/orders.go: Start 9-11"])

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_call_counts_more_than_a_hand_on(self):
        self.put("shop.go", "package shop\n\nfunc saveOrder() {}\n\nfunc give() {\n\trun(saveOrder)\n}\n\n"
                 "func both() {\n\trun(saveOrder)\n\tsaveOrder()\n}\n\nfunc late() {\n\trun(saveOrder)\n\tboth()\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            text = "\n".join(answers.affected(code, "saveOrder"))
        self.assertIn("step 1: 1 in the code, 0 in tests\n  shop.go: both 9-12\nstep 1, not by calls alone", text)
        self.assertIn("step 2: 1 in the code, 0 in tests\n  shop.go: late 14-17", text)

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_what_a_function_of_another_folder_gives(self):
        self.put("app/server/server.go", "package server\n\ntype Server struct{}\n\nfunc New() (*Server, error) {\n\treturn &Server{}, nil\n}\n\n"
                 "func (s *Server) Start() {}\n")
        self.put("app/client/client.go", "package client\n\ntype Client struct{}\n\nfunc New() *Client {\n\treturn &Client{}\n}\n\n"
                 "func (c *Client) Start() {}\n")
        self.put("cmd/main.go", "package main\n\nimport \"example.com/shop/app/server\"\n\n"
                 "func main() {\n\ts, _ := server.New()\n\ts.Start()\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            mine, other = (code.defs(f"{name}.Start")[0] for name in ("Server", "Client"))
            self.assertEqual([e["name"] for e in code.edges(mine)], ["main"])
            self.assertEqual(code.edges(other), [])

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_bare_name_means_this_folder_and_not_an_import(self):
        self.put("app/stock/service.go", "package stock\n\ntype Service struct{}\n\nfunc Count() int {\n\treturn 1\n}\n")
        self.put("app/orders/service.go", "package orders\n\ntype Service struct{}\n\nfunc (s *Service) resolve() {}\n")
        self.put("app/orders/get.go", "package orders\n\nimport \"example.com/shop/app/stock\"\n\n"
                 "func (s *Service) Get() {\n\tstock.Count()\n\ts.resolve()\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            self.assertEqual([e["name"] for e in code.edges(code.defs("resolve")[0])], ["Get"])

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_what_a_method_gives(self):
        self.put("app/jobs/service.go", "package jobs\n\ntype Job struct{ owner *Owner }\n\nfunc (j *Job) Show() {}\n\ntype Owner struct{}\n\n"
                 "func (o *Owner) Tell() {}\n\ntype Service struct{}\n\nfunc (s *Service) Find(id int) (*Job, error) {\n\treturn nil, nil\n}\n")
        self.put("app/other/job.go", "package other\n\ntype Job struct{}\n\nfunc (j *Job) Show() {}\n")
        self.put("http/handler.go", "package http\n\nimport (\n\t\"example.com/shop/app/jobs\"\n\t\"example.com/shop/app/other\"\n)\n\n"
                 "type finder interface {\n\tFind(id int) (*jobs.Job, error)\n}\n\n"
                 "type Handler struct {\n\tservice *jobs.Service\n\tfinder finder\n}\n\n"
                 "func (h *Handler) One() {\n\tjob, err := h.service.Find(1)\n\tjob.Show()\n}\n\n"
                 "func (h *Handler) Two() {\n\tif job, err := h.finder.Find(1); err == nil {\n\t\tjob.Show()\n\t}\n}\n\n"
                 "func (h *Handler) Three() {\n\tjob, _ := h.service.Find(1)\n\tjob.owner.Tell()\n}\n\nvar _ other.Job\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            called = {f"{r['path']}:{r['name']}": sorted(e["name"] for e in code.edges(r) if e["link"] == "calls")
                      for name in ("Show", "Tell") for r in code.defs(name)}
        self.assertEqual(called, {"app/jobs/service.go:Show": ["One", "Two"], "app/other/job.go:Show": [],
                                  "app/jobs/service.go:Tell": ["Three"]})

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_component_with_the_name_of_its_props(self):
        self.put("Cohorts.tsx", "interface Cohorts {\n  id: number\n}\n\nexport function Cohorts({ id }: Cohorts) {\n  return <p>{id}</p>\n}\n")
        self.put("Page.tsx", "import { Cohorts } from './Cohorts'\n\nexport function Page() {\n  return <Cohorts id={1} />\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            found = {r["kind"]: [e["name"] for e in code.edges(r) if e["name"]] for r in code.defs("Cohorts")}
        self.assertEqual(found, {"func": ["Page"], "interface": []})

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_a_package_with_another_name_than_its_folder_and_a_new_object(self):
        self.put("app/stock_items/service.go", "package stockitems\n\ntype Service struct{}\n\nfunc NewService() *Service {\n"
                 "\treturn &Service{}\n}\n\nfunc (s *Service) Load() {}\n\nfunc Sort() {}\n")
        self.put("app/other/service.go", "package other\n\ntype Service struct{}\n\nfunc (s *Service) Load() {}\n")
        self.put("http/handler.go", "package http\n\nimport \"example.com/shop/app/stock_items\"\n\n"
                 "type Handler struct {\n\titems *stockitems.Service\n}\n\nfunc (h *Handler) Get() {\n\th.items.Load()\n}\n\n"
                 "func Start() {\n\tstockitems.NewService().Load()\n\tstockitems.Sort()\n}\n")
        self.put("app/stock_items/service_test.go", "package stockitems\n\nfunc setUp(t int) (*Service, error) {\n"
                 "\treturn NewService(), nil\n}\n\nfunc TestLoad(t int) {\n\tservice, _ := setUp(t)\n\tservice.Load()\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            load = next(r for r in code.defs("Load") if "stock" in r["path"])
            self.assertEqual({(e["name"], e["sure"]) for e in code.edges(load)}, {("Get", True), ("Start", True), ("TestLoad", True)})
            self.assertEqual([e["name"] for e in code.edges(code.defs("Sort")[0])], ["Start"])


@skipUnless(HERE, "the parsers are not here: frugly graph --parser")
class Languages(TempCase):
    def test_every_query_fits_its_parser(self):
        with mock.patch.object(syntax, "home", return_value=HERE):
            for name in syntax._QUERIES:
                with self.subTest(name):
                    if name in syntax.MORE and syntax._package(name) not in syntax._have():
                        self.skipTest(f"the parser for {name} is not here")
                    self.assertIsNotNone(syntax._load(name))

    def test_what_each_language_calls(self):
        for ending, text, wanted in (
                (".java", "class A extends B {\n  private Repo repo;\n  void run() { repo.save(1); }\n}\n", (":Repo", "save")),
                (".php", "<?php\nclass A {\n  private Repo $repo;\n  function run() { $this->repo->save(1); }\n}\n", (":Repo", "save")),
                (".cs", "class A { private Repo repo; void Run() { repo.Save(1); } }\n", (":Repo", "Save")),
                (".rb", "class A\n  def initialize\n    @repo = Repo.new\n  end\n  def run\n    @repo.save(1)\n  end\nend\n",
                 (":Repo", "save")),
                (".rs", "struct A { repo: Repo }\nimpl A { fn run(&self) { self.repo.save(); } }\n", (":Repo", "save")),
                (".kt", "class A(val repo: Repo) {\n  fun run() { repo.save(1) }\n}\n", (":Repo", "save")),
                (".ts", "async function f() {\n  return await api.get<Page<Row>>('/rows')\n}\n", ("api", "get")),
                (".tsx", "async function f() {\n  await load<Row>('/rows')\n}\n", ("", "load")),
                (".vue", "<template>\n  <Cart/>\n</template>\n<script setup lang=\"ts\">\nload()\n</script>\n", ("", "load"))):
            with self.subTest(ending), mock.patch.object(syntax, "home", return_value=HERE):
                self.assertIn(wanted, {(r.on, r.name) for r in syntax.read(text, ending).refs})


class ManyLanguages(TempCase):
    """Each project stands in a folder of its own: two or three files, and a call from one to another."""
    def links(self, name):
        for rel, text in PROJECTS[name][0].items():
            self.put(f"{name}/{rel}", text)
        (self.root / name / ".git").mkdir()
        code = graph.build(self.root / name)
        self.addCleanup(code.close)
        rows = [row for (title,) in code.db.execute("SELECT DISTINCT n.name FROM names n JOIN defs d ON d.name = n.id")
                for row in code.defs(title)]
        return {(e["name"], row["name"]) for row in rows for e in code.edges(row)}

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_the_parser_finds_every_link(self):
        for name, (_, wanted) in PROJECTS.items():
            with self.subTest(name), mock.patch.object(syntax, "home", return_value=HERE):
                if syntax._package(name) not in syntax._have():
                    self.skipTest(f"the parser for {name} is not here")
                self.assertEqual(self.links(name), wanted)

    def test_patterns_find_the_definitions(self):
        for name, (files, wanted) in PROJECTS.items():
            with self.subTest(name):
                found = {d[0] for rel, text in files.items()
                         for d in graph.parse(text, graph.LANGUAGES[Path(rel).suffix])[0]}
                missing = {n for pair in wanted for n in pair} - found
                self.assertFalse(missing - {"zone"}, found)  # patterns do not read the `locals` of Terraform

    def test_a_parser_is_fetched_when_a_project_needs_it(self):
        self.assertEqual(syntax.missing(["a.py", "b.go", "lib/c.lua", "d.tf"]), {"tree-sitter-lua", "tree-sitter-hcl"})
        common = {f[0] for f in syntax.plan()[0]}
        self.assertNotIn("tree-sitter-lua", common)
        self.assertIn("tree-sitter-go", common)
        self.assertEqual({f[0] for f in syntax.plan({"tree-sitter-lua"})[0]} - common, {"tree-sitter-lua"})
        self.assertFalse(syntax.reads(".lua"))
        self.assertEqual(set(PROJECTS), syntax.MORE)

    def test_clauses_and_names_in_two_parts(self):
        with mock.patch.object(syntax, "home", return_value=HERE or syntax.home()):
            if not syntax.reads(".hs"):
                self.skipTest("the parsers are not here")
            facts = syntax.read("go 0 = 1\ngo n = go (n - 1)\n\nstop x = x\n", ".hs")
            self.assertEqual([d[:4] for d in facts.defs], [("go", "func", 1, 2), ("stop", "func", 4, 4)])
            facts = syntax.read("package A::B;\nsub one { 1 }\npackage C;\nsub two { A::B::one() }\n", ".pl")
            self.assertEqual([(d[0], d[2], d[3], d[4]) for d in facts.defs],
                             [("B", 1, 2, ""), ("one", 2, 2, "B"), ("C", 3, 4, ""), ("two", 4, 4, "C")])


def wheel(name="tree_sitter/__init__.py", text="x = 1\n"):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(name, text)
    return data.getvalue()


class Fetch(TempCase):
    def run_with(self, data, pinned=None):
        files = [("tree-sitter", syntax.HOST + "a.whl", len(pinned or data), hashlib.sha256(pinned or data).hexdigest())]
        with mock.patch.object(syntax, "plan", return_value=(files, [])), \
                mock.patch.object(syntax, "_get", return_value=data):
            return syntax.fetch()

    def test_it(self):
        self.assertEqual(syntax.mark(), "patterns")
        self.run_with(wheel())
        self.assertTrue((syntax.home() / "tree_sitter/__init__.py").is_file())
        self.assertTrue(syntax.mark().startswith("tree-sitter "))
        with mock.patch.object(syntax, "_get", side_effect=AssertionError("fetched twice")), \
                mock.patch.object(syntax, "plan", return_value=([("tree-sitter", "", 0, "")], [])):
            self.assertIn("already here", syntax.fetch()[0])
        self.assertTrue(syntax.drop())
        self.assertEqual(syntax.mark(), "patterns")

    def test_a_changed_file_is_refused(self):
        with self.assertRaisesRegex(OSError, "Nothing changed"):
            self.run_with(wheel(text="bad = 1\n"), pinned=wheel())
        self.assertEqual(syntax.mark(), "patterns")

    def test_a_path_out_of_the_folder_is_refused(self):
        with self.assertRaisesRegex(OSError, "unexpected path"):
            self.run_with(wheel("../evil.py"))
        self.assertEqual(syntax.mark(), "patterns")

    def test_only_pypi(self):
        with self.assertRaisesRegex(OSError, "not an address of PyPI"):
            syntax._get("https://example.com/a.whl", 1)
        for name, package in syntax.pinned().items():
            self.assertTrue(all(f[0].startswith(syntax.HOST) and len(f[2]) == 64 for f in package["files"]), name)

    def test_which_file_fits(self):
        now = f"cp3{sys.version_info.minor}"
        with mock.patch.object(sys, "platform", "linux"), mock.patch("platform.machine", return_value="x86_64"), \
                mock.patch("platform.libc_ver", return_value=("glibc", "2.35")):
            for name, fits in ((f"a-1-{now}-{now}-manylinux2014_x86_64.manylinux_2_17_x86_64.whl", True),
                               ("a-1-cp39-abi3-manylinux_2_28_x86_64.whl", True), ("a-1-cp39-abi3-manylinux_2_38_x86_64.whl", False),
                               ("a-1-cp39-abi3-manylinux_2_17_aarch64.whl", False), ("a-1-cp399-abi3-manylinux_2_17_x86_64.whl", False),
                               ("a-1-cp39-abi3-musllinux_1_2_x86_64.whl", False), ("a-1-cp39-abi3-win_amd64.whl", False)):
                with self.subTest(name):
                    self.assertEqual(syntax._fits(name), fits)

    def test_nothing_is_fetched_without_the_command(self):
        self.put("a.py", "def one():\n    return 1\n")
        with mock.patch.object(syntax, "_get", side_effect=AssertionError("a network call")):
            graph.build(self.root).close()


class Pages(TempCase):
    """A project of pages: many use the same button, and one file names all of them."""
    PARTS = ("sales", "stock", "staff", "rooms", "bills")

    def setUp(self):
        super().setUp()
        self.put("src/ui/Button.jsx", "const Button = forwardRef(({ a }, ref) => {\n  return null\n})\nexport default Button\n")
        names = []
        for part in self.PARTS:
            self.put(f"src/pages/{part}/total.js", f"export function {part}Total(a) {{\n  return a\n}}\n")
            for i in range(5):
                name = f"{part.title()}{i}"
                names.append((name, part))
                self.put(f"src/pages/{part}/{name}.jsx", (
                    f"import Button from '../../ui/Button'\nimport {{ {part}Total }} from './total'\n"
                    "// import { old } from '../sales/total'\n"
                    f"export function {name}() {{\n  const status = {part}Total(1)\n  return (\n    <Button\n      a={{status}}\n"
                    "    />\n  )\n}\n"))
        self.put("src/Routes.jsx", "".join(
            f"const {n} = lazy(() => import('./pages/{p}/{n}'))\n" for n, p in names) + "export function Routes() {\n  return <>\n"
            + "".join(f"    <{n} />\n" for n, _ in names) + "  </>\n}\n")

    def check(self):
        code = graph.build(self.root)
        self.addCleanup(code.close)
        paths = dict(code.db.execute("SELECT id, path FROM files"))
        area = {paths[f]: a for f, a in code.db.execute("SELECT file, area FROM areas")}
        self.assertEqual({p for p, a in area.items() if a == graph.SHARED}, {"src/ui/Button.jsx", "src/Routes.jsx"})
        for part in self.PARTS:
            self.assertEqual(len({a for p, a in area.items() if f"/{part}/" in p}), 1, part)
        self.assertEqual(len(set(area.values())), 6)
        shown = {(code.node(a)["path"], code.node(b)["path"]) for a, b in code.db.execute(
            "SELECT a, b FROM edges WHERE kind = 'renders'")}
        self.assertIn(("src/pages/stock/Stock1.jsx", "src/ui/Button.jsx"), shown)  # the tag ends its line
        self.assertIn(("src/Routes.jsx", "src/pages/stock/Stock1.jsx"), shown)     # through lazy()
        links = {(paths[a], paths[b]) for a, b in code.db.execute("SELECT file, target FROM links WHERE sure > 0")}
        self.assertNotIn(("src/pages/stock/Stock1.jsx", "src/pages/sales/total.js"), links)  # only in a comment
        data = picture.data(code)
        self.assertEqual((data["shared"], data["areas"][0]), (1, [picture.EVERYWHERE, 2]))
        self.assertEqual({name for name, _ in data["areas"][1:]}, {f"src/pages/{p}" for p in self.PARTS})
        self.assertIn("shared by many areas: 2 files", "\n".join(answers.overview(code)))

    def test_with_patterns(self):
        self.check()

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_with_the_parser(self):
        with mock.patch.object(syntax, "home", return_value=HERE):
            self.check()


class Libraries(TempCase):
    def test_vendors_can_be_a_part_of_the_product(self):
        self.put("src/vendors/@scope/a.js", "export function a() {}\n")
        self.put("src/vendors/grid/index.js", "export function b() {}\n")
        self.put("src/vendors/grid/index.min.js", "export function b(){}\n")
        self.put("src/vendors/VendorList.jsx", "export function VendorList() {}\n")
        self.put("src/vendors/edit/Form.jsx", "export function Form() {}\n")
        self.put("web/lib.min.js", "export function c(){}\n")
        self.assertEqual(sorted(graph.source_files(self.root)), ["src/vendors/VendorList.jsx", "src/vendors/edit/Form.jsx"])


class Names(TempCase):
    def test_a_name_never_stands_for_a_few(self):
        groups = {1: ["src/app/sales/a/x.js", "src/app/sales/a/y.js", "src/app/stock/z.js"],
                  2: ["src/app/staff/a.js", "src/app/staff/b.js", "src/app/rooms/c.js", "src/app/rooms/d.js", "src/app/e/f.js"],
                  3: ["src/app/bills/a.js"], 4: ["src/app/staff/q.js", "src/app/rooms/r.js", "src/app/e/s.js", "src/app/f/t.js",
                                               "src/app/g/u.js"]}
        self.assertEqual(picture._area_names(groups, {"src/app/g/u.js": 9}), {
            1: "src/app/sales/a", 2: "src/app: b.js", 3: "src/app/bills", 4: "src/app: u.js"})


class Picture(TempCase):
    def test_it(self):
        for rel, text in SHOP.items():
            self.put(rel, text)
        code = graph.build(self.root)
        self.addCleanup(code.close)
        data = picture.data(code)
        paths = [f[0] for f in data["files"]]
        self.assertIn("shop/orders.py", paths)
        names = {(data["defs"][a][1], data["kinds"][k], data["defs"][b][1]) for a, b, k, *_ in data["edges"]}
        self.assertIn(("Orders.create", "calls", "round_cents"), names)
        target = picture.write(code)
        self.assertEqual(target.stat().st_mode & 0o077, 0)
        text = target.read_text(encoding="utf-8")
        self.assertNotIn("half cents", text)
        self.assertNotRegex(text, r"(?:src|href)=|https?://|fetch\(")  # it loads nothing
        packed = re.search(r"const D=(.*);\n", text)[1]
        self.assertEqual(json.loads(packed)["name"], self.root.name)

    def test_a_name_cannot_end_the_data(self):
        self.put("a.py", "from b import two\n\n\ndef one():\n    return two()\n")
        self.put("b.py", "def two():\n    return 1\n")
        code = graph.build(self.root)
        self.addCleanup(code.close)
        code.root = Path("</script><script>alert(1)")
        self.assertNotIn("</script><script>alert", picture.page(code))

    def test_the_command_writes_a_file(self):
        self.put("a.py", "from b import two\n\n\ndef one():\n    return two()\n")
        self.put("b.py", "def two():\n    return 1\n")
        out = subprocess.run([sys.executable, "-m", "frugly", "graph", "--view", str(self.dir / "g.html")], cwd=self.root,
                             env={**os.environ, "PYTHONPATH": str(REPO / "src")}, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("<canvas", (self.dir / "g.html").read_text(encoding="utf-8"))


class Plain(TempCase):
    def test_words_that_say_too_little(self):
        self.assertTrue(all(map(knowledge.plain, ("load", "status", "_get"))))
        self.assertFalse(any(map(knowledge.plain, ("loadOrder", "round_cents", "Orders"))))
