"""The graph as a page to look at: `frugly graph --view`.

One HTML file in the cache folder, only for this user. It holds names, paths and line numbers of the project, no
source text, and loads nothing from the network. The page itself is `templates/picture.html`.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from . import structure
from .graph import LANGUAGES, SHARED, Graph, is_test
from .knowledge import PAGE

MOST = 3000   # files in the picture: more is a cloud, and slow
AREAS = 7     # areas with a colour of their own
EVERYWHERE = "Shared by many areas"
KINDS = ("calls", "imports", "inherits", "implements", "renders", "mentions", "relates", "passes", "requests")


def _area_names(groups: dict[int, list[str]], weight: dict[str, int]) -> dict[int, str]:
    """Each area gets the deepest folder with at least half of its files, so that a name never stands for a few.

    Where that says too little, the name is what the files are about, or else the main file."""
    topics = structure.Topics([p for paths in groups.values() for p in paths])
    folder: dict[int, str] = {}
    for area, paths in groups.items():
        folder[area] = "."
        for depth in range(1, 7):
            top = Counter("/".join(p.split("/")[:depth]) for p in paths if p.count("/") >= depth).most_common(1)
            if not top or top[0][1] * 2 < len(paths):
                break
            folder[area] = top[0][0]
    often = Counter(folder.values())
    names, taken = {}, Counter()
    for area, paths in groups.items():
        here = folder[area]
        inside = [p for p in paths if p.startswith(f"{here}/")] if here != "." else paths
        main = max(inside or paths, key=lambda p: (weight.get(p, 0), p))
        above = any(other.startswith(f"{here}/") or here == "." for other in often if other != here)
        names[area] = here
        if often[here] > 1 or above:
            about = topics.name(paths, here if here.count("/") > 1 else "")
            names[area] = about if about and here.count("/") < 2 else f"{here}: {about or os.path.basename(main)}"
        taken[names[area]] += 1
        if taken[names[area]] > 1 and (more := topics.name(paths, names[area])):
            names[area] += f": {more}"
            taken[names[area]] += 1
        if taken[names[area]] > 1:
            names[area] = f"{names[area].partition(': ')[0]}: {'/'.join(main.split('/')[-2:])}"
    return names


def _homes(area: dict, links: Counter) -> None:
    """A test or a document goes to the area that it is linked to most."""
    for _ in range(2):  # the second time through another test or document
        near: dict = {}
        for (a, b, _), n in links.items():
            for one, other in ((a, b), (b, a)):
                if one not in area and area.get(other, SHARED) != SHARED:
                    near.setdefault(one, Counter())[area[other]] += n
        area.update({one: min(c, key=lambda g: (-c[g], g)) for one, c in near.items()})


def data(graph: Graph, most: int = MOST) -> dict:
    db = graph.db
    files = dict(db.execute("SELECT id, path FROM files"))
    area = dict(db.execute("SELECT file, area FROM areas"))
    home = {row: file for row, file in db.execute("SELECT id, file FROM defs")}
    pages = {row[0]: row[1:] for row in db.execute("SELECT id, path, title, line FROM pages")}
    papers = {path: f"p{i}" for i, path in enumerate(dict.fromkeys(p[0] for p in pages.values()))}

    def node(number: int):
        return -number if number < 0 else papers[pages[number][0]] if number > PAGE else home.get(number)

    links: Counter = Counter()
    for a, b, sure in db.execute("SELECT file, target, sure FROM links WHERE sure > 0"):
        if sure == 1 and files[a].endswith(".go"):
            continue  # an import names the whole folder: keep the files of it that this one uses
        links[a, b, "mentions" if files[a].endswith((".md", ".mdx")) else "imports"] += 1
    edges = db.execute("SELECT a, b, kind, sure, line FROM edges").fetchall()
    for a, b, kind, _, _ in edges:
        start, end = node(a), node(b)
        if start and end and start != end and kind != "imports":  # the files have that link already
            links[start, end, kind] += 1
    code = dict(area)
    _homes(area, links)
    weight: Counter = Counter()
    for (a, b, _), n in links.items():
        weight[a] += n
        weight[b] += n
    drawn = [n for n, _ in weight.most_common(most)]
    index = {n: i for i, n in enumerate(drawn)}
    paper = {v: k for k, v in papers.items()}
    groups: dict[int, list[str]] = {}
    for number, group in code.items():  # the name and the size come from the code, not from its tests
        if number in index:
            groups.setdefault(group, []).append(files[number])
    names = _area_names(groups, {files[n]: w for n, w in weight.items() if n in files})
    if SHARED in names:
        names[SHARED] = EVERYWHERE
    order = sorted(groups, key=lambda g: (g != SHARED, -len(groups[g]), names[g]))  # the shared files in the middle
    place = {g: i for i, g in enumerate(order)}

    def kind_of(number) -> int:
        if number in paper:
            return 3
        path = files[number]
        return 2 if LANGUAGES[os.path.splitext(path)[1].lower()] == "docs" else 1 if is_test(path) else 0

    size = Counter(area[n] for n in drawn if n in area and kind_of(n) == 0)
    row_of: dict[int, int] = {}
    defs = []
    for row, name, file, kind, line, last, parent in db.execute(
            "SELECT d.id, n.name, d.file, d.kind, d.line, d.last, d.parent FROM defs d JOIN names n ON n.id = d.name "
            "WHERE d.kind != 'value' ORDER BY d.file, d.line"):
        if file in index:
            row_of[row] = len(defs)
            defs.append([index[file], f"{parent}.{name}" if parent and kind != "section" else name, kind, line, last])
    notes: dict[int, list] = {}
    for file, line, kind in db.execute("SELECT file, line, kind FROM notes ORDER BY file, line"):
        if file in index:
            notes.setdefault(index[file], []).append([line, kind])
    return {
        "name": graph.root.name, "parser": (graph.meta("reader") or "patterns") != "patterns",
        "left": len(files) + len(papers) - len(drawn), "kinds": KINDS,
        "shared": int(SHARED in groups),  # 1: the first area holds the shared files
        "areas": [[names[g], size[g]] for g in order],
        "files": [[paper.get(n) or files[n], place.get(area.get(n), -1), kind_of(n)] for n in drawn],
        "links": [[index[a], index[b], KINDS.index(k), n]
                  for (a, b, k), n in links.items() if a in index and b in index],
        "defs": defs, "notes": notes,
        "edges": [[row_of[a], row_of[b], KINDS.index(k), sure, line] for a, b, k, sure, line in edges
                  if a in row_of and b in row_of],
    }


def page(graph: Graph) -> str:
    text = (Path(__file__).parent / "templates/picture.html").read_text(encoding="utf-8")
    # `</script>` in a name must not end the data
    packed = json.dumps(data(graph), separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c").replace(
        "\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return text.replace("/*DATA*/null", packed)


def write(graph: Graph, target: Path | None = None) -> Path:
    target = target or graph.path.with_suffix(".html")
    text = page(graph)
    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as file:
        file.write(text)
    return target


def show(target: Path) -> bool:
    """Open it in the browser. Not over a remote line, where the browser would be on the wrong computer."""
    import webbrowser

    if os.environ.get("SSH_CONNECTION") or os.environ.get("CI"):
        return False
    try:
        return webbrowser.open(target.as_uri())
    except (OSError, webbrowser.Error):
        return False
