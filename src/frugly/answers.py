"""What `frugly graph` prints: the map of a project, one name, a path between two, and what a change reaches.

The answers are short on purpose. Each line names a file and its lines, so the agent opens that range next.
"""
from __future__ import annotations

import os
import re
import time
from collections import Counter

from . import documents, structure
from .graph import LANGUAGES, Graph, _full, is_test, subwords

MOST = 12


def where(row: dict) -> str:
    return f"{row['path']}:{row['line']}" + (f"-{row['last']}" if row.get("last", row["line"]) > row["line"] else "")


def _title(row: dict) -> str:
    return f"{_full(row['name'], row['parent'])} ({row['kind']})"


def _users(graph: Graph, row: dict, rows: list[dict], most: int) -> list[str]:
    users, _files = graph.users(row)
    lines = []
    if len(rows) > 1:
        # The name has several definitions: which one a place means is only sure when it imports the file.
        linked = graph.importers(row["path"])
        near = [u for u in users if u["path"] == row["path"] or u["path"] in linked
                or os.path.dirname(u["path"]) == os.path.dirname(row["path"])]
        unsure = len(users) - len(near)
        users = near
        if unsure:
            lines.append(f"  unclear: {unsure} more places use this name, for one of its {len(rows)} definitions")
    if not users:
        return ["  used by: nothing found", *lines]
    shown = [f"{u['path']}:{u['line']}" + (f" ({u['inside']})" if u["inside"] else "") for u in users[:most]]
    more = f", and {len(users) - most} more" if len(users) > most else ""
    return [f"  used by {len(users)} places: " + ", ".join(shown) + more, *lines]


def explain(graph: Graph, name: str, most: int = MOST) -> list[str]:
    rows = [r for r in graph.defs(name) if r["kind"] != "section"]
    if not rows:
        return []
    rows.sort(key=lambda r: (is_test(r["path"]), r["kind"] == "value", r["path"]))
    lines = []
    for row in rows[:3 if len(rows) <= 6 else 1]:
        lines.append(f"{_title(row)}  {where(row)}")
        lines += _users(graph, row, rows, most)
        calls = graph.calls(row) if row["kind"] == "func" else []
        if calls:
            lines.append("  calls: " + ", ".join(f"{_full(c['name'], c['parent'])} {where(c)}" for c in calls[:most]))
    rest = rows[3 if len(rows) <= 6 else 1:]
    if rest:
        lines.append(f"also defined in {len(rest)} other places: " + ", ".join(
            f"{_full(r['name'], r['parent'])} {where(r)}" for r in rest[:most])
            + (", ..." if len(rest) > most else ""))
    return lines


def find(graph: Graph, words: list[str], most: int = 8) -> list[str]:
    """The definitions that fit a question in plain words."""
    asked = [w for text in words for w in subwords(text)]
    lines = []
    found = graph.matching(asked)
    for path in sorted(found, key=lambda p: -found[p] * (0.4 if is_test(p) else 1))[:most]:
        best = key_parts(graph, path, asked, 3)
        lines.append(path + (": " + ", ".join(best) if best else ""))
    return lines


def key_parts(graph: Graph, path: str, words: list[str], most: int = 3, names: tuple = ()) -> list[str]:
    """The definitions in a file that fit best, with their lines."""
    from .graph import stem

    want = {stem(w) for w in words}
    scored = []
    for line, last, name, parent, kind in graph.spans(path):
        if kind == "value" and name not in names:
            continue
        score = 5 * (name in names) + len(want & {stem(w) for w in subwords(name)})
        if score:
            scored.append((-score, line, f"{_full(name, parent) if kind != 'section' else name} {line}-{last}"))
    return [text for _, _, text in sorted(scored)[:most]]


def path_between(graph: Graph, start: str, goal: str, most: int = 400) -> list[str]:
    """The shortest way from one definition to another through what each one uses."""
    for a, b in ((start, goal), (goal, start)):
        first, last = graph.defs(a), {(r["path"], r["line"]) for r in graph.defs(b)}
        if not first or not last:
            return [f"not found: {start if not graph.defs(start) else goal}"]
        came: dict[tuple, tuple | None] = {(r["path"], r["line"]): None for r in first}
        rows = {(r["path"], r["line"]): r for r in first}
        queue = list(came)
        for key in queue:
            if key in last:
                steps, at = [], key
                while at:
                    steps.append(f"{_title(rows[at])}  {where(rows[at])}")
                    at = came[at]
                return [("  " * i) + s for i, s in enumerate(reversed(steps))]
            if len(came) > most:
                break
            for row in graph.calls(rows[key]) if rows[key]["kind"] == "func" else ():
                new = (row["path"], row["line"])
                if new not in came:
                    came[new], rows[new] = key, row
                    queue.append(new)
    return [f"no way found from {start} to {goal}, in either direction"]


def affected(graph: Graph, name: str, depth: int = 2, most: int = 30) -> list[str]:
    """What uses a definition, and what uses that: the places to check after a change."""
    rows = [r for r in graph.defs(name) if r["kind"] != "section"]
    if not rows:
        return []
    lines, seen = [f"{_title(rows[0])}  {where(rows[0])}"], {(r["path"], r["line"]) for r in rows}
    level = rows[:3]
    for step in range(1, depth + 1):
        found, after = [], []
        for row in level:
            for user in graph.users(row)[0]:
                for line, last, inner, parent, kind in reversed(graph.spans(user["path"])):
                    if line <= user["line"] <= last and kind == "func":
                        key = (user["path"], line)
                        if key not in seen:
                            seen.add(key)
                            item = {"name": inner, "parent": parent, "kind": kind, "path": user["path"],
                                    "line": line, "last": last}
                            found.append(item)
                            if not is_test(user["path"]) and len(graph.defs(inner)) <= 3:
                                after.append(item)
                        break
        if not found:
            break
        tests = sum(is_test(f["path"]) for f in found)
        code = [f for f in found if not is_test(f["path"])]
        lines.append(f"step {step}: {len(code)} in the code, {tests} in tests")
        lines += [f"  {_full(f['name'], f['parent'])}  {where(f)}" for f in code[:most // depth]]
        if tests:
            lines.append("  tests: " + ", ".join(sorted({f["path"] for f in found if is_test(f["path"])})[:6]))
        level = after[:20]
    return lines


def overview(graph: Graph) -> list[str]:
    """The map: areas, the files that most others use, and circles of imports."""
    count = graph.counts()
    built = graph.meta("built")
    age = f", read {int((time.time() - int(built)) // 60)} min ago" if built else ""
    lines = [f"{count['files']} files, {count['defs']} definitions{age}"]
    db = graph.db
    groups: dict[int, list[str]] = {}
    for area, path in db.execute("SELECT a.area, f.path FROM areas a JOIN files f ON f.id = a.file"):
        groups.setdefault(area, []).append(path)
    used = dict(db.execute("SELECT f.path, COUNT(*) FROM links l JOIN files f ON f.id = l.target "
                           "WHERE l.sure = 2 GROUP BY l.target"))
    big = sorted((g for g in groups.values() if len(g) > 2), key=len, reverse=True)
    if big:
        lines.append("areas:")
        for group in big[:MOST]:
            folders = Counter("/".join(p.split("/")[:-1][:3]) or "." for p in group)
            top = sorted(group, key=lambda p: -used.get(p, 0))[:3]
            places = ", ".join(folder for folder, _ in folders.most_common(2))
            lines.append(f"  {len(group)} files in {places}; start at {', '.join(top)}")
    hubs = [(p, n) for p, n in sorted(used.items(), key=lambda x: -x[1])
            if not is_test(p) and LANGUAGES[os.path.splitext(p)[1].lower()] != "docs"][:8]
    if hubs:
        lines.append("most used: " + ", ".join(f"{p} ({n} files)" for p, n in hubs))
    rounds = import_cycles(graph)
    if rounds:
        lines.append(f"circles of imports: {len(rounds)}")
        lines += ["  " + ", ".join(r[:6]) + (f" and {len(r) - 6} more" if len(r) > 6 else "") for r in rounds[:5]]
    return lines


def import_cycles(graph: Graph) -> list[list[str]]:
    edges = set()
    for a, b in graph.db.execute("SELECT f.path, t.path FROM links l JOIN files f ON f.id = l.file "
                                 "JOIN files t ON t.id = l.target WHERE l.sure > 0"):
        if a.endswith((".md", ".mdx")) or is_test(a) or is_test(b):
            continue
        if a.endswith(".go"):  # a package is a folder
            a, b = os.path.dirname(a) or ".", os.path.dirname(b) or "."
        edges.add((a, b))
    return structure.cycles(edges)


def answer(graph: Graph, words: list[str]) -> list[str]:
    """One name or several: each is explained. Other words are a question. Added documents answer too."""
    lines, rest = [], []
    for word in words:
        # several words in one argument are a question
        found = explain(graph, word, 8 if len(words) > 1 else MOST) if re.fullmatch(r"[\w$.:#>?!-]+", word) else []
        lines += found
        if found:
            lines += [f"  in documents: {documents.line(row)}" for row in documents.mentions(graph.root, word)]
        else:
            rest.append(word)
    if rest:
        asked, found, pages = " ".join(rest), find(graph, rest), documents.find(graph.root, rest)
        if found:
            lines += [f"files that fit {asked!r}:", *(f"  {x}" for x in found)]
        if pages:
            lines += ["documents that fit, with the lines of their text:", *(f"  {documents.line(p)}" for p in pages)]
        if not found and not pages:
            lines.append(f"nothing found for {asked!r}")
    return lines
