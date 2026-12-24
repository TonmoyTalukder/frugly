from __future__ import annotations

import os
import shutil
import stat
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from helpers import TempCase

from frugly import answers, config, documents, graph, picture, search

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def paragraph(text: str, style: str = "") -> str:
    kind = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{kind}<w:r><w:t>{text}</w:t></w:r></w:p>"


def pdf(*pages: str) -> bytes:
    """A small PDF with one line of text on each page."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    parts = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Kids[{kids}]/Count {len(pages)}>>",
             "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i, text in enumerate(pages):
        draw = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET" if text else ""
        parts += [f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents {5 + 2 * i} 0 R"
                  "/Resources<</Font<</F1 3 0 R>>>>>>", f"<</Length {len(draw)}>>stream\n{draw}\nendstream"]
    out, places = b"%PDF-1.4\n", []
    for i, part in enumerate(parts, 1):
        places.append(len(out))
        out += f"{i} 0 obj{part}endobj\n".encode()
    table = "".join(f"{p:010} 00000 n \n" for p in places)
    size = len(parts) + 1
    return out + (f"xref\n0 {size}\n0000000000 65535 f \n{table}trailer<</Size {size}/Root 1 0 R>>\n"
                  f"startxref\n{len(out)}\n%%EOF").encode()


class Documents(TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.bin = self.root / "bin-for-test"
        self.bin.mkdir()
        patch = mock.patch.dict(os.environ, {"PATH": str(self.bin)})  # no program of this machine
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, name: str, content: str | bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def program(self, name: str, script: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def word(self, name: str, *body: str, styles: str = "") -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as file:
            file.writestr("word/document.xml", f"<w:document {W}><w:body>{''.join(body)}</w:body></w:document>")
            if styles:
                file.writestr("word/styles.xml", f"<w:styles {W}>{styles}</w:styles>")
        return path

    def add(self, *names: str, text: str | None = None):
        with mock.patch("os.getcwd", return_value=str(self.root)):
            return documents.command_add(self.root, [str(self.root / n) for n in names], text, "frugly")

    def titles(self, rel: str) -> list[str]:
        return [title for title, *_ in documents.sections_of(self.root, rel)]

    def test_word(self):
        styles = ('<w:style w:styleId="Kop1"><w:name w:val="heading 1"/></w:style>'
                  '<w:style w:styleId="Own"><w:name w:val="Mine"/><w:pPr><w:outlineLvl w:val="1"/></w:pPr></w:style>')
        table = f"<w:tbl><w:tr><w:tc>{paragraph('Refund')}</w:tc><w:tc>{paragraph('2 cents')}</w:tc></w:tr></w:tbl>"
        self.word("docs/rules.docx", paragraph("Before all"), paragraph("Refunds", "Kop1"),
                  paragraph("# Rounding uses split_total"), table, paragraph("Limits", "Own"), paragraph("Ten a day"),
                  styles=styles)
        lines, status = self.add("docs/rules.docx")
        self.assertEqual(status, 0, lines)
        self.assertEqual(self.titles("docs/rules.docx"), ["Start", "Refunds", "Limits"])
        kept = documents.text_file(self.root, "docs/rules.docx").read_text()
        self.assertIn("## Refunds", kept)
        self.assertIn("### Limits", kept)
        self.assertIn("Refund | 2 cents", kept)
        found = documents.find(self.root, ["rounding of refunds"])
        self.assertEqual(found[0]["title"], "Refunds")
        path, _, span = found[0]["at"].rpartition(":")
        first, last = map(int, span.split("-"))
        shown = "\n".join((self.root / path).read_text().splitlines()[first - 1:last])
        self.assertIn("split_total", shown)
        self.assertNotIn("Ten a day", shown)
        self.assertEqual([m["title"] for m in documents.mentions(self.root, "Money.split_total")], ["Refunds"])

    def test_word_that_is_none(self):
        self.put("a.docx", "not a zip")
        with zipfile.ZipFile(self.root / "b.docx", "w") as file:
            file.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "aa">]><x>&a;</x>')
        with zipfile.ZipFile(self.root / "c.docx", "w") as file:
            file.writestr("other.xml", "<x/>")
        for name, why in (("a.docx", "damaged"), ("b.docx", "not a file from Word"), ("c.docx", "no Word document")):
            lines, status = self.add(name)
            self.assertEqual(status, 1)
            self.assertIn(why, lines[0])
        self.assertEqual(documents.added(self.root), [])

    def test_a_long_text_without_headings_gets_sections(self):
        self.word("long.docx", *(paragraph(f"Sentence number {i}") for i in range(130)))
        self.add("long.docx")
        self.assertEqual(len(self.titles("long.docx")), 3)

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
    def test_a_real_pdf(self):
        real = shutil.which("pdftotext", path=os.defpath + ":/usr/local/bin:/opt/homebrew/bin")
        if not real:
            self.skipTest("pdftotext is somewhere else")
        self.program("pdftotext", f'exec {real} "$@"')
        self.put("spec.pdf", pdf("Refund rules", "Shipping to Norway takes nine days"))
        lines, status = self.add("spec.pdf")
        self.assertEqual(status, 0, lines)
        self.assertEqual(self.titles("spec.pdf"),
                         ["Page 1: Refund rules", "Page 2: Shipping to Norway takes nine days"])
        self.assertIn("Page 2", documents.find(self.root, ["days to Norway"])[0]["title"])
        self.put("scan.pdf", pdf("", ""))
        lines, status = self.add("scan.pdf")
        self.assertEqual(status, 1)
        self.assertIn("a scan without text", lines[0])

    def test_a_scan_is_read_page_by_page(self):
        self.program("pdftotext", "printf '\\f\\f'")
        self.program("pdftoppm", 'for last; do :; done; : > "$last-1.png"; : > "$last-2.png"')
        self.program("tesseract", 'case "$1" in *-1.png) echo "Invoice one";; *) echo "Invoice two";; esac')
        self.put("scan.pdf", "x")
        self.assertEqual(self.add("scan.pdf")[1], 0)
        self.assertEqual(self.titles("scan.pdf"), ["Page 1: Invoice one", "Page 2: Invoice two"])

    def test_without_a_program_it_says_what_to_do(self):
        for name, why in (("a.png", "tesseract"), ("b.mp4", "b.srt")):
            self.put(name, "x")
            lines, status = self.add(name)
            self.assertEqual(status, 1)
            self.assertIn(why, lines[0])
            self.assertIn(f'graph --add {name} --text "..."', lines[1])

    def test_a_description_stays_when_the_text_is_read(self):
        self.put("flow.png", "x")
        lines, status = self.add("flow.png", text="An order goes from Cart to Ledger")
        self.assertEqual(status, 0, lines)
        self.assertEqual(self.add("flow.png")[1], 0)  # nothing can read it here, and the description is enough
        self.program("tesseract", "echo Cart Ledger Refund")
        self.add("flow.png")
        self.assertEqual(self.titles("flow.png"), ["What it shows", "Text in the image"])
        self.add("flow.png", text="Another view")
        self.assertEqual(self.titles("flow.png"), ["What it shows", "Text in the image"])
        self.assertEqual(self.add("flow.png", text=" ")[1], 2)
        self.put("b.png", "x")
        self.assertEqual(self.add("flow.png", "b.png", text="two")[1], 2)

    IDEAS = ("## Refund limit\nA refund above 100 needs a manager. (page 3)\ncode: Orders.refund, no_such_name\n"
             "needs: Approval by a manager; Something else\n\n## Approval by a manager\nA manager says yes or no.\n")

    def ideas(self, name, text=None):
        return documents.command_ideas(self.root, [str(self.root / name)], text, "frugly",
                                       lambda n: n == "Orders.refund")

    def test_the_task_for_a_subagent(self):
        self.word("docs/rules.docx", paragraph("A refund above 100 needs a manager"))
        self.put("docs/flow.png", "x")
        lines, status = self.ideas("docs")
        text = "\n".join(lines)
        self.assertEqual(status, 0)
        self.assertIn("- docs/flow.png\n", text)  # it has to look at the picture itself
        self.assertRegex(text, r"docs/rules.docx: its text is in \S+rules.docx.md, so read that")
        self.assertIn("frugly graph --ideas docs/flow.png --text - <<'END'", text)

    def test_ideas_become_part_of_the_graph(self):
        self.put("shop/orders.py", "class Orders:\n    def refund(self):\n        return 1\n")
        path = self.word("docs/rules.docx", paragraph("A refund above 100 needs a manager"))
        code = graph.build(self.root)
        code.close()
        self.add("docs/rules.docx")
        lines, status = self.ideas("docs/rules.docx", self.IDEAS)
        self.assertEqual(status, 0)
        self.assertIn("  Refund limit: no `no_such_name` in the code", lines)
        self.assertIn("  Refund limit: no idea `Something else`", lines)
        code = graph.build(self.root)  # no code changed, only the document
        self.addCleanup(code.close)
        self.assertEqual({(code.node(a)["name"], kind, code.node(b)["name"], sure) for a, b, kind, sure in
                          code.db.execute("SELECT a, b, kind, sure FROM edges")}, {
            ("Idea: Refund limit", "mentions", "refund", 0),
            ("Idea: Refund limit", "relates", "Idea: Approval by a manager", 0)})
        text = "\n".join(answers.answer(code, ["refund limit"]))
        self.assertIn("(read by a model)", text)
        self.assertIn("  Refund limit: Orders.refund shop/orders.py:2-3; needs Approval by a manager", text)
        self.assertIn("in documents: docs/rules.docx, Idea: Refund limit",
                      "\n".join(answers.answer(code, ["Orders.refund"])))
        self.assertIn("relates", picture.page(code))
        path.write_bytes(self.word("other.docx", paragraph("Now 200")).read_bytes())
        documents.refresh(self.root)
        self.assertEqual(self.titles("docs/rules.docx"), [
            "Idea: Refund limit (from before the file changed)",
            "Idea: Approval by a manager (from before the file changed)", "Start"])
        self.ideas("docs/rules.docx", "## Refund limit\nIt is 200 now.\n")
        self.assertEqual(self.titles("docs/rules.docx"), ["Idea: Refund limit", "Start"])

    def test_a_text_without_an_idea(self):
        self.word("a.docx", paragraph("x y"))
        self.assertEqual(self.ideas("a.docx", "nothing here")[1], 2)

    def test_svg(self):
        self.put("a.svg", '<svg><style>text{fill:red}</style><title>Order flow</title>'
                          '<text x="1">Cart <tspan>&amp; Ledger</tspan></text></svg>')
        self.assertEqual(self.add("a.svg")[1], 0)
        self.assertEqual(documents.sections_of(self.root, "a.svg")[0][3], "Order flow\nCart & Ledger")

    def test_a_video_with_subtitles(self):
        self.put("talks/demo.mp4", "x")
        self.put("talks/demo.en.vtt",
                 "WEBVTT\n\n00:01.000 --> 00:03.000\n<c>Welcome</c>\n\n00:03.000 --> 00:04.000\nWelcome\n\n"
                 "01:02:05.000 --> 01:02:09.000\nThe ledger closes at night\n")
        self.assertEqual(self.add("talks")[1], 0)
        self.assertEqual(self.titles("talks/demo.mp4"), ["00:00:00: Welcome", "01:02:00: The ledger closes at night"])
        self.assertEqual(documents.sections_of(self.root, "talks/demo.mp4")[0][3], "Welcome")

    def test_a_video_that_whisper_hears(self):
        self.program("ffmpeg", "exit 1")
        self.program("whisper", 'printf "1\\n00:00:01,000 --> 00:00:02,000\\nHello there\\n" > "$5/v.srt"')
        self.put("v.mp4", "x")
        lines, status = self.add("v.mp4")
        self.assertEqual(status, 0, lines)
        self.assertEqual(self.titles("v.mp4"), ["00:00:00: Hello there"])

    def test_what_changed_and_what_is_gone(self):
        self.word("a.docx", paragraph("First version"))
        self.put("b.png", "x")
        self.add("a.docx")
        self.add("b.png", text="A chart")
        self.assertEqual(documents.refresh(self.root), [])
        self.word("a.docx", paragraph("Second version with more words"))
        self.put("b.png", "xyz")
        self.assertEqual(documents.refresh(self.root), ["b.png"])
        self.assertIn("Second version", documents.text_file(self.root, "a.docx").read_text())
        self.assertIn("changed since", "\n".join(documents.about(self.root, ["b.png"], "frugly")))
        (self.root / "a.docx").unlink()
        documents.refresh(self.root)
        self.assertEqual(documents.added(self.root), ["b.png"])

    def test_what_it_does_not_take(self):
        outside = self.root.parent / f"{self.root.name}-outside.pdf"
        outside.write_text("x")
        self.addCleanup(outside.unlink)
        self.put("old.doc", "x")
        self.put("read.md", "x")
        (self.root / "link.pdf").symlink_to(outside)
        for name, why in ((str(outside), "outside this project"), ("link.pdf", "outside this project"),
                          ("old.doc", ".docx first"), ("read.md", "already"), ("gone.pdf", "no such file")):
            with self.subTest(name):
                lines, status = self.add(name)
                self.assertEqual(status, 1)
                self.assertIn(why, lines[0])

    def test_it_does_not_write_through_a_link(self):
        self.word("a.docx", paragraph("Text"))
        target = self.root / "elsewhere"
        target.mkdir()
        (self.root / ".frugly").mkdir()
        (self.root / ".frugly/text").symlink_to(target)
        with self.assertRaises(config.ConfigError):
            self.add("a.docx")
        self.assertEqual(list(target.iterdir()), [])

    def test_drop(self):
        for name in ("docs/a.docx", "docs/b.docx", "c.docx"):
            self.word(name, paragraph("Text"))
        self.add("docs", "c.docx")
        self.assertEqual(len(documents.added(self.root)), 3)
        documents.command_drop(self.root, [str(self.root / "docs")])
        self.assertEqual(documents.added(self.root), ["c.docx"])
        self.assertFalse((self.root / ".frugly/text/docs").exists())
        documents.command_drop(self.root, [])
        self.assertEqual(documents.added(self.root), [])
        self.assertTrue((self.root / "c.docx").exists())

    def test_other_languages(self):
        self.word("bn.docx", paragraph("অনুমোদনের বার্তা ভুল"), paragraph("অন্য কথা"))
        self.add("bn.docx")
        self.assertEqual(len(documents.find(self.root, ["অনুমোদনের বার্তা"])), 1)
        self.assertEqual(documents.find(self.root, ["ফেরত টাকা"]), [])

    def test_the_section_comes_with_a_message_only_when_a_file_was_added(self):
        self.put(".frugly.json", "{}")
        cfg = config.load(self.root)
        event = {"session_id": "docs", "prompt": "How are refunds rounded for wholesale customers?"}
        self.word("rules.docx", paragraph("Refunds for wholesale customers are rounded down to ten cents"))
        self.assertIsNone(search.new_message(event, cfg))
        self.add("rules.docx")
        text = search.new_message(event, cfg)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("- rules.docx, Start  .frugly/text/rules.docx.md:4-", text)
        self.assertIsNone(search.new_message(event, cfg))  # it has this one already
        self.assertIsNone(search.new_message({"session_id": "other", "prompt": "Fix the login page"}, cfg))


if __name__ == "__main__":
    unittest.main()
