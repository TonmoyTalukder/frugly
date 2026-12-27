"""The named links of the graph: which definition a call means, what extends what, and what a document is about.

`syntax.py` or `guess` below say what stands in one file. Here the names get their targets, across files. A link is
sure when the code itself says the target: the same file, an import, or the type of a variable. It is likely when only
the name points there. When several targets fit, there is no link: a wrong one costs more than a missing one.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict

from . import ports
from .syntax import Ref, reads

PAGE = 1 << 40           # the numbers of document sections start here; a file has the negative of its number
TYPES = frozenset("class interface struct trait enum record object protocol type union module".split())
SAY = {"calls": ("calls", "called by"), "inherits": ("extends", "extended by"),
       "implements": ("implements", "implemented by"), "renders": ("shows", "shown by"),
       "mentions": ("is about", "described in"), "relates": ("belongs with", "belongs with"),
       "passes": ("hands on", "handed on by"), "requests": ("requests", "requested by"),
       "imports": ("imports", "imported by")}
_TOGETHER = ("go", "java", "c", "ruby", "php", "rust", "julia", "hcl", "powershell", "fsharp", "fortran", "r")
# ^ files of one folder see each other without an import. In the next ones, a call without a dot can mean a function
# that stands inside of a type or a module
_OPEN = ("java", "ruby", "c", "solidity", "fortran", "julia", "fsharp", "gdscript", "elixir", "perl")
_MODULES = ("lua", "elixir", "haskell", "julia", "ocaml", "perl", "fortran", "fsharp", "hcl")  # `Money.round()`
_CALL = re.compile(r"(?:([\w$][\w$.\[\]()]*?|\$this)\s*(?:\?\.|\.|->|::))?([A-Za-z_$][\w$]*)\s*\(")
_SELF = ("self", "this", "cls", "$this")
_WORDS = frozenset("""if for while switch catch return function else do try with when match await yield throw new super
typeof delete void using lock foreach elif except in of case default assert sizeof func fn def class print len range
and or not raise lambda import from require""".split())
_BASES = (
    ("python", "inherits", re.compile(r"^\s*class\s+\w+\s*\(([^)]*)\)")),
    ("ruby", "inherits", re.compile(r"^\s*class\s+\w+\s*<\s*([\w:]+)")),
    ("", "inherits", re.compile(r"\b(?:class|interface)\s[^{]*?\bextends\s+([\w.,\s]+?)(?:<|\{|\bimplements\b|$)")),
    ("", "implements", re.compile(r"\bclass\s[^{]*?\bimplements\s+([\w.,\s]+?)(?:<|\{|$)")),
    ("", "implements", re.compile(r"^\s*impl(?:<[^>]*>)?\s+(\w+)(?:<[^>]*>)?\s+for\b")),
    ("java", "inherits", re.compile(r"\b(?:class|struct|protocol)\s+\w+[^:{(]*(?:\([^)]*\))?\s*:\s*([\w.,\s]+)")),
    ("c", "inherits", re.compile(r"\bclass\s+\w+\s*:\s*((?:public|private|protected)?\s*\w+)")),
)
_TAG = re.compile(r"<([A-Z]\w+)(?=[\s/>]|$)")  # the attributes can start on the next line
_TICKS = re.compile(r"`([\w./:#$-]+?)(?:\(\))?`")


def guess(text: str, language: str, defs: list) -> list[Ref]:
    """The calls and bases in a file that no parser read."""
    if language in ("sql", "schema"):
        return []
    lines, refs = text.splitlines(), []
    if language == "docs":
        for i, line in enumerate(lines, 1):
            for word in _TICKS.findall(line):
                if "/" in word or re.search(r"\.[a-z]{1,4}$", word):
                    refs.append(Ref("mentions", word, "file", i))
                    continue
                parts = [p for p in re.split(r"\.|::|->|#", word) if p]
                if parts and re.fullmatch(r"[A-Za-z_$][\w$]*", parts[-1]) and len(parts[-1]) > 2:
                    refs.append(Ref("mentions", parts[-1], parts[-2] if len(parts) > 1 else "", i))
        return refs
    starts = {(d[2], d[0]) for d in defs}
    owners = [(d[2], d[3], d[4]) for d in defs if d[1] == "func" and d[4]]
    for i, line in enumerate(lines, 1):
        bare = line.strip()
        if len(line) > 400 or not bare or bare.startswith(("//", "#", "*", "/*", "--", "!", ";", '"""', "'''")):
            continue
        for only, kind, pattern in _BASES:
            found = pattern.search(line) if only in ("", language) else None
            for name in re.findall(r"[\w.:]+", found[1]) if found else ():
                name = re.split(r"[.:]", name)[-1]
                if name[:1].isupper():
                    refs.append(Ref(kind, name, "", i))
        if language == "script":
            refs += [Ref("renders", name, "", i) for name in _TAG.findall(line)]
        for match in _CALL.finditer(line):
            on, name = match[1] or "", match[2]
            if name in _WORDS or len(name) < 3 or (i, name) in starts:
                continue
            if on in _SELF:
                owner = next((p for a, b, p in reversed(owners) if a <= i <= b), "")
                on = f":{owner}" if owner else "?"
            elif on and not re.fullmatch(r"[\w$]+", on):
                on = "?"
            refs.append(Ref("calls", name, on, i))
    return refs


def plain(name: str) -> bool:
    """A word like `load` or `status`: alone it says too little about which one is meant."""
    return not re.search(r"[a-z\d][A-Z]|_|^[A-Z]\w*[a-z]", name.strip("_"))


class _Links:
    def __init__(self, graph) -> None:
        from . import structure
        from .graph import LANGUAGES

        self.db = graph.db
        self.paths = dict(self.db.execute("SELECT id, path FROM files"))
        self.family = {i: LANGUAGES[os.path.splitext(p)[1].lower()] for i, p in self.paths.items()}
        self.folder = {i: os.path.dirname(p) for i, p in self.paths.items()}
        ends = {i: os.path.splitext(p)[1].lower() for i, p in self.paths.items()}
        parsed = {end for end in set(ends.values()) if reads(end)}
        self.parsed = {i for i, end in ends.items() if end in parsed}
        self.named: dict[str, list[tuple]] = defaultdict(list)   # name: (id, file, kind, parent, line, last)
        self.spans: dict[int, list[tuple]] = defaultdict(list)   # file: (line, last, id, name, kind, parent)
        self.inside: dict[tuple, list[tuple]] = defaultdict(list)  # (type, method): the same rows as `named`
        self.tops: dict[tuple, list[tuple]] = {}  # (file, name): what a file defines outside of everything else
        self.names: dict[int, str] = {}
        ends: dict[int, int] = defaultdict(int)
        for row, name, file, kind, line, last, parent in self.db.execute(
                "SELECT d.id, n.name, d.file, d.kind, d.line, d.last, d.parent FROM defs d "
                "JOIN names n ON n.id = d.name "
                "ORDER BY d.file, d.line, d.last DESC"):
            item = (row, file, kind, parent, line, last)
            self.names[row] = name
            if line > ends[file] or line == last:
                if line > ends[file] and kind != "section":
                    same = self.tops.setdefault((file, name), [])
                    same.insert(0 if kind in ("func", "class") else len(same), item)  # before a type of this name
                ends[file] = max(ends[file], last)
            if kind not in ("value", "section"):
                self.named[name].append(item)
                if parent:
                    self.inside[parent, name].append(item)
            if kind != "value":
                self.spans[file].append((line, last, row, name, kind, parent))
        self.imports: dict[int, set[int]] = defaultdict(set)
        for a, b in self.db.execute("SELECT file, target FROM links WHERE sure > 0"):
            self.imports[a].add(b)
        gate = {i for i, p in self.paths.items() if re.search(r"(?:^|/)(?:index\.\w+|__init__\.py|mod\.rs)$", p)}
        for a, targets in list(self.imports.items()):  # a file that only passes on what others define
            for b in targets & gate:
                self.imports[a] = self.imports[a] | self.imports.get(b, set())
        self.find, self.number = structure.finder(list(self.paths.values())), {p: i for i, p in self.paths.items()}
        self.source: dict[tuple, str] = {}  # (file, name): the module that the file imports this name from
        self.fields: dict[tuple, list[tuple]] = defaultdict(list)  # (type, field): the type of the field, and the file
        for file, owner, field, kind in self.db.execute("SELECT file, owner, field, type FROM fields"):
            self.fields[owner, field].append((kind, file))
        self.takes: dict[tuple, tuple] = {}       # (file, name here): its name in the module, the module, the line
        self.gives: dict[tuple, list[tuple]] = defaultdict(list)  # (file, name for others): the same
        for file, side, name, real, module, line in self.db.execute(
                "SELECT file, side, name, real, module, line FROM ports ORDER BY file, line, name").fetchall():
            if side == "mock":
                continue
            if side == "out":
                self.gives[file, name].append((real, module, line))
                continue
            self.takes[file, name] = (real, module, line)
            if real not in (ports.ALL, ports.DEFAULT):
                self.takes.setdefault((file, real), (real, module, line))  # the parser says the real name
                self.source.setdefault((file, real), module)
            self.source[file, name] = module
        self.homes: dict[tuple, tuple | None] = {}
        self.away: dict[str, bool] = {}  # a module: whether it is a library
        self.places = {part.lower() for folder in set(self.folder.values()) for part in folder.split("/")}
        self.shared: dict[str, list[tuple]] = defaultdict(list)  # a variable of a file: its type, and the file
        for (owner, field), found in self.fields.items():
            if not owner:
                self.shared[field] = found
        self.bases: dict[int, list[tuple]] = defaultdict(list)
        self.edges: dict[tuple, list] = {}
        self.open: set[tuple] = set()  # calls of a known name without a link: (name, file, line), and the
        # line below zero when the name is handed on

    def add(self, a: int, b: int, kind: str, sure: int, line: int) -> None:
        old = self.edges.get((a, b, kind))
        if a != b and (old is None or old[0] < sure):
            self.edges[a, b, kind] = [sure, line]

    def holder(self, file: int, line: int) -> tuple | None:
        best = None
        for span in self.spans[file]:
            if span[0] > line:
                break
            if span[1] >= line:
                best = span
        return best

    def pick(self, rows: list[tuple], file: int, name: str) -> tuple[tuple, int] | None:
        """The one of these definitions that this file means, and whether that is sure."""
        rows = [r for r in rows if self.family[r[1]] == self.family[file]]
        near = [r for r in rows if r[1] == file]
        if near:
            return near[0], 1
        if self.family[file] == "go":  # a bare name is never one of an imported folder
            rows = [r for r in rows if self.folder[r[1]] == self.folder[file]] or [
                r for r in rows if r[1] not in self.imports[file]]
        near = [r for r in rows if r[1] in self.imports[file]]
        if len({r[1] for r in near}) > 1 and (file, name) in self.source:  # the import says which one
            homes = {self.number[p] for p in self.find(self.paths[file], self.source[file, name])}
            homes |= {other for home in homes for other in self.imports.get(home, ())} if not any(
                r[1] in homes for r in near) else set()
            near = [r for r in near if r[1] in homes] or near
        if near:
            return (near[0], 1) if len({r[1] for r in near}) == 1 else None
        if self.family[file] in _TOGETHER:
            near = [r for r in rows if self.folder[r[1]] == self.folder[file]]
            if len({r[1] for r in near}) == 1:
                return near[0], 1
        if len(rows) == 1 and not plain(name) and (self.family[file] != "go" or name[:1].isupper()):
            return rows[0], 0
        return None

    def home(self, file: int, name: str, seen: frozenset = frozenset()) -> tuple | None:
        """The definition that a file means with a name: its own, or the one behind its imports."""
        key = (file, name)
        if key in self.homes:
            return self.homes[key]
        if key in seen or len(seen) > 8:
            return None
        seen, found = seen | {key}, next(iter(self.tops.get(key, ())), None)
        ways = [*self.gives.get(key, ()), *([self.takes[key]] if key in self.takes else ()),
                *((name, module, 0) for _, module, _ in self.gives.get((file, ports.ALL), ()) if name != ports.DEFAULT)]
        for real, module, _ in ways if not found else ():
            if real == ports.ALL:
                continue
            for target in self.files_of(file, module) if module else (file,):
                found = found or self.home(target, real, seen)
        if found or len(seen) == 1:
            self.homes[key] = found
        return found

    def files_of(self, file: int, module: str) -> list[int]:
        return [self.number[p] for p in self.find(self.paths[file], module)]

    def imported(self, file: int, name: str, on: str = "") -> tuple | None:
        """What an import says about a name, or about `name` in a module that has the name `on` here."""
        if on:
            real, module, _ = self.takes.get((file, on), ("", "", 0))
            return next((row for f in self.files_of(file, module) if (row := self.home(f, name))), None) \
                if real == ports.ALL else None
        return self.home(file, name) if (file, name) in self.takes and (file, name) not in self.tops else None

    def outside(self, file: int, name: str) -> bool:
        """Whether the file has a name from a library, so that it is none of this project's.

        A package of the same repository can be one that no path says: a folder with its name is enough to doubt."""
        _real, module, _ = self.takes.get((file, name), ("", "", 0))
        if not module or self.family[file] != "script" or re.match(r"[.~#/]|@/", module) or (file, name) in self.tops:
            return False
        if module not in self.away:
            package = "/".join(module.split("/")[:2 if module[0] == "@" else 1])
            self.away[module] = not self.files_of(file, module) and package.split("/")[-1].lower() not in self.places
        return self.away[module]

    def _imports(self) -> None:
        """Who imports a definition, or passes it on, by its name: also when nothing calls it there."""
        for (file, _), rows in [*((k, [v]) for k, v in self.takes.items()), *self.gives.items()]:
            for real, module, line in rows:
                for target in self.files_of(file, module) if module and real != ports.ALL else ():
                    row = self.home(target, real)
                    for same in self.tops.get((row[1], self.names[row[0]]), [row]) if row and row[1] != file else ():
                        self.add(-file, same[0], "imports", 1, line)

    def at(self, row: tuple, place: str) -> bool:
        """Whether a definition stands in this folder. A place has up to three names, a folder near the root fewer."""
        mine, place = f"/{self.folder[row[1]]}", f"/{place}"
        return mine.endswith(place) or (len(mine) > 1 and place.endswith(mine))

    def type_of(self, name: str, file: int) -> tuple[tuple, int] | None:
        place, _, name = name.rpartition("#")
        rows = [r for r in self.named.get(name, ()) if r[2] in TYPES]
        if place:  # Go says the folder of the type
            rows = [r for r in rows if self.at(r, place)] or [
                r for r in rows if os.path.basename(self.folder[r[1]]) == os.path.basename(place)]
            return (rows[0], 1) if len({self.folder[r[1]] for r in rows}) == 1 else None
        return self.pick(rows, file, name)

    def method(self, holder: tuple, kind: str, name: str, seen: tuple = ()) -> tuple[tuple, int] | None:
        """A method of a type, or of what the type extends."""
        rows = [r for r in self.inside.get((kind, name), ()) if self.family[r[1]] == self.family[holder[1]]]
        near = [r for r in rows if r[1] == holder[1]] or [
            r for r in rows if self.folder[r[1]] == self.folder[holder[1]]] or (rows if len(rows) == 1 else [])
        if near:
            return near[0], 1
        for base, base_name, sure in self.bases.get(holder[0], ()) if len(seen) < 5 else ():
            if base[0] not in seen:
                found = self.method(base, base_name, name, (*seen, holder[0]))
                if found:
                    return found[0], min(sure, found[1])
        return None

    def field(self, owner: str, field: str, file: int) -> tuple[str, int]:
        """The type of a field. A hundred folders can have a `Handler`: the one of this file, this folder, an import."""
        found = self.fields.get((owner.rpartition("#")[2], field), ())
        for near in (lambda f: f == file, lambda f: self.folder[f] == self.folder[file],
                     lambda f: f in self.imports[file]):
            rows = [row for row in found if near(row[1])]
            if rows:
                return rows[0]
        return found[0] if len({kind for kind, _ in found}) == 1 else ("", file)

    def said(self, text: str, file: int) -> tuple[str, int]:
        """The type that `Type.field`, `()function` or `()=Type>method` stands for, and the file that says so."""
        if text.startswith("()="):  # what a method gives
            before, _, last = text[3:].rpartition(">")
            made, _, field = last.partition(".")
            kind, home = self.said(before, file)
            found = self.type_of(kind, home) if kind else None
            method = self.method(found[0], kind.rpartition("#")[2], made) if found else None
            row = method[0] if method else (0, 0, "", "")
            kind, home = next((r for r in self.fields.get((f"(){row[3]}", made), ()) if r[1] == row[1]), ("", file))
            return self.field(kind, field, home) if kind and field else (kind, home)
        place, mark, last = text.rpartition("#")  # the place can have a dot: example.com/shop#Store.items
        kind, _, field = last.partition(".")
        kind, home = place + mark + kind, file
        if kind.startswith("()"):  # what a function of this folder gives, or of the folder that Go names
            place, _, made = kind[2:].rpartition("#")
            here = [row for row in self.fields.get(("()", made), ()) if (
                self.at((0, row[1]), place) if place else self.folder[row[1]] == self.folder[file])]
            custom = made[3:] if re.match(r"New[A-Z]", made) else ""  # by custom, NewStore gives a Store
            kind, home = here[0] if here else (f"{place}#{custom}" if place and custom else custom, file)
        return self.field(kind, field, home) if field else (kind, home)

    def on_type(self, on: str, name: str, file: int) -> tuple[tuple, int] | None:
        kind, home = self.said(on[1:], file)
        found = self.type_of(kind, home) if kind else None
        if not found and kind and self.family[file] in _MODULES:  # in Lua nothing says that a table is a type
            return self.member(kind, name, file)
        method = self.method(found[0], kind.rpartition("#")[2], name) if found else None
        return (method[0], min(found[1], method[1])) if found and method else None

    def member(self, holder: str, name: str, file: int) -> tuple[tuple, int] | None:
        """A function of a module, in a language where a module and not a type has the functions."""
        rows = [r for r in self.inside.get((holder, name), ()) if self.family[r[1]] == self.family[file]]
        for near in (lambda r: r[1] == file, lambda r: r[1] in self.imports[file],
                     lambda r: self.folder[r[1]] == self.folder[file]):
            here = [r for r in rows if near(r)]
            if here:
                return (here[0], 1) if len({r[1] for r in here}) == 1 else None
        if self.family[file] == "hcl" or len({r[1] for r in rows}) != 1:  # a folder of Terraform stands for itself
            return None
        return rows[0], int(sum(r[2] in TYPES for r in self.named.get(holder, ())) == 1)

    def call(self, name: str, on: str, file: int) -> tuple[tuple, int] | None:
        rows = self.named.get(name, [])
        told = self.imported(file, name, on) if on[:1] not in (":", "?") else None
        if told:
            return (told, 1) if told[2] != "value" else None
        if not on:
            free = [r for r in rows if not r[3] or r[2] in TYPES or self.family[file] in _OPEN
                    or r[1] == file]
            return self.pick(free, file, name)
        if on.startswith(":"):
            return self.on_type(on, name, file)
        if on != "?":
            last = re.split(r"[.:\\/]+", on)[-1]
            for kind, home in self.shared.get(last, ()):  # an object that another file made
                if home in self.imports[file]:
                    found = self.type_of(kind, home)
                    method = self.method(found[0], kind.rpartition("#")[2], name) if found else None
                    if method:
                        return method[0], min(found[1], method[1])
            if self.family[file] in _MODULES:
                found = self.member(last, name, file)
                if found:
                    return found
            same = str.lower if self.family[file] == "ocaml" else str  # `Money` stands in money.ml
            module = [r for r in rows if (not r[3] or self.family[file] == "lua") and r[1] in self.imports[file] and (
                self.at(r, on) if "/" in on else same(last) in (
                    os.path.basename(self.folder[r[1]]),
                    same(os.path.splitext(os.path.basename(self.paths[r[1]]))[0])))]
            if module:
                return module[0], 1
            if last[:1].isupper():
                found = self.type_of(last, file)
                method = self.method(found[0], last, name) if found else None
                return (method[0], min(found[1], method[1])) if found and method else None
        if file in self.parsed:
            return None  # the parser did not find the type: with 2 of 100 right, a guess by the name is worthless
        methods = [r for r in rows if r[3] and self.family[r[1]] == self.family[file]]
        near = [r for r in methods if r[1] == file or r[1] in self.imports[file]]
        if len(near) == 1 or (not near and len(methods) == 1 and not plain(name)):
            return (near or methods)[0], 0
        return None

    def run(self) -> None:
        refs = self.db.execute(
            "SELECT r.file, r.line, r.kind, n.name, r.receiver, r.who, n.id FROM refs r "
            "JOIN names n ON n.id = r.name").fetchall()
        calls = []
        for file, line, kind, name, on, who, number in refs:
            if kind in ("inherits", "implements"):
                found = self.type_of(name, file)
                mine = self.type_of(who, file) if who else None
                held = self.holder(file, line)
                source = mine[0][0] if mine else held[2] if held and held[4] in TYPES else None
                if found and source and source != found[0][0]:
                    kind = "implements" if found[0][2] in ("interface", "trait", "protocol") and not (
                        held and held[4] == "interface") else kind
                    self.bases[source].append((found[0], name, found[1]))
                    self.add(source, found[0][0], kind, found[1], line)
            elif name in self.named or on == "file" or (file, name) in self.takes:
                calls.append((file, line, kind, name, on, number))
        self._go_interfaces()
        by_path = {p: i for i, p in self.paths.items()}
        ends: dict[str, list[str]] = defaultdict(list)
        for path in by_path:
            ends[os.path.basename(path)].append(path)
        for file, line, kind, name, on, number in calls:
            held = self.holder(file, line)
            source = held[2] if held else -file
            if kind == "mentions":
                self._mention(source, file, line, name, on, by_path, ends)
                continue
            if kind == "passes" and not on and self.outside(file, name):
                continue
            if kind == "passes":  # a function that is given to another one. Most arguments are something else
                found = None if plain(name) and not on and (file, name) not in self.takes else self.call(name, on, file)
                if found and found[0][2] == "func" and found[1] and found[0][0] != source:
                    self.add(source, found[0][0], kind, 1, line)
                else:
                    self.open.add((number, file, -line))
                continue
            shown = [r for r in self.named[name] if not r[3]]  # a component can have the same name as its props
            if not on and self.outside(file, name):
                continue
            told = self.imported(file, name)
            found = self.call(name, on, file) if kind == "calls" else (told, 1) if told else self.pick(
                [r for r in shown if r[2] in ("func", "class")] or shown, file, name)
            if found:
                self.add(source, found[0][0], kind, found[1], line)
            else:
                self.open.add((number, file, line))
        self._imports()

    def _mention(self, source: int, file: int, line: int, name: str, on: str, by_path: dict,
                 ends: dict) -> None:
        if on == "file":
            clean = os.path.normpath(name).lstrip("/")
            near = os.path.normpath(os.path.join(self.folder[file], name))
            hits = [by_path[p] for p in (near, clean) if p in by_path]
            if not hits and "/" in clean:
                hits = [by_path[p] for p in ends.get(os.path.basename(clean), ()) if p.endswith("/" + clean)]
            if len(set(hits)) == 1 or (hits and near in by_path):
                self.add(source, -hits[0], "mentions", 1, line)
            return
        rows = [r for r in self.named[name] if not on or r[3] == on]
        if len(rows) == 1 and (on or not plain(name)):
            self.add(source, rows[0][0], "mentions", 1, line)

    def _go_interfaces(self) -> None:
        """In Go nothing says that a type implements an interface: it does when it has all the methods."""
        methods: dict[tuple, set[str]] = defaultdict(set)
        for (parent, name), rows in self.inside.items():
            for row in rows:
                if self.family[row[1]] == "go":
                    methods[self.folder[row[1]], parent].add(name)
        kinds: dict[tuple, tuple] = {}
        for name, rows in self.named.items():
            for row in rows:
                if self.family[row[1]] == "go" and row[2] in TYPES:
                    kinds[self.folder[row[1]], name] = row
        having: dict[str, set[tuple]] = defaultdict(set)
        for key, names in methods.items():
            if key in kinds and kinds[key][2] != "interface":
                for name in names:
                    having[name].add(key)
        for key, row in kinds.items():
            wanted = methods.get(key, set())
            if row[2] != "interface" or not wanted or (len(wanted) == 1 and plain(next(iter(wanted)))):
                continue
            fits = set.intersection(*(having.get(n, set()) for n in wanted))
            for other in sorted(fits)[:20]:
                self.add(kinds[other][0], row[0], "implements", 0, kinds[other][4])


def connect(graph) -> None:
    """Draw all named links again. It reads the database, and the text of documents that someone added."""
    links = _Links(graph)
    links.run()
    from . import routes
    routes.connect(links)
    db = graph.db
    db.execute("DELETE FROM pages")
    from . import documents
    number, ideas = PAGE, {}
    for rel in documents.added(graph.root):
        for title, first, last, text in documents.sections_of(graph.root, rel):
            number += 1
            db.execute("INSERT INTO pages VALUES (?,?,?,?,?)", (number, rel, title, first, last))
            if title.startswith(documents.IDEA):
                ideas[rel, first] = number
                continue
            for word in {w for w in re.findall(r"[A-Za-z_$][\w$]{3,}", text) if not plain(w)}:
                rows = links.named.get(word, ())
                if len(rows) == 1 and re.search(r"[a-z\d][A-Z]|_", word):
                    links.add(number, rows[0][0], "mentions", 0, first)
    names = {}
    found = [(number, i) for i in documents.ideas_of(graph.root) if (number := ideas.get((i["path"], i["line"])))]
    for number, idea in found:
        names.setdefault(idea["name"].lower(), number)
    for number, idea in found:  # a model read these, so they are never sure
        for name in idea["code"]:
            parts = re.split(r"\.|::|->|#", name)
            rows = [r for r in links.named.get(parts[-1], ()) if len(parts) == 1 or r[3] == parts[-2]]
            for row in rows if len(rows) <= 3 else ():
                links.add(number, row[0], "mentions", 0, idea["line"])
        for _, other in idea["links"]:
            if other.lower() in names:
                links.add(number, names[other.lower()], "relates", 0, idea["line"])
    graph.set_meta("papers", documents.mark(graph.root))
    db.execute("DELETE FROM open")
    db.executemany("INSERT INTO open VALUES (?,?,?)", links.open)
    db.execute("DELETE FROM edges")
    db.executemany("INSERT INTO edges VALUES (?,?,?,?,?)", ((*key, *value) for key, value in links.edges.items()))
