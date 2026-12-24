"""A drawing of what one definition calls, as text for Mermaid. GitHub, GitLab and many editors draw it."""
from __future__ import annotations

from . import across, answers
from .graph import Graph, is_test

MOST = 40  # boxes in one drawing: more is hard to read


def _safe(text: str) -> str:
    """A label must not end early, and it must not be read as HTML."""
    for sign, code in (("#", "#35;"), ('"', "#quot;"), ("<", "#lt;"), (">", "#gt;"), ("`", "#96;")):
        text = text.replace(sign, code)
    return " ".join(text.split())


def _requested(graph: Graph, row: dict) -> list[tuple[str, Graph, dict]]:
    """The functions that answer what this one requests over HTTP: (request, graph, row)."""
    number, found = graph.number(row), []
    for side, method, path, _, _ in across.asked(graph, number) if number else ():
        for place, node in across.ends(graph, method, path, side):
            found.append((f"{method} {path}".strip(), place, node))
    return found


def chart(graph: Graph, starts: list[tuple[Graph, dict]], depth: int = 2, most: int = MOST) -> tuple[list[str], int]:
    """The lines of a drawing, and how many boxes are left out. The numbers on the arrows say which call comes first."""
    boxes: dict[tuple, str] = {}
    files: dict[str, list[str]] = {}
    arrows, left = [], set()

    def box(place: Graph, row: dict) -> str | None:
        key = (place.root, row["path"], row["line"], row["name"])
        if key not in boxes:
            if len(boxes) >= most:
                left.add(key)
                return None
            boxes[key] = f"n{len(boxes)}"
            home = row["path"] if place is graph else f"{place.root.name}/{row['path']}"
            shape = ('{{"', '"}}') if row["kind"] != "func" else ('["', '"]')
            files.setdefault(home, []).append(
                f"{boxes[key]}{shape[0]}{_safe(answers._full(row['name'], row['parent']))}{shape[1]}")
        return boxes[key]

    now = starts
    done = set()
    for place, row in now:
        box(place, row)
    for _ in range(depth):
        after = []
        for place, row in now:
            source = box(place, row)
            key = (place.root, row["path"], row["line"])
            if not source or key in done:
                continue
            done.add(key)
            steps = [(e["at"], e) for e in place.edges(row, out=True)
                     if e["link"] in ("calls", "renders", "passes") and e["kind"] != "file"
                     and (is_test(row["path"]) or not is_test(e["path"]))]
            for order, (_, node) in enumerate(sorted(steps, key=lambda s: s[0]), 1):
                target = box(place, node)
                if target:
                    mark = f"{order}" + ("" if node["sure"] else " maybe") + (
                        " hands on" if node["link"] == "passes" else "")
                    arrows.append(f"  {source} -->|{mark}| {target}")
                    after.append((place, node))
            for text, other, node in _requested(place, row):
                target = box(other, node)
                if target:
                    arrows.append(f'  {source} -.->|"{_safe(text)}"| {target}')
                    after.append((other, node))
        now = after
    lines = ["flowchart LR"]
    for i, (home, inside) in enumerate(files.items()):
        lines += [f'  subgraph f{i}["{_safe(home)}"]', *(f"    {text}" for text in inside), "  end"]
    return lines + list(dict.fromkeys(arrows)), len(left)


def draw(graph: Graph, name: str, depth: int) -> list[str]:
    """`frugly graph --flow NAME`, or a path such as `GET /orders/{id}`."""
    if across.is_path([name]):
        rows = across.answered(graph, name)
    else:
        rows = [(graph, r) for r in answers._by_use(graph, name) if r["kind"] not in ("value", "section")]
    if not rows:
        return []
    lines, left = chart(graph, rows[:1], depth)
    lines.insert(1, f"  %% {rows[0][1]['path']}:{rows[0][1]['line']}")
    if left:
        lines.append(f"  %% {left} more are left out. A smaller --depth, or a later start, shows less")
    if len(rows) > 1:
        lines.append(f"  %% {len(rows) - 1} other definitions fit too, such as "
                     f"{rows[1][1]['path']}:{rows[1][1]['name']}")
    return lines
