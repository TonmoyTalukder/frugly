"""The pages about a project, and the drawing of what a definition calls."""
import re

from helpers import TempCase

from frugly import flow, graph, wiki

FILES = {
    "shop/money.py": "def round_cents(value):\n    # WHY: the bank refuses half cents\n    return round(value)\n",
    "shop/store.py": "from .money import round_cents\n\n\ndef save_order(order):\n    return round_cents(order)\n",
    "shop/orders.py": "from .money import round_cents\nfrom .store import save_order\n\n\ndef create_order(item):\n"
                      "    total = round_cents(item)\n    save_order(total)\n    return total\n",
    "shop/refunds.py": "from .money import round_cents\nfrom .orders import create_order\n\n\ndef refund_order(item):\n"
                       "    create_order(-round_cents(item))\n",
    "tests/test_orders.py": "from shop.orders import create_order\n\n\ndef test_it():\n    assert create_order(1)\n",
}


class Wiki(TempCase):
    def setUp(self):
        super().setUp()
        for rel, text in FILES.items():
            self.put(rel, text)
        self.code = graph.build(self.root)
        self.addCleanup(self.code.close)

    def test_the_pages(self):
        said = wiki.write(self.code, "")
        folder = self.root / ".frugly/wiki"
        self.assertIn("start at index.md", said[0])
        self.assertEqual((self.root / ".frugly/.gitignore").read_text(), "*\n")
        index = (folder / "index.md").read_text()
        page = re.search(r"\]\((\w+\.md)\)", index)[1]
        text = (folder / page).read_text()
        self.assertIn("- [`shop/money.py`](../../shop/money.py): 3 files", text)
        self.assertIn("- `round_cents` in [`shop/money.py:1`](../../shop/money.py#L1), from 3 places", text)
        self.assertIn("WHY: the bank refuses half cents", text)
        self.assertIn("tests/test_orders.py", text)
        self.assertIn("```mermaid\nflowchart LR", text)
        for link in re.findall(r"\]\(([^)#]+)", index + text):
            self.assertTrue((folder / link).exists(), link)

    def test_the_graph_does_not_read_its_own_pages(self):
        wiki.write(self.code, str(self.root / "docs/wiki"))
        code = graph.build(self.root)
        self.addCleanup(code.close)
        self.assertFalse(code.db.execute(
            "SELECT 1 FROM defs d JOIN files f ON f.id = d.file WHERE f.path LIKE 'docs/%'").fetchall())

    def test_only_its_own_pages_change(self):
        folder = self.root / "docs/wiki"
        self.put("docs/wiki/index.md", "# Mine\n")
        with self.assertRaisesRegex(ValueError, "not a page of frugly"):
            wiki.write(self.code, str(folder))
        self.assertEqual([p.name for p in folder.iterdir()], ["index.md"])
        self.put("docs/wiki/index.md", wiki.MARK + "\n")
        self.put("docs/wiki/gone.md", wiki.MARK + "\n")
        self.put("docs/wiki/mine.md", "# Mine\n")
        self.assertIn("removed 1 pages", wiki.write(self.code, str(folder))[1])
        self.assertFalse((folder / "gone.md").exists())
        self.assertEqual((folder / "mine.md").read_text(), "# Mine\n")

    def test_outside_of_the_project_it_names_no_folder_of_this_computer(self):
        wiki.write(self.code, str(self.dir / "out"))
        for page in (self.dir / "out").iterdir():
            self.assertNotIn(self.dir.name, page.read_text())
            self.assertNotIn("](..", page.read_text())

    def test_the_flow(self):
        text = "\n".join(flow.draw(self.code, "refund_order", 3))
        self.assertTrue(text.startswith("flowchart LR\n  %% shop/refunds.py:5\n"))
        names = dict(re.findall(r'(n\d+)\["(\w+)"\]', text))
        arrows = {(names[a], order, names[b]) for a, order, b in re.findall(r"(n\d+) -->\|([^|]+)\| (n\d+)", text)}
        self.assertIn(("create_order", "1", "round_cents"), arrows)
        self.assertIn(("create_order", "2", "save_order"), arrows)
        self.assertNotIn("test_it", text)
        self.assertEqual(flow.draw(self.code, "no_such_thing", 2), [])
        lines, left = flow.chart(self.code, [(self.code, self.code.defs("refund_order")[0])], 3, most=2)
        self.assertEqual((sum("[" in line and "subgraph" not in line for line in lines), left), (2, 2))

    def test_a_label_cannot_leave_its_box(self):
        self.assertEqual(flow._safe('a["x"]<b>`#1\n'), "a[#quot;x#quot;]#lt;b#gt;#96;#35;1")


class Request(TempCase):
    def test_the_flow_goes_through_a_request(self):
        self.put("web/api.ts",
                 "export async function loadOrder(id: string) {\n  return fetch(`/api/orders/${id}`)\n}\n")
        self.put("server/app.py", "from flask import Flask\napp = Flask(__name__)\n\n\n@app.get('/api/orders/<id>')\n"
                 "def show_order(id):\n    return find_order(id)\n\n\ndef find_order(id):\n    return id\n")
        code = graph.build(self.root)
        self.addCleanup(code.close)
        text = "\n".join(flow.draw(code, "loadOrder", 2))
        self.assertRegex(text, r'n0 -\.->\|"GET /api/orders/\{\}"\| n1')
        self.assertIn('["find_order"]', text)
        self.assertIn('["show_order"]', "\n".join(flow.draw(code, "GET /api/orders/7", 1)))
