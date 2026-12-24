"""What `frugly graph` prints: the map of a project, one name, a path between two, and what a change reaches.

The answers are short on purpose. Each line names a file and its lines, so the agent opens that range next.
"""
from __future__ import annotations

import os
import re
import time
from collections import Counter

from . import documents, knowledge, structure
from .graph import LANGUAGES, Graph, _full, is_test, subwords
from .syntax import ENDINGS

MOST = 12
WIDE = 200  # how many definitions `affected` follows to the next step
LINKS = 40  # when one name is asked: a list that is cut makes the agent search again


_NAME = re.compile(r"[\w$.:#>?!-]+|\S+\.\w+:[\w$.#]+")  # `create`, `Orders.create`, `app/[id]/orders.ts:create`


def where(row: dict) -> str:
    return f"{row['path']}:{row['line']}" + (f"-{row['last']}" if row.get("last", row["line"]) > row["line"] else "")


def _title(row: dict) -> str:
    return f"{_full(row['name'], row['parent'])} ({row['kind']})"


def _users(graph: Graph, row: dict, rows: list[dict], most: int, known: set[tuple] = frozenset()) -> list[str]:
    users, _files = graph.users(row)
    lines = []
    if graph.meta("linked") == "1":  # leave out what a named link explains, to this definition or to another one
        others = {(e["path"], e["line"] if e["name"] else 0) for r in graph.defs(row["name"])
                  if (r["path"], r["line"]) != (row["path"], row["line"]) for e in graph.edges(r)}
        docs = {(e["path"], e["line"]) for e in graph.edges(row) if e["link"] == "mentions"}
        if known and knowledge.plain(row["name"]):
            return []  # `load` stands in many places that mean something else
        users = [u for u in users if not {(u["path"], u["first"])} & (known | others | docs)]
        if not users:
            return [] if known else ["  used by: nothing found"]
        if _parsed(graph) and (knowledge.plain(row["name"]) or len(rows) > 6):
            return [f"  used by: nothing certain. {len(users)} places hold this name and can mean something else"]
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
    most = 4 if known else most  # the named links are the answer, this is only the rest
    shown = [f"{u['path']}:{u['line']}" + (f" ({u['inside']})" if u["inside"] else "") for u in users[:most]]
    more = f", and {len(users) - most} more" if len(users) > most else ""
    return [f"  {'also named in' if known else 'used by'} {len(users)} places: " + ", ".join(shown) + more, *lines]


def _place(row: dict) -> str:
    """The line where the link stands, and what it stands in."""
    inside = _full(row["name"], row["parent"]) if row["name"] else ""
    return f"{row['path']}:{row['at']}" + (f" ({inside})" if inside else "")


def _links(graph: Graph, row: dict, most: int) -> tuple[list[str], set[tuple]]:
    """The links to a definition by their names, and the places that they explain."""
    lines, known = [], set()
    groups: dict[tuple, list[dict]] = {}
    for edge in graph.edges(row):
        if edge["link"] != "mentions":
            groups.setdefault((edge["link"], edge["sure"]), []).append(edge)
            known.add((edge["path"], edge["line"] if edge["name"] else 0))
    for (link, sure), found in groups.items():
        found.sort(key=lambda e: (is_test(e["path"]), e["path"] != row["path"], e["path"], e["at"]))
        lines.append(f"  {'' if sure else 'likely '}{knowledge.SAY[link][1]} {len(found)}: "
                     + ", ".join(_place(e) for e in found[:most])
                     + (f", and {len(found) - most} more" if len(found) > most else ""))
    return lines, known


def _above(graph: Graph, row: dict) -> list[dict]:
    """The same method in what the type implements or inherits: calls often go there."""
    found = []
    if row["parent"] and graph.meta("linked") == "1":
        for holder in graph.defs(row["parent"]):
            for up in graph.edges(holder, out=True):
                if up["link"] in ("implements", "inherits") and holder["path"] == row["path"]:
                    found += [same for same in graph.defs(f"{up['name']}.{row['name']}")
                              if same["path"] == up["path"] and same["parent"] == up["name"]]
    return found


def _by_use(graph: Graph, name: str) -> list[dict]:
    """The definitions of a name. The ones that the code surely uses come first."""
    rows = [r for r in graph.defs(name) if r["kind"] != "section"]
    count = {(r["path"], r["line"]): graph.weight(r) for r in rows}
    return sorted(rows, key=lambda r: (
        is_test(r["path"]), -count[r["path"], r["line"]], r["kind"] == "value", r["path"]))


def _reasons(graph: Graph, row: dict, most: int = 3) -> list[str]:
    found = graph.why(row["path"], max(1, row["line"] - 3), row["last"])
    return [f"  note {row['path']}:{line} {text[:160]}" for line, text in found[:most]]


def explain(graph: Graph, name: str, most: int = MOST) -> list[str]:
    rows = _by_use(graph, name)
    if not rows:
        return []
    lines, long = [], LINKS if most == MOST else most
    for row in rows[:3 if len(rows) <= 6 else 1]:
        lines.append(f"{_title(row)}  {where(row)}")
        named, known = _links(graph, row, long)
        lines += named
        for same in _above(graph, row):
            more, places = _links(graph, same, long)
            title = _full(same["name"], same["parent"])
            lines += [f"  as {title}, {text.strip()}" for text in more if "called by" in text]
            known |= places
        lines += _users(graph, row, rows, most, known)
        calls = graph.calls(row) if row["kind"] == "func" else []
        if calls:
            lines.append("  calls: " + ", ".join(f"{_full(c['name'], c['parent'])} {where(c)}" for c in calls[:most]))
        lines += _reasons(graph, row)
        about = [e for e in graph.edges(row) if e["link"] == "mentions" and e["kind"] != "page"]
        if about:
            lines.append("  described in: " + ", ".join(
                f"{e['path']}:{e['at']}" + (f" ({e['name']})" if e["name"] else "") for e in about[:4])
                + (f", and {len(about) - 4} more" if len(about) > 4 else ""))
    rest = rows[3 if len(rows) <= 6 else 1:]
    if rest:
        lines.append(f"also defined in {len(rest)} other places: " + ", ".join(
            f"{_full(r['name'], r['parent'])} {where(r)}" + (f" (used {n} times)" if (n := graph.weight(r)) else "")
            for r in rest[:most]) + (", ..." if len(rest) > most else ""))
        lines.append(f"for one of them: `{rest[0]['path']}:{rest[0]['name']}`")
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


def _parsed(graph: Graph) -> bool:
    return graph.meta("reader") not in (None, "", "patterns")


def _reached(graph: Graph, row: dict, first: bool = True) -> tuple[list[dict], list[dict]]:
    """The places to look at when this changes, and places that hold the name but can mean something else.

    A method of an interface is called for the types that implement it."""
    links = [e for e in graph.edges(row) if e["link"] != "mentions"]
    for same in _above(graph, row):
        links += [e for e in graph.edges(same) if e["link"] == "calls"]
    found = [{"path": e["path"], "line": e["at"], "inside": e["name"]} for e in links]
    certain = row["kind"] == "func" and _parsed(graph)
    if found and (knowledge.plain(row["name"]) or (certain and not first)):
        return found, []
    known = {(e["path"], e["line"]) for e in links}
    for other in graph.defs(row["name"]) if graph.meta("linked") == "1" else ():
        if (other["path"], other["line"]) != (row["path"], row["line"]):
            known |= {(e["path"], e["line"]) for e in graph.edges(other)}
    rest = [u for u in graph.users(row)[0] if (u["path"], u["first"]) not in known]
    if not certain:
        return found + rest, []
    read = [u for u in rest if os.path.splitext(u["path"])[1].lower() in ENDINGS]  # the parser saw no call there
    return found + [u for u in rest if u not in read], read


def affected(graph: Graph, name: str, depth: int = 2, most: int = 60) -> list[str]:
    """What uses a definition, and what uses that: the places to check after a change."""
    rows = _by_use(graph, name)
    if not rows:
        return []
    lines, seen = [f"{_title(rows[0])}  {where(rows[0])}"], {(rows[0]["path"], rows[0]["line"])}
    if len(rows) > 1:
        lines.append(f"  not this one: {', '.join(where(r) for r in rows[1:7])}{', ...' if len(rows) > 7 else ''}. "
                     f"To ask for it: `{rows[1]['path']}:{rows[1]['name']}`")
    level, certain = rows[:1], _parsed(graph)
    for step in range(1, depth + 1):
        found, after, unsure = [], [], []
        for row in level:
            sure, maybe = _reached(graph, row, step == 1)
            unsure += maybe
            for user in sure:
                # an inner function, and the one around it: who calls that one is reached too
                for line, last, inner, parent, kind in reversed(graph.spans(user["path"])):
                    if line <= user["line"] <= last and kind == "func":
                        key = (user["path"], line)
                        if key not in seen:
                            seen.add(key)
                            item = {"name": inner, "parent": parent, "kind": kind, "path": user["path"],
                                    "line": line, "last": last}
                            found.append(item)
                            if not is_test(user["path"]) and (certain or len(graph.defs(inner)) <= 3):
                                after.append(item)
        users = {f["path"] for f in found}
        unsure = [u for u in unsure if u["inside"] or u["path"] not in users]  # not the import of a file that calls it
        if step == 1 and unsure:
            names = [f"{u['path']}:{u['line']}" + (f" ({u['inside']})" if u["inside"] else "") for u in unsure]
            more = f", and {len(names) - MOST} more" if len(names) > MOST else ""
            lines.append(f"  no call, but the name stands in {len(names)} more places (passed on, or something else), "
                         f"not followed: {', '.join(names[:MOST])}{more}")
        if not found:
            break
        tests = sum(is_test(f["path"]) for f in found)
        code = [f for f in found if not is_test(f["path"])]
        lines.append(f"step {step}: {len(code)} in the code, {tests} in tests")
        files: dict[str, list[str]] = {}
        for f in code:
            files.setdefault(f["path"], []).append(f"{_full(f['name'], f['parent'])} {f['line']}-{f['last']}")
        lines += [f"  {path}: {', '.join(names)}" for path, names in list(files.items())[:most]]
        if len(files) > most:
            lines.append(f"  and {len(files) - most} more files")
        checks = sorted({f["path"] for f in found if is_test(f["path"])})
        if checks:
            more = f", and {len(checks) - 20} more" if len(checks) > 20 else ""
            lines.append(f"  tests: {', '.join(checks[:20])}{more}")
        level = after[:WIDE]
        if len(after) > WIDE and step < depth:
            lines.append(f"  the next step follows only {WIDE} of these {len(after)}")
    return lines


def overview(graph: Graph) -> list[str]:
    """The map: areas, the files that most others use, and circles of imports."""
    count = graph.counts()
    built = graph.meta("built")
    age = f", read {int((time.time() - int(built)) // 60)} min ago" if built else ""
    reader = "a real parser" if (graph.meta("reader") or "patterns") != "patterns" else "patterns"
    lines = [f"{count['files']} files, {count['defs']} definitions, {count['edges']} named links, "
             f"read with {reader}{age}"]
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
        found = explain(graph, word, 8 if len(words) > 1 else MOST) if _NAME.fullmatch(word) else []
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
