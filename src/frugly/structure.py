"""What the links between files say about the whole project: areas, hubs, cycles and imports.

The idea of areas and hubs in a graph of the code is from Graphify. The code here is our own, and it needs
nothing but Python.
"""
from __future__ import annotations

import posixpath
from collections import defaultdict


def finder(paths: list[str]):
    """A function that turns an import into the files it means. Without a clear match it finds nothing."""
    ends: dict[str, list[str]] = defaultdict(list)     # the last parts of a path, without the ending
    folders: dict[str, list[str]] = defaultdict(list)  # the last parts of a folder: its files
    exact = set(paths)
    for path in paths:
        bare = posixpath.splitext(path)[0]
        for name in (bare, posixpath.dirname(bare)) if posixpath.basename(bare) in ("index", "__init__", "mod") \
                else (bare,):
            parts = name.split("/")
            for i in range(max(0, len(parts) - 6), len(parts)):
                ends["/".join(parts[i:]).lower()].append(path)
        if path.endswith(".go"):
            parts = posixpath.dirname(path).split("/")
            for i in range(max(0, len(parts) - 6), len(parts)):
                folders["/".join(parts[i:]).lower()].append(path)

    def find(source: str, module: str) -> list[str]:
        here = posixpath.dirname(source)
        if source.endswith(".go"):
            parts = module.split("/")
            for i in range(len(parts)):
                found = folders.get("/".join(parts[i:]).lower())
                if found:
                    # one folder only, and one word alone is too little
                    where = {posixpath.dirname(p) for p in found}
                    return found if len(where) == 1 and (len(parts) - i > 1 or i == 0) else []
            return []
        if source.endswith((".py", ".pyi")):
            up = len(module) - len(module.lstrip("."))
            name = module.lstrip(".").replace(".", "/")
            if up:
                for _ in range(up - 1):
                    here = posixpath.dirname(here)
                name = posixpath.join(here, name) if name else here
        elif module.startswith(".") or source.endswith((".md", ".mdx")):
            name = posixpath.normpath(posixpath.join(here, module))
        elif "::" in module:
            name = module.replace("::", "/")
        else:
            name = module.replace("\\", "/")
            if source.endswith((".java", ".kt", ".kts", ".cs", ".scala", ".swift", ".dart", ".groovy")):
                name = name.replace(".", "/")
        if name in exact:
            return [name]
        bare, end = posixpath.splitext(name)
        name = bare if end in (".js", ".ts", ".vue", ".h", ".hpp", ".gd", ".sol", ".lua") else name
        parts = [p for p in name.lower().split("/") if p not in ("@", "~", "crate", "self", "super", "")]
        for i in range(len(parts)):
            found = ends.get("/".join(parts[i:]))
            if found:
                whole = i == 0 or len(parts) - i > 1
                return found[:1] if len(found) == 1 and whole else []
        # an import can name something inside the file, such as `a.b.Class.method`
        found = ends.get("/".join(parts[:-1])) if len(parts) > 2 else None
        return found[:1] if found and len(found) == 1 else []

    return find


def areas(links: dict[tuple[int, int], float], rounds: int = 12) -> dict[int, int]:
    """Groups of files that belong together: each file goes where it gains most, and then the groups do the
    same (the Louvain method). The order is fixed, so the same project gives the same areas."""
    near: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for (a, b), weight in links.items():
        if a != b:
            near[a][b] += weight
            near[b][a] += weight
    member = {n: n for n in near}
    while near:
        total = sum(sum(v.values()) for v in near.values()) or 1.0
        degree = {n: sum(v.values()) for n, v in near.items()}
        group = {n: n for n in near}
        weight_of = dict(degree)
        moved = False
        for _ in range(rounds):
            changes = 0
            for n in sorted(near):
                around: dict[int, float] = defaultdict(float)
                for m, weight in near[n].items():
                    if m != n:
                        around[group[m]] += weight
                mine = group[n]
                weight_of[mine] -= degree[n]
                best, gain = mine, around.get(mine, 0) - weight_of[mine] * degree[n] / total
                for g, weight in around.items():
                    value = weight - weight_of[g] * degree[n] / total
                    if value > gain + 1e-12:
                        best, gain = g, value
                weight_of[best] += degree[n]
                if best != mine:
                    group[n] = best
                    changes += 1
            moved = moved or changes > 0
            if changes <= len(near) // 200:
                break
        if not moved:
            break
        member = {n: group[g] for n, g in member.items()}
        merged: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
        for n, others in near.items():
            for m, weight in others.items():
                merged[group[n]][group[m]] += weight
        if len(merged) == len(near):
            break
        near = merged
    return member


def cycles(edges: set[tuple[str, str]]) -> list[list[str]]:
    """Groups that import each other in a circle, the smallest first."""
    out: dict[str, list[str]] = defaultdict(list)
    for a, b in edges:
        if a != b:
            out[a].append(b)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    found = []
    for start in sorted(out):
        if start in index:
            continue
        work = [(start, iter(sorted(out[start])))]
        index[start] = low[start] = len(index)
        stack.append(start)
        on.add(start)
        while work:
            node, rest = work[-1]
            for other in rest:
                if other not in index:
                    index[other] = low[other] = len(index)
                    stack.append(other)
                    on.add(other)
                    work.append((other, iter(sorted(out.get(other, ())))))
                    break
                if other in on:
                    low[node] = min(low[node], index[other])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    group = []
                    while True:
                        item = stack.pop()
                        on.discard(item)
                        group.append(item)
                        if item == node:
                            break
                    if len(group) > 1:
                        found.append(sorted(group))
    return sorted(found, key=lambda g: (len(g), g))
