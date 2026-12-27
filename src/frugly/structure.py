"""What the links between files say about the whole project: areas, hubs, cycles and imports.

The idea of areas and hubs in a graph of the code is from Graphify. The code here is our own, and it needs
nothing but Python.
"""
from __future__ import annotations

import posixpath
import re
from collections import Counter, defaultdict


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


def shared(links: set[tuple[int, int]], paths: dict[int, str], many: int = 20, parts: int = 5) -> set[int]:
    """Files that hold the whole project together: a button that every page shows, or the list of all routes.

    In an area, such a file pulls everything to it that has few links of its own. It counts when 20 files or more use
    it, from five folders or more, or when it uses that many files that are not shared themselves. Where these folders
    stand differs by project, but together they hold a good part of it: what one feature shares is its own."""
    users: dict[int, set[int]] = defaultdict(set)
    uses: dict[int, set[int]] = defaultdict(set)
    for a, b in links:
        users[b].add(a)
        uses[a].add(b)
    whole = [paths[n] for n in {n for pair in links for n in pair}]
    size: dict[str, int] = {}

    def wide(files: set[int]) -> bool:
        return spread([paths[f] for f in files], "")

    def spread(names: list[str], here: str) -> bool:
        if len(names) < many:
            return False
        if here not in size:
            size[here] = sum(p.startswith(here) for p in whole)
        if size[here] < len(whole) * 0.15:
            return False
        below: dict[str, list[str]] = defaultdict(list)
        for p in names:
            if "/" in p[len(here):]:
                below[p[: p.index("/", len(here)) + 1]].append(p)
        return len(below) >= parts or any(spread(inside, folder) for folder, inside in below.items())

    common = {n for n, files in users.items() if wide(files)}
    return common | {n for n, files in uses.items() if wide(files - common)}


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


_FRAMEWORK = frozenset("page route layout index loading error main types utils constants helpers __init__".split())
# a layer of the program is no topic
_LAYERS = frozenset("""api app common component config constant controller core feature handler helper hook http id
internal lib model module page pkg route schema shared src style type ui util view web""".split())


class Topics:
    """What a group of files is about, in the words of their paths: `useLeaveRequests.ts`, `types/leave-request.ts` and
    `features/leave-requests/List.tsx` are all about leave requests."""

    def __init__(self, paths: list[str]) -> None:
        self.said: dict[str, dict[str, str]] = {path: self._phrases(path) for path in paths}
        self.all = Counter(phrase for found in self.said.values() for phrase in found)

    @staticmethod
    def _phrases(path: str) -> dict[str, str]:
        """Up to three words in a row from each part of a path, without the plural, and as they are written."""
        found: dict[str, str] = {}
        parts = posixpath.splitext(path)[0].split("/")
        for part in [p for p in parts[:-1] if p[:1] not in "[_("] + [p for p in parts[-1:] if p not in _FRAMEWORK]:
            words = [w for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z\d]+", part) if len(w) > 1]
            if len(words) > 1 and words[0] in ("use", "get", "Create", "Update", "test"):
                del words[0]
            for i in range(len(words)):
                for n in range(1, 4):
                    text = " ".join(words[i:i + n]).lower()
                    if len(text) > 2 and i + n <= len(words):
                        bare = " ".join(re.sub(r"(?<=\w\w[^s])s$", "", w) for w in text.split())
                        if bare not in _LAYERS:
                            found.setdefault(bare, text)
        return found

    def name(self, files: list[str], known: str = "") -> str:
        """One topic, or two when the first fits only some of the files. Empty when nothing says enough. The words in
        `known` are said already."""
        taken = set(" ".join(self._phrases(known + ".")).split())
        first, share = self.of(files, taken)
        if share < 0.3:
            return ""
        rest = [f for f in files if first not in self.said.get(f, ())]
        second, more = self.of(rest, taken | set(first.split())) if share < 0.6 else ("", 0.0)
        return " + ".join(self._written(p, files) for p in (first, second) if p and (p == first or
                          more * len(rest) >= 0.2 * len(files)))

    def _written(self, phrase: str, files: list[str]) -> str:
        """The phrase as most of these files write it."""
        found = Counter(self.said[f][phrase] for f in files if phrase in self.said.get(f, ()))
        return min(found, key=lambda w: (-found[w], w))

    def of(self, files: list[str], without: set[str] | None = None) -> tuple[str, float]:
        """The phrase that says most about these files, without the plural, and the share of them that it fits."""
        files = [f for f in files if f in self.said]
        count = Counter(phrase for f in files for phrase in self.said[f])
        best, top = "", 0.0
        for phrase, n in sorted(count.items()):
            if n < 3 or 2 * n * len(self.said) < 3 * self.all[phrase] * len(files) or (
                    without and not without.isdisjoint(phrase.split())):
                continue
            # it fits many of these files, and few others: `src` says nothing. A longer phrase says more
            value = n / len(files) * (n / self.all[phrase]) ** 0.5 * (1 + 0.1 * phrase.count(" "))
            if value > top:
                best, top = phrase, value
        return best, count[best] / len(files) if best else 0.0


def split(areas: dict[int, int], links: dict[tuple[int, int], float], paths: dict[int, str], topics: Topics,
          large: int = 40, rounds: int = 3) -> dict[int, int]:
    """A large group without one topic is several that hang together loosely, so its parts become the areas."""
    for _ in range(rounds):
        groups: dict[int, list[int]] = defaultdict(list)
        for n, area in areas.items():
            groups[area].append(n)
        mixed = {area for area, files in groups.items()
                 if len(files) >= large and topics.of([paths[n] for n in files])[1] <= 0.5}
        inside: dict[int, dict] = defaultdict(dict)
        for (a, b), weight in links.items():
            if a in areas and areas[a] == areas.get(b) and areas[a] in mixed:
                inside[areas[a]][a, b] = weight
        changed = False
        for part in inside.values():
            found = globals()["areas"](part)
            if len(set(found.values())) > 1:
                areas, changed = {**areas, **found}, True
        if not changed:
            break
    return areas


def settle(areas: dict[int, int], files: set[int], paths: dict[int, str], few: int = 4, group: int = 10) -> None:
    """A page that uses only shared files has no area, and two or three files alone are hardly one. They go where
    most files of their folder are, or of the folder above. The rest make areas of their own, by folder."""
    size = Counter(areas.values())
    inside: dict[str, Counter] = defaultdict(Counter)
    for n, area in areas.items():
        if size[area] >= few:
            folder = posixpath.dirname(paths[n])
            inside[folder][area] += 1
            inside[posixpath.dirname(folder)][area] += 1
    homes, rest = {}, defaultdict(set)
    for n in files | set(areas):
        folder = posixpath.dirname(paths[n])
        if folder and size[areas.get(n)] < few:
            found = inside.get(folder) or (inside.get(posixpath.dirname(folder)) if folder.count("/") > 1 else None)
            if found:
                homes[n] = min(found, key=lambda area: (-found[area], area))
            elif n not in areas:
                rest[folder].add(n)
    areas.update(homes)
    for depth in range(max((f.count("/") for f in rest), default=0), 0, -1):  # from the deepest folders up
        for folder in [f for f in rest if f.count("/") == depth]:
            if len(rest[folder]) >= group:
                areas.update(dict.fromkeys(rest[folder], min(rest[folder])))
            else:
                rest[posixpath.dirname(folder)] |= rest[folder]
            del rest[folder]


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
