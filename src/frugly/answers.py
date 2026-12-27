"""What `frugly graph` prints: the map of a project, one name, a path between two, and what a change reaches.

The answers are short on purpose. Each line names a file and its lines, so the agent opens that range next.
"""
from __future__ import annotations

import os
import re
import time
from collections import Counter

from . import across, documents, knowledge, ports, routes, structure
from .graph import LANGUAGES, SHARED, Graph, _full, is_test, subwords
from .syntax import reads

MOST = 12
WIDE = 200  # how many definitions `affected` follows to the next step
LINKS = 40  # when one name is asked: a list that is cut makes the agent search again


_NAME = re.compile(r"[\w$.:#>?!-]+|\S+\.\w+:[\w$.#]+")  # `create`, `Orders.create`, `app/[id]/orders.ts:create`


def where(row: dict) -> str:
    return f"{row['path']}:{row['line']}" + (f"-{row['last']}" if row.get("last", row["line"]) > row["line"] else "")


def _title(row: dict) -> str:
    return f"{_full(row['name'], row['parent'])} ({row['kind']})"


def _users(graph: Graph, row: dict, rows: list[dict], most: int) -> list[str]:
    """The places that hold a name, where the graph has no named links: a constant, or files that just changed."""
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
    return [f"  used by {len(users)} places: {_some(users, most)}", *lines]


def _spot(place: dict) -> str:
    return f"{place['path']}:{place['line']}" + (f" ({place['inside']})" if place["inside"] else "")


def _some(places: list[dict], most: int) -> str:
    more = f", and {len(places) - most} more" if len(places) > most else ""
    return ", ".join(_spot(p) for p in places[:most]) + more


def _check(graph: Graph, row: dict, known: bool, most: int = 8,
           found: tuple | None = None) -> list[str]:
    """What a text search finds beside the links, so that nobody has to search again, and no gap stays hidden."""
    calls, named, left = found or graph.loose(row)
    name, vague = row["name"], knowledge.plain(row["name"]) or len(graph.defs(row["name"])) > 1
    near = [c for c in calls if c["near"]] if vague else calls
    far, lines = len(calls) - len(near), [] if known else ["  used by: no certain link"]
    if near:
        many = vague and len(near) > most
        lines.append(f"  text search: {len(near)} more calls of {'a' if vague else 'this name,'} `{name}` without a "
                     f"link{', of an unknown type, such as' if many else '. Look at them:'} "
                     f"{_some(near, 3 if many else most)}")
    if far:
        lines.append(f"  text search: {far} calls of a `{name}` without a link in files that do not import this one")
    named = _named(graph, row, [n for n in named if n["near"]] if vague else named)
    if named:
        lines.append(f"  named without a call in {len(named)} places: {_some(named, most)}")
    if left:
        lines.append(f"  text search: {left} more files with this name were not read")
    if near or far or named or left:
        return lines
    return ["  text search: finds no other place"] if known else ["  used by: nothing found, also not by a text search"]


def _named(graph: Graph, row: dict, named: list[dict]) -> list[dict]:
    """The places that only name a definition, without those that cannot mean it."""
    if not _imported(row) or not (takers := graph.takers(row)):
        return named
    sees = set(graph.can_see([u["path"] for u in named], row["path"]))
    return [u for u in named if u["path"] in sees and u["path"] not in takers and (  # who imports it has its own line
        u["path"] != row["path"] or u["inside"])]


def _imported(row: dict) -> bool:
    return LANGUAGES[os.path.splitext(row["path"])[1].lower()] in ports.LANGUAGES


def _fakes(graph: Graph, row: dict, most: int = LINKS) -> list[str]:
    """The tests that have their own version of a definition, and so do not import it."""
    found = graph.mocks(row["path"]) & set(graph.files_with(row["name"])) if _imported(row) else set()
    found = sorted(found - set(graph.takers(row))) if found else []
    more = f", and {len(found) - most} more" if len(found) > most else ""
    return [f"  tests with their own version of it: {', '.join(found[:most])}{more}"] if found else []


def _place(row: dict) -> str:
    """The line where the link stands, and what it stands in."""
    inside = _full(row["name"], row["parent"]) if row["name"] else ""
    return f"{row['path']}:{row['at']}" + (f" ({inside})" if inside else "")


def _links(graph: Graph, row: dict, most: int) -> tuple[list[str], set[tuple]]:
    """The links to a definition by their names, and the places that they explain."""
    lines, known = [], set()
    groups: dict[tuple, list[dict]] = {}
    for edge in graph.edges(row):
        if edge["link"] not in ("mentions", "imports"):
            groups.setdefault((edge["link"], edge["sure"]), []).append(edge)
            known.add((edge["path"], edge["line"] if edge["name"] else 0))
    for (link, sure), found in groups.items():
        found.sort(key=lambda e: (is_test(e["path"]), e["path"] != row["path"], e["path"], e["at"]))
        lines.append(f"  {'' if sure else 'likely '}{knowledge.SAY[link][1]} {len(found)}: "
                     + ", ".join(_place(e) for e in found[:most])
                     + (f", and {len(found) - most} more" if len(found) > most else ""))
    return lines, known


def _taken(graph: Graph, row: dict, known: set[tuple], files: bool = False) -> list[dict]:
    """Where the files that import a definition use it, beside the `known` places: (path, line of the function).

    A constant, or a function that is no more than named, has no call that a link could show. With `files`, a file with
    a known place is left out as a whole."""
    found, skip = [], {path for path, _ in known} if files else set()
    for path, (line, name) in sorted(graph.takers(row).items()):
        if path in skip:
            continue
        places = graph.places(path, name, line)
        if not places and path not in {p for p, _ in known}:  # imported and not used, or passed on
            places = [{"path": path, "line": line, "inside": "", "first": 0}]
        found += [{**p, "link": "imports"} for p in places if (path, p["first"]) not in known]
    return found


def _above(graph: Graph, row: dict) -> list[dict]:
    """The same method in what the type implements or inherits: calls often go there."""
    found = []
    if row["parent"] and graph.meta("linked") == "1":
        # In Go, a type and its methods can stand in different files of one folder.
        near = os.path.dirname if row["path"].endswith(".go") else str
        for holder in graph.defs(row["parent"]):
            if near(holder["path"]) != near(row["path"]):
                continue
            for up in graph.edges(holder, out=True):
                if up["link"] in ("implements", "inherits"):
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
        if row["kind"] != "value":
            more = _taken(graph, row, {(p, 0) for p, _ in known}, files=True)
            lines += [f"  imported by {len(more)} more places without a link: {_some(more, long)}"] if more else []
            known |= {(p["path"], 0) for p in more}
        rest = _users(graph, row, rows, most) if row["kind"] == "value" or graph.meta("linked") != "1" else \
            _check(graph, row, bool(known), most if row["kind"] == "func" else long)
        lines += [text for text in rest if text not in lines or "text search" not in text]
        lines += _fakes(graph, row, most)
        lines += across.lines(graph, row) if row["kind"] == "func" else []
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


def _reached(graph: Graph, row: dict, first: bool = True) -> list[dict]:
    """The places to look at when this changes.

    A method of an interface is called for the types that implement it."""
    links = [e for e in graph.edges(row) if e["link"] not in ("mentions", "imports")]
    for same in _above(graph, row):
        links += [e for e in graph.edges(same) if e["link"] == "calls"]
    found = [{"path": e["path"], "line": e["at"], "inside": e["name"], "link": e["link"]} for e in links]
    certain = row["kind"] == "func" and _parsed(graph)
    around = {(e["path"], s[0]) for e in found for s in graph.spans(e["path"]) if s[0] <= e["line"] <= s[1]}
    found += _taken(graph, row, around | {(e["path"], 0) for e in found}, files=not first)
    if found and (knowledge.plain(row["name"]) or (certain and not first)):
        return found
    known = {(e["path"], e["line"]) for e in links} | {(e["path"], e.get("first", -1)) for e in found}
    for other in graph.defs(row["name"]) if graph.meta("linked") == "1" else ():
        if (other["path"], other["line"]) != (row["path"], row["line"]):
            known |= {(e["path"], e["line"]) for e in graph.edges(other)}
    rest = [u for u in graph.users(row)[0] if (u["path"], u["first"]) not in known]
    # where a parser saw no call, the name means something else, or is passed on
    return found + [u for u in rest if not certain or not reads(os.path.splitext(u["path"])[1].lower())]


def affected(graph: Graph, name: str, depth: int = 2, most: int = 60) -> list[str]:
    """What uses a definition, and what uses that: the places to check after a change."""
    rows = _by_use(graph, name)
    if not rows:
        return []
    lines = [f"{_title(rows[0])}  {where(rows[0])}"]
    if len(rows) > 1:
        lines.append(f"  not this one: {', '.join(where(r) for r in rows[1:7])}{', ...' if len(rows) > 7 else ''}. "
                     f"To ask for it: `{rows[1]['path']}:{rows[1]['name']}`")
    steps, _, reached = _steps(graph, rows[:1], depth, most)
    return lines + steps + across.reached(graph, reached, depth)


def _steps(graph: Graph, start: list[dict], depth: int, most: int) -> tuple[list[str], dict[tuple, set], list[dict]]:
    """What these definitions reach, step by step, the tests that reach each of them, and all that is reached."""
    # What a request reaches is a group of its own, unless the question is about a route.
    apart = {"passes"} if any(row["name"] in routes.VERBS for row in start) else {"passes", "requests"}
    lines: list[str] = []
    level, certain, everything = start, _parsed(graph), [*start]
    # What was reached, and whether calls alone lead there. Who registers a handler for a route calls nothing.
    seen = {(row["path"], row["line"]): True for row in start}
    callers: dict[tuple, set[tuple]] = {}  # a definition, and what calls it
    checked: dict[tuple, set[str]] = {}    # a definition, and the tests that call it
    for step in range(1, depth + 1):
        found, open_calls = {}, {}
        bare: dict[tuple, set[int]] = {}  # calls that stand in no function, such as `const save = handler(orders)`
        for row in level:
            mine = (row["path"], row["line"])
            sure = _reached(graph, row, step == 1)
            if row["name"] in routes.VERBS:  # `GET` of a route file: the framework calls it, and the word is everywhere
                pass
            elif step == 1 and len(start) == 1:
                lines += _beside(graph, row, sure)
            else:
                open_calls |= {(c["path"], c["line"]): {**c, "name": row["name"]} for c in _open(graph, row)}
            for user in sure:
                called = seen[mine] and user.get("link") not in apart and (
                    user.get("link") != "imports" or row["kind"] != "func")
                if not any(s[0] <= user["line"] <= s[1] and s[4] == "func" for s in graph.spans(user["path"])):
                    if user.get("link") in (None, "inherits", "implements"):
                        continue  # only the text says it (it can be an import), or it is a type and no call
                    if is_test(user["path"]):
                        checked.setdefault(mine, set()).add(user["path"])
                    if (user["path"], 0) not in seen or (called and not seen[user["path"], 0]):
                        bare.setdefault((user["path"], called), set()).add(user["line"])
                    continue
                # an inner function, and the one around it: who calls that one is reached too
                for line, last, inner, parent, kind in reversed(graph.spans(user["path"])):
                    key = (user["path"], line)
                    if not line <= user["line"] <= last or kind != "func":
                        continue
                    if is_test(user["path"]):
                        checked.setdefault(mine, set()).add(user["path"])
                    else:
                        callers.setdefault(mine, set()).add(key)
                    if key not in seen or (called and not seen[key]):  # a call counts more, also when it comes later
                        seen[key] = called
                        found[key] = {"name": inner, "parent": parent, "kind": kind, "path": user["path"],
                                      "line": line, "last": last}
        if open_calls:
            lines.append(f"  text search: {len(open_calls)} more calls of the names in this step have no link, and are "
                         "not followed: " + ", ".join(f"{c['name']} {c['path']}:{c['line']}"
                                                  for c in list(open_calls.values())[:MOST])
                         + (f", and {len(open_calls) - MOST} more" if len(open_calls) > MOST else ""))
        if not found and not bare:
            break
        everything += found.values()
        for path, called in bare:
            seen[path, 0] = called or seen.get((path, 0), False)
        for called in (True, False):
            rows = [f for key, f in found.items() if seen[key] == called]
            outside = {path: at for (path, how), at in bare.items() if how == called and seen[path, 0] == called}
            if called or rows or outside:
                lines += _step(f"step {step}{'' if called else OTHER}", rows, outside, most)
        after = [f for _, f in sorted(found.items(), key=lambda item: not seen[item[0]])
                 if not is_test(f["path"]) and (certain or len(graph.defs(f["name"])) <= 3)]
        level = after[:WIDE]
        if len(after) > WIDE and step < depth:
            lines.append(f"  the next step follows only {WIDE} of these {len(after)}")
    tested = {}
    for row in start:
        way = [(row["path"], row["line"])]
        for key in way:
            way += callers.get(key, set()) - set(way)
        tested[way[0]] = set().union(*(checked.get(key, set()) for key in way))
    return lines, tested, everything


# The heading of the places where a function is not called, and of what calls those places.
OTHER = ", not by calls alone (handed on, only named, or requested over HTTP)"


def _step(title: str, rows: list[dict], outside: dict[str, set[int]], most: int) -> list[str]:
    """One step: the functions in each file, the calls that stand in no function, and the tests."""
    code = [f for f in rows if not is_test(f["path"])]
    bare = [path for path in outside if not is_test(path)]
    tests = sorted({f["path"] for f in rows if is_test(f["path"])} | {path for path in outside if is_test(path)})
    lines = [f"{title}: {len(code) + len(bare)} in the code, "
             f"{len(rows) - len(code) + len(outside) - len(bare)} in tests"]
    files: dict[str, list[str]] = {}
    for f in code:
        files.setdefault(f["path"], []).append(f"{_full(f['name'], f['parent'])} {f['line']}-{f['last']}")
    for path in bare:
        at = ", ".join(str(n) for n in sorted(outside[path])[:4])
        files.setdefault(path, []).append(f"line {at}, in no function")
    lines += [f"  {path}: {', '.join(names)}" for path, names in list(files.items())[:most]]
    if len(files) > most:
        lines.append(f"  and {len(files) - most} more files")
    if tests:
        more = f", and {len(tests) - LINKS} more" if len(tests) > LINKS else ""
        lines.append(f"  tests: {', '.join(tests[:LINKS])}{more}")
    return lines


def _open(graph: Graph, row: dict) -> list[dict]:
    """Calls of this name that got no link, in files that import this one or stand next to it."""
    if knowledge.plain(row["name"]) or len(graph.defs(row["name"])) > 1:
        return []
    return [c for c in graph.loose(row)[0] if c["near"]]


def _beside(graph: Graph, row: dict, sure: list[dict]) -> list[str]:
    """The places that hold the name of what changes, and that the steps do not follow."""
    if row["kind"] != "func" or not _parsed(graph):
        return _fakes(graph, row)  # there every place with the name is followed
    calls, named, left = graph.loose(row)
    lines = _check(graph, row, True, 40, found=(calls, [], left))
    files, reached = {u["path"] for u in sure}, {(u["path"], u["inside"].rpartition(".")[2]) for u in sure}
    vague = knowledge.plain(row["name"]) or len(graph.defs(row["name"])) > 1
    named = _named(graph, row, named)
    named = [u for u in named if (u["near"] or not vague) and (  # not in a function that is followed, nor its import
        (u["path"], u["inside"].rpartition(".")[2]) not in reached if u["inside"] else u["path"] not in files)]
    if named:
        lines = [t for t in lines if "finds no other" not in t]
        lines.append(f"  no call, but the name stands in {len(named)} more places (passed on, or something else), "
                     f"not followed: {_some(named, MOST)}")
    return lines + _fakes(graph, row)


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
    shared = groups.pop(SHARED, [])
    big = sorted((g for g in groups.values() if len(g) > 2), key=len, reverse=True)
    if big:
        lines.append("areas:")
        topics = structure.Topics([p for g in groups.values() for p in g])
        for group in big[:MOST]:
            folders = Counter("/".join(p.split("/")[:-1][:3]) or "." for p in group)
            top = sorted(group, key=lambda p: -used.get(p, 0))[:3]
            places = ", ".join(folder for folder, _ in folders.most_common(2))
            about = f" about {name}" if (name := topics.name(group)) else ""
            lines.append(f"  {len(group)} files{about} in {places}; start at {', '.join(top)}")
        if len(big) > MOST:
            lines.append(f"  and {len(big) - MOST} smaller ones")
    if shared:
        top = sorted(shared, key=lambda p: (-used.get(p, 0), p))[:3]
        lines.append(f"shared by many areas: {len(shared)} files, such as {', '.join(top)}")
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


def _beside_ideas(graph: Graph, pages: list[dict]) -> list[str]:
    """The code and the other ideas that belong to the ideas in this answer."""
    lines, all_ideas = [], documents.ideas_of(graph.root) if any(
        p["title"].startswith(documents.IDEA) for p in pages) else []
    for page in pages:
        idea = next((i for i in all_ideas if i["path"] == page["path"]
                     and page["at"].endswith(f":{i['line']}-{i['last']}")), None)
        if not idea:
            continue
        ends = [f"{c} {where(rows[0])}" for c in idea["code"] if (rows := graph.defs(c, exact=True))]
        ends += [f"{kind} {to}" for kind, to in idea["links"]]
        ends += [f"{i['name']} {kind} it" for i in all_ideas for kind, to in i["links"]
                 if to.lower() == idea["name"].lower()]
        if ends:
            lines.append(f"  {idea['name']}: {'; '.join(ends[:MOST])}")
    return ["what belongs to these ideas:", *lines] if lines else []


def answer(graph: Graph, words: list[str]) -> list[str]:
    """One name or several: each is explained. Other words are a question. Added documents answer too."""
    if across.is_path(words):
        return across.by_path(graph, words)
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
            lines += _beside_ideas(graph, pages)
        if not found and not pages:
            lines.append(f"nothing found for {asked!r}")
    return lines
