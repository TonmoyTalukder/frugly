"""What the graph says about requests over HTTP, here and in the other repositories named with `frugly graph --with`.

Each repository keeps its own graph. A question that meets a request or a route looks into the others at that moment.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import answers, routes
from .graph import Graph, build, is_test

SHOWN = 20
_PATH = re.compile(r"(?:(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+)?/[^\s]*", re.I)


def others(graph: Graph) -> list[Graph]:
    """The graphs of the other repositories, as their files are now."""
    if graph.near is None:
        graph.near = [found for folder in routes.others(graph.root) if (found := build(folder))]
    return graph.near


def _ways(graph: Graph, sides: tuple[str, ...], number: int | None = None) -> list[tuple]:
    """(side, method, path, definition, line)."""
    marks = ",".join("?" * len(sides))
    return graph.db.execute(
        f"SELECT side, method, path, def, line FROM ways WHERE side IN ({marks})" + (" AND def=?" if number else ""),
        (*sides, number) if number else sides).fetchall()


def _table(graph: Graph) -> routes.Table:
    if graph.table is None:
        graph.table = routes.Table([(m, p, d) for _, m, p, d, _ in _ways(graph, ("serves",))])
    return graph.table


def _incoming(graph: Graph) -> dict[int, list[tuple]]:
    """The requests of the other repositories to each definition here: (graph, method, path, definition, line)."""
    if graph.incoming is None:
        graph.incoming = {}
        for other in others(graph):
            for _, method, path, source, line in _ways(other, ("asks",)):
                found = {d for _, _, d in _table(graph).find(method, path)[0]}
                if len(found) == 1:
                    graph.incoming.setdefault(found.pop(), []).append((other, method, path, source, line))
    return graph.incoming


def _say(method: str, path: str) -> str:
    return f"{method} {path}".strip()


def _from(graph: Graph, source: int, line: int) -> str:
    node = graph.node(source)
    if not node:
        return ""
    inside = answers._full(node["name"], node["parent"])
    return f"{node['path']}:{line}" + (f" ({inside})" if inside else "")


def _name(graph: Graph) -> str:
    return graph.root.name


def lines(graph: Graph, row: dict) -> list[str]:
    """What one definition requests and answers."""
    number = graph.number(row)
    mine = _ways(graph, ("serves", "requests", "asks"), number) if number else []
    if not mine:
        return []
    found = []
    serves = [_say(m, p) for side, m, p, _, _ in mine if side == "serves"]
    if serves:
        found.append(f"  answers: {', '.join(serves[:6])}")
        groups: dict[str, list[str]] = {}
        for other, _, _, source, line in _incoming(graph).get(number, ()):
            groups.setdefault(_name(other), []).append(_from(other, source, line))
        for name, places in groups.items():
            more = f", and {len(places) - SHOWN} more" if len(places) > SHOWN else ""
            found.append(f"  requested from {name} by {len(places)}: {', '.join(places[:SHOWN])}{more}")
        found += [f"  {text}" for text in _said(graph, {number})]
    for side, method, path, _, line in mine:
        if side == "serves":
            continue
        answer = [f"{answers._full(node['name'], node['parent'])} "
                  f"{'' if place is graph else _name(place) + '/'}{answers.where(node)}"
                  for place, node in ends(graph, method, path, side)]
        if answer:
            found.append(f"  requests {_say(method, path)} (line {line}): {'; '.join(answer[:4])}")
        elif others(graph):
            found.append(f"  requests {_say(method, path)} (line {line}): no such route here or in "
                         f"{', '.join(map(_name, others(graph)))}")
    return found


def _said(graph: Graph, numbers: set[int]) -> list[str]:
    """Where the path of a route stands as text, such as `<Select url="/api/shops">`: something else requests it."""
    found = []
    for place in (graph, *others(graph)):
        near = [_from(place, source, line) for _, _, path, source, line in _ways(place, ("said",))
                if (fit := _table(graph).find("", path))[1] and any(d in numbers for _, _, d in fit[0])]
        if near:
            more = f", and {len(near) - SHOWN} more" if len(near) > SHOWN else ""
            lead = "" if place is graph else f"in {_name(place)}, "
            found.append(f"{lead}the path is also named as text, perhaps to request it. "
                         f"Look at: {', '.join(near[:SHOWN])}{more}")
    return found


def ends(graph: Graph, method: str, path: str, side: str) -> list[tuple[Graph, dict]]:
    """The definitions that answer a request, here or in another repository."""
    return [(place, node) for place in ([graph] if side == "requests" else others(graph))
            for number in dict.fromkeys(d for _, _, d in _table(place).find(method, path)[0])
            if (node := place.node(number))]


def asked(graph: Graph, number: int) -> list[tuple]:
    """The requests that one definition sends: (side, method, path, definition, line)."""
    return _ways(graph, ("requests", "asks"), number)


def answered(graph: Graph, text: str) -> list[tuple[Graph, dict]]:
    """The definitions that answer a path such as `GET /orders/7`, here first."""
    method, _, path = text.strip().rpartition(" ")
    table = [(place, _table(place).find(method.upper(), routes.clean(path))) for place in (graph, *others(graph))]
    return [(place, node) for place, (found, _) in table for number in dict.fromkeys(d for _, _, d in found)
            if (node := place.node(number))]


def reached(graph: Graph, rows: list[dict], depth: int) -> list[str]:
    """What a change here reaches in the other repositories, through the routes that these definitions answer."""
    numbers = [n for r in rows if (n := graph.number(r))]
    numbers = [n for n in numbers if _ways(graph, ("serves",), n)]
    if not numbers:
        return []
    groups: dict[str, tuple[Graph, dict]] = {}
    for number in numbers:
        for other, method, path, source, _ in _incoming(graph).get(number, ()):
            node = other.node(source)
            if node:
                groups.setdefault(_name(other), (other, {}))[1][node["path"], node["line"]] = (node, _say(method, path))
    found = []
    for name, (other, places) in groups.items():
        found.append(f"in {name}, over HTTP: {len(places)} places")
        found += [f"  {node['path']}:{node['line']} {node['name']}: {path}"
                  for node, path in list(places.values())[:SHOWN]]
        if len(places) > SHOWN:
            found.append(f"  and {len(places) - SHOWN} more")
        starts = [node for node, _ in places.values() if node["kind"] == "func" and not is_test(node["path"])]
        # A route of the frontend that only hands the request on is no step of its own.
        handed = any(_ways(other, ("serves",), n) for node in starts if (n := other.number(node)))
        steps = answers._steps(other, starts, depth + handed, SHOWN)[0] if starts else []
        found += [f"  {text}" for text in steps]
    return found + _said(graph, set(numbers))


def is_path(words: list[str]) -> bool:
    return bool(_PATH.fullmatch(" ".join(words)))


def by_path(graph: Graph, words: list[str]) -> list[str]:
    """Who answers a path, and who requests it."""
    method, _, path = " ".join(words).rpartition(" ")
    method, path = method.upper(), routes.clean(path)
    found = []
    for place in (graph, *others(graph)):
        lead = "" if place is graph else f"{_name(place)}/"
        table = routes.Table([(method, path, None)])
        for side, verb, way, number, line in _ways(place, ("serves", "requests", "asks", "said")):
            whole = routes.key(way) == routes.key(path) or (
                side == "serves" and routes.Table([(verb, way, 1)]).find(method, path)[1]) or (
                side != "serves" and table.find(verb if method else "", way)[1])
            if whole and (not method or verb in (method, "")):
                node = place.node(number)
                if node and side == "serves":
                    found.append((0, f"  {_say(verb, way)} is answered by "
                                     f"{answers._full(node['name'], node['parent'])} {lead}{answers.where(node)}"))
                elif node and side == "said":
                    found.append((2, f"  {way} is named as text in {lead}{_from(place, number, line)}"))
                elif node:
                    found.append((1, f"  {_say(verb, way)} is requested by {lead}{_from(place, number, line)}"))
    if not found:
        return [f"no route and no request with {_say(method, path)}"]
    lines = [text for _, text in sorted(dict.fromkeys(found), key=lambda f: f[0])]
    return lines[:60] + ([f"  and {len(lines) - 60} more"] if len(lines) > 60 else [])


def about(graph: Graph) -> list[str]:
    """How the requests of this repository and of the others fit together."""
    near, lines = others(graph), []
    if not near:
        return ["no other repository is named. To name one: frugly graph --with ../backend"]
    for place in (graph, *near):
        count = {side: len(_ways(place, (side,))) for side in ("serves", "requests", "asks")}
        lines.append(f"{_name(place)}: {count['serves']} routes, {count['requests']} requests to itself, "
                     f"{count['asks']} to another server")
    for place in (graph, *near):
        rest = [g for g in (graph, *near) if g is not place]
        fits, lost = 0, []
        for _, method, path, source, line in _ways(place, ("asks",)):
            node = place.node(source)
            if not node or is_test(node["path"]):
                continue
            if any(_table(g).find(method, path)[0] for g in rest):
                fits += 1
            else:
                lost.append(f"  {_say(method, path)}  {node['path']}:{line}")
        if fits or lost:
            lines.append(f"{_name(place)}: {fits} requests outside of tests have a route in "
                         f"{', '.join(map(_name, rest))}, {len(lost)} have none" + (":" if lost else ""))
            lines += sorted(lost)[:SHOWN] + ([f"  and {len(lost) - SHOWN} more"] if len(lost) > SHOWN else [])
    return lines


def command(root: Path, add: list[str], drop: list[str]) -> tuple[list[str], int]:
    """`--with` and `--without`: which repositories belong to this one. Nothing in them changes."""
    kept, lines = routes.others(root), []
    for name in add:
        folder = Path(os.path.abspath(os.path.expanduser(name))).resolve()
        if not (folder / ".git").exists():
            return [f"{name}: it is no repository, because it has no .git"], 2
        if folder == root.resolve():
            return [f"{name}: it is this repository"], 2
        kept.append(folder)
    for name in drop:
        folder = Path(os.path.abspath(os.path.expanduser(name))).resolve()
        lines.append(f"{name}: {'forgotten' if folder in kept else 'it was not named'}")
        kept = [k for k in kept if k != folder]
    if add or drop:
        routes.keep(root, list(dict.fromkeys(kept)))
    return lines, 0
