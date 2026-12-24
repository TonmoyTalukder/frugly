"""`frugly graph --diff`: what the changes of a branch reach, and which tests cover them.

It compares the files as they are now with the place where the branch began. Each changed line belongs to a definition,
and from there `answers` follows the links, as for `--affected`.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from . import across, answers, knowledge
from .graph import LANGUAGES, Graph, _full, is_test, parse

MOST_FILES = 400   # changed files that are read. A larger change is no longer a review
SHOWN = 30
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class NoBase(Exception):
    """There is nothing to compare with. The text says why."""


def _git(root: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", *args],
                             capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise NoBase(f"git did not answer: {exc}") from None
    if out.returncode:
        raise NoBase((out.stderr.decode("utf-8", "replace").strip().splitlines() or ["git failed"])[-1])
    return out.stdout.decode("utf-8", "replace")


def _commit(root: Path, name: str) -> str:
    try:
        return _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}").strip()
    except NoBase:
        return ""


def base_of(root: Path, given: str = "") -> tuple[str, str]:
    """The commit where this branch began, and its name for people."""
    if given:
        if not _commit(root, given):
            raise NoBase(f"there is no commit {given!r}")
        names = [given]
    else:
        names = [n for n in ("origin/HEAD", "origin/main", "origin/master", "main", "master") if _commit(root, n)]
    if not _commit(root, "HEAD"):
        raise NoBase("this project has no commit yet")
    for name in names:
        try:
            return _git(root, "merge-base", _commit(root, name), "HEAD").strip(), name
        except NoBase:
            continue
    if given:
        raise NoBase(f"{given} and this branch have no commit in common")
    return _commit(root, "HEAD"), "HEAD"


def changed(root: Path, base: str) -> tuple[dict[str, list[tuple[int, int]]], dict[str, str]]:
    """The changed lines of each file as it is now, and the old path of each file that was there before."""
    now: dict[str, list[tuple[int, int]]] = {}
    before: dict[str, str] = {}
    old = new = ""
    for line in _git(root, "diff", "-U0", "-M", "--no-color", "--no-ext-diff", "--relative", "--src-prefix=a/",
                     "--dst-prefix=b/", base, "--").splitlines():
        if line.startswith("diff --git "):
            old = new = ""
        elif line.startswith("rename from "):
            old = line[12:]
        elif line.startswith("rename to ") or (line.startswith("+++ b/") and not new):
            new = line[10:] if line.startswith("rename") else line[6:].rstrip("\t")
            now.setdefault(new, [])
            if old:
                before[new] = old
        elif line.startswith("--- a/") and not old:
            old = line[6:].rstrip("\t")
        elif line.startswith("+++ /dev/null") and not new:
            before[""] = f"{before.get('', '')}\0{old}".strip("\0")
        elif new and (hunk := _HUNK.match(line)):
            first, count = int(hunk[1]), int(hunk[2] or 1)
            now[new].append((max(1, first), first + max(count, 1) - 1 + (count == 0)))
    for rel in _git(root, "ls-files", "-o", "--exclude-standard", "-z").split("\0"):
        if rel:
            now[rel] = [(1, 1 << 30)]
    return now, before


def _names(text: str, rel: str) -> set[tuple[str, str]]:
    """(name, parent) of what a file defined before the change."""
    from . import syntax

    ending = os.path.splitext(rel)[1].lower()
    facts = syntax.read(text, ending)
    return {(d[0], d[4]) for d in (facts.defs if facts else parse(text, LANGUAGES[ending])[0]) if d[1] != "section"}


def _touched(graph: Graph, rel: str, ranges: list[tuple[int, int]]) -> list[dict]:
    """The innermost definitions that hold these lines."""
    spans, found = [s for s in graph.spans(rel) if s[4] != "section"], {}
    for first, last in ranges:
        inside = [s for s in spans if s[0] <= last and s[1] >= first]
        for span in inside:
            own = [s for s in inside if s is not span and span[0] <= s[0] and s[1] <= span[1]]
            rest = set(range(max(first, span[0]), min(last, span[1]) + 1))
            for inner in own:
                rest -= set(range(inner[0], inner[1] + 1))
            if rest:  # a changed line that belongs to no definition inside of this one
                found[span[0], span[2]] = {"path": rel, "line": span[0], "last": span[1], "name": span[2],
                                           "parent": span[3], "kind": span[4]}
    return list(found.values())


def report(graph: Graph, given: str = "", depth: int = 2) -> list[str]:
    root = graph.root
    base, name = base_of(root, given)
    now, before = changed(root, base)
    gone = [p for p in before.pop("", "").split("\0") if p]
    code = [p for p in now if _is_code(p)]
    if not now and not gone:
        return [f"nothing changed since {name} ({base[:10]})"]
    rows, fresh, checks, loose, old_names = [], set(), [], [], {}
    for rel in code[:MOST_FILES]:
        was = before.get(rel)
        known = _old(root, base, was) if was else set()
        if was:
            old_names[was] = known
        touched = _touched(graph, rel, now[rel])
        if is_test(rel):
            checks.append(rel)
            continue
        if now[rel] and not touched:
            loose.append(rel)
        for row in touched:
            rows.append(row)
            if (row["name"], row["parent"]) not in known:
                fresh.add((row["path"], row["line"]))
    for rel in [p for p in gone if _is_code(p)][:MOST_FILES]:
        old_names[rel] = _old(root, base, rel)
    other = [p for p in now if p not in code]
    lines = [f"compared with {name} ({base[:10]}), with what is not committed: {len(now) + len(gone)} files, "
             f"{len(rows)} definitions outside of tests, {len(fresh)} of them new"]
    if len(code) > MOST_FILES:
        lines.append(f"only {MOST_FILES} of {len(code)} files with code were read")
    files: dict[str, list[str]] = {}
    for row in rows:
        files.setdefault(row["path"], []).append(f"{_full(row['name'], row['parent'])} {row['line']}-{row['last']}"
                                                 + (" (new)" if (row["path"], row["line"]) in fresh else ""))
    lines += _list("changed:", [f"{p}: {', '.join(names)}" for p, names in files.items()])
    lines += _line("changed outside of a definition", loose)
    lines += _line("changed tests", checks)
    lines += _line("deleted", gone)
    lines += _line("not code, so not followed", other)
    lines += _removed(graph, old_names)
    follow = [r for r in rows if r["kind"] != "value" or graph.weight(r) or len(graph.files_with(r["name"])) > 1]
    if not follow:
        return lines
    steps, tested, reached = answers._steps(graph, follow, depth, SHOWN)
    lines += across.reached(graph, reached, 2)
    tests = set().union(*tested.values())
    lines.append("what they reach, and what to check:")
    lines += [f"  {text}" for text in steps] or ["  nothing else uses them"]
    lines += _line("tests that reach them", sorted(tests))
    bare = [f"{_full(r['name'], r['parent'])} {answers.where(r)}" for r in follow
            if r["kind"] == "func" and not tested[r["path"], r["line"]]]
    if bare:
        lines += _line(f"no test found within {depth} steps of these (one can reach them another way, such as over "
                       "HTTP)", bare)
    return lines


def _is_code(rel: str) -> bool:
    return LANGUAGES.get(os.path.splitext(rel)[1].lower(), "docs") != "docs"


def _old(root: Path, base: str, rel: str) -> set[tuple[str, str]]:
    try:
        return _names(_git(root, "show", f"{base}:./{rel}"), rel)
    except NoBase:
        return set()


def _removed(graph: Graph, old: dict[str, set[tuple[str, str]]]) -> list[str]:
    """Names that the change took away, and that some place still holds."""
    lines = []
    for rel, names in old.items():
        for name, parent in sorted(names):
            if len(name) < 3 or graph.defs(name, exact=True):
                continue  # it moved, or another definition has the name
            ghost = {"name": name, "path": rel, "line": 0, "parent": parent}
            calls, named, _ = graph.loose(ghost)
            places = calls + ([] if knowledge.plain(name) else named)
            if places:
                lines.append(f"  {_full(name, parent)} (was in {rel}): {answers._some(places, 6)}")
    return _list("removed, but the name is still there:", [text.strip() for text in lines])


def _line(title: str, items: list[str]) -> list[str]:
    more = f", and {len(items) - SHOWN} more" if len(items) > SHOWN else ""
    return [f"{title}: {', '.join(items[:SHOWN])}{more}"] if items else []


def _list(title: str, items: list[str]) -> list[str]:
    return [title, *(f"  {text}" for text in items[:SHOWN]),
            *([f"  and {len(items) - SHOWN} more"] if len(items) > SHOWN else [])] if items else []
