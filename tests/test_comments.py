"""`frugly comments`: each comment gets the line where the quoted code really stands, or nothing is written."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
from unittest import mock

import helpers

from frugly import cli

BEFORE = "".join(f"line {n}\n" for n in range(1, 41))


class Comments(helpers.TempCase):
    def setUp(self):
        super().setUp()
        (self.root / ".git").rmdir()
        self.git("init", "-q", "-b", "main")
        self.put("a.py", BEFORE)
        self.put("old.py", "gone = 1\n")
        self.put("other.py", "import a\n\nuse = a.total(5)\n")
        self.commit("start")
        self.git("checkout", "-q", "-b", "work")
        text = BEFORE.replace("line 5\n", "    total = 1\n-- mark\n")
        text = text.replace("line 30\n", "    total = 1\n    done()\n")
        self.put("a.py", text)
        (self.root / "old.py").unlink()
        self.put("sub/naïve file.py", "one\ntwo\n")
        self.commit("change")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.com",
                               "-c", "core.autocrlf=false", *args],
                              check=True, capture_output=True, encoding="utf-8").stdout.strip()

    def commit(self, text: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", text)

    def run_it(self, *items: dict, base: str = "main", **review) -> tuple[int, str, dict | None]:
        source = self.dir / "review.json"
        ready = self.dir / "review.ready.json"
        ready.unlink(missing_ok=True)
        source.write_text(json.dumps({"comments": [{"body": "b", **i} for i in items], **review}), encoding="utf-8")
        out = io.StringIO()
        with mock.patch("os.getcwd", return_value=str(self.root)), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            status = cli.main(["comments", str(source), base])
        return status, out.getvalue(), json.loads(ready.read_text(encoding="utf-8")) if ready.exists() else None

    def test_one_line_and_several(self):
        status, _, data = self.run_it({"path": "a.py", "code": "done()"},
                                      {"path": "a.py", "code": "total = 1\n  done()"},
                                      {"path": "sub/naïve file.py", "code": "two"},
                                      event="REQUEST_CHANGES", body="All")
        self.assertEqual(status, 0)
        self.assertEqual((data["event"], data["body"], data["commit_id"]),
                         ("REQUEST_CHANGES", "All", self.git("rev-parse", "HEAD")))
        self.assertEqual(data["comments"], [
            {"path": "a.py", "line": 32, "side": "RIGHT", "body": "b"},
            {"path": "a.py", "line": 32, "side": "RIGHT", "body": "b", "start_line": 31, "start_side": "RIGHT"},
            {"path": "sub/naïve file.py", "line": 2, "side": "RIGHT", "body": "b"}])

    def test_the_same_code_twice_needs_a_hint(self):
        status, text, data = self.run_it({"path": "a.py", "code": "total = 1"})
        self.assertEqual((status, data), (1, None))
        self.assertIn("2 times, in line 5, 31", text)
        self.assertEqual(self.run_it({"path": "a.py", "code": "total = 1", "line": 29})[2]["comments"][0]["line"], 31)

    def test_a_whole_line_wins_over_a_part_of_one(self):
        status, text, data = self.run_it({"path": "a.py", "code": "line 3"})  # it is also a part of `line 33`
        self.assertEqual(status, 0, text)
        self.assertEqual(data["comments"][0]["line"], 3)

    def test_removed_lines_and_lines_that_look_like_headings(self):
        data = self.run_it({"path": "a.py", "code": "line 30"}, {"path": "old.py", "code": "gone = 1"},
                           {"path": "a.py", "code": "-- mark"})[2]
        self.assertEqual([(c["path"], c["side"], c["line"]) for c in data["comments"]],
                         [("a.py", "LEFT", 30), ("old.py", "LEFT", 1), ("a.py", "RIGHT", 6)])

    def test_outside_the_difference_goes_into_the_text(self):
        status, text, data = self.run_it({"path": "other.py", "code": "use = a.total(5)", "body": "It breaks."},
                                         {"path": "a.py", "code": "line 18", "body": "Too."}, body="Hello")
        self.assertEqual((status, data["comments"]), (0, []))
        self.assertEqual(data["body"], "Hello\n\n`other.py:3`: It breaks.\n\n`a.py:19`: Too.")
        self.assertIn("outside the difference", text)

    def test_one_mistake_and_nothing_is_written(self):
        for wrong, why in (({"path": "a.py", "code": "not there"}, "not in the new version"),
                           ({"path": "b.py", "code": "x"}, "no such file"),
                           ({"path": "a.py", "code": " \n"}, "it needs a `path`"),
                           ({"code": "done()"}, "it needs a `path`"),
                           ({"path": "a.py", "code": "done()", "body": " "}, "`body` is empty")):
            with self.subTest(wrong=wrong):
                status, text, data = self.run_it({"path": "a.py", "code": "done()"}, wrong)
                self.assertEqual((status, data), (1, None))
                self.assertIn(why, text)
                self.assertIn("1 of 2 comments", text)

    def test_what_is_no_review(self):
        self.assertIn("no commit 'nowhere'", self.run_it({"path": "a.py", "code": "done()"}, base="nowhere")[1])
        self.assertIn("`event` must be", self.run_it({"path": "a.py", "code": "done()"}, event="LGTM")[1])
        self.assertIn("no comment", self.run_it()[1])
        self.assertEqual(self.run_it(event="APPROVE")[2]["comments"], [])
        for text in ("[]", "{", '{"comments": [1]}'):
            (self.dir / "bad.json").write_text(text, encoding="utf-8")
            with mock.patch("os.getcwd", return_value=str(self.root)), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli.main(["comments", str(self.dir / "bad.json"), "main"]), 2)
            self.assertIn("bad.json", err.getvalue())
