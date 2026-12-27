"""Look-ups in a row, and where the agent finds the exact place: on the map or in the graph.

The map is the table of one skill. It names the files for each kind of task, so the agent opens them without a search.
It costs nothing to keep, and is enough for a small project. The graph is built from the code, and knows every name.
`way` chooses between them, by the size of the code and by what the searches in this project really cost.

A call counts when it searches or reads, also when several run at once. An edit, a test or a message from the
user sets the count to zero. At the limit the map or the graph is asked with the names that the agent searched for, and
the answer goes beside the result that the agent is about to read, so it costs no extra model call.
"""
from __future__ import annotations

import json
import os
import re
import time
from math import log
from pathlib import Path

from . import findings
from .config import FILENAME, Config, cache_dir
from .gate import AUTOMATED, load_state, lock_state, locked, save_state
from .shell import commands
from .transcript import is_codex

_SEARCHES = {"grep", "egrep", "fgrep", "rg", "ugrep", "ag", "ack"}
_FINDS = {"find", "fd", "bfs", "fdfind"}
_READS = {"cat", "head", "tail", "sed", "ls", "tree", "wc", "awk", "less", "bat", "nl", "stat", "file", "jq"}
_NEUTRAL = {"cd", "echo", "printf", "pwd", "sort", "uniq", "cut", "tr", "xargs", "column", "true", "test", "[",
            "export", "set", "done", "do", "for", "fi", "then", "basename", "dirname", "tac", "paste", "read"}
_GIT_READS = {"grep", "show", "log", "blame", "ls-files", "diff", "status", "ls-tree", "cat-file", "rev-parse"}
_WRITES = re.compile(r"(?<![<>=-])>{1,2}\s*(?!/dev/null|&)|\s-(?:delete|exec|execdir|ok)\b|"
                     r"\bsed\s+(?:\S+\s+)*?-\w*i|\btee\b")
_TOOLS = {"Read", "Grep", "Glob", "LS"}
_ASIDE = {"TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch", "Skill"}
_VALUE = re.compile(r"-(?:[ABCmgtTfd]|-(?:include|exclude|exclude-dir|glob|type|max-count|context|max-depth|color))$")
_IDENT = re.compile(r"[A-Za-z_$][\w$]{2,}")
_PATHLIKE = re.compile(r"[\w.@()\[\]+/-]+\.\w{1,7}$")
_COMMON = frozenset("""
the and for with that this from are was not you your can could should would what which when where who how
why does did has have had its our all any but use used using new add make get set let also into out about
after before then than them they there their here more most some such only just like want need please now
see look find show tell file files code project repo repository function func class method type const var
import export return interface struct def async await public private static final void string int bool true
false null none nil self error src lib app internal pkg index main test tests spec work works working change
changes check list create update delete
""".split())


def _words(text: str) -> list[str]:
    return [w for w in dict.fromkeys(_IDENT.findall(text)) if w.lower() not in _COMMON]


def _split(command: str) -> list[str]:
    import shlex
    try:
        return shlex.split(command, comments=False)
    except ValueError:
        return command.split()


def of_command(command: str) -> tuple[bool, list[str], list[str]]:
    """Whether a shell command only looks at things, the names it searches for, and the files it opens."""
    lines = [line for line in commands(command).splitlines() if line.strip()]
    looks = False
    for line in lines:
        parts = line.split()
        name = parts[0]
        if name in _SEARCHES | _FINDS | _READS:
            looks = True
        elif name == "git" and next((p for p in parts[1:] if not p.startswith("-") and "/" not in p), "") in _GIT_READS:
            looks = True
        elif name not in _NEUTRAL and "=" not in name:
            return False, [], []
    if not looks or _WRITES.search(re.sub(r"'[^']*'|\"[^\"]*\"", '""', command)):
        return False, [], []
    names, opened, state = [], [], ""
    for token in _split(command.replace("\n", " ; ")):
        base = token.rsplit("/", 1)[-1]
        if base in _SEARCHES and state != "pattern":
            state = "pattern"
        elif base in _FINDS:
            state = "find"
        elif token in ("|", ";", "&&", "||"):
            state = ""
        elif state == "skip":
            state = "pattern"
        elif state == "pattern":
            if token in ("-e", "--regexp"):
                continue
            if _VALUE.match(token):
                state = "skip"
            elif not token.startswith("-"):
                names += _words(token)
                state = "paths"
        elif state == "find" and (token.startswith("*") or token.endswith("*")):
            names += _words(token.split(".")[0])
        elif _PATHLIKE.match(token.rstrip(";")) and state != "find":
            opened.append(token.rstrip(";"))
    return True, names, opened


def of_call(tool: str, values: dict) -> tuple[bool | None, list[str], list[str]]:
    """The same for any tool. None means that the call does not matter for the count."""
    if tool in _ASIDE:
        return None, [], []
    if tool == "Bash":
        command = values.get("command")
        return of_command(command) if isinstance(command, str) else (False, [], [])
    if tool not in _TOOLS:
        return False, [], []
    path = str(values.get("file_path") or "")
    pattern = str(values.get("pattern") or "")
    names = _words(pattern) if tool == "Grep" else _words(pattern.rsplit("/", 1)[-1].split(".")[0])
    return True, names, [path] if tool == "Read" and path else []


# --- the answer -----------------------------------------------------------------------------

def is_name(word: str) -> bool:
    """Whether a word looks like a name in code: `applyScope`, `ORDER_ID` or `Scope`, but not `scope`."""
    return bool(re.search(r"[A-Z_$\d]", word)) and word.lower() not in _COMMON


_LISTED = re.compile(r"^((?:/|\.{1,2}/)?[\w.@()\[\]+-][\w.@()\[\]+/-]*\.\w{1,7})[:-](\d+)[:-]", re.M)  # from a search
_NUMBER = re.compile(r"^\s*(\d+)(?:\t|→|[:-])", re.M)
_RANGE = re.compile(r"\bsed\s+-n\s+[\"']?(\d+),(\d+)p")
MOST_TEXT = 60_000  # characters of one result that are looked at


def note(state: dict, event: dict, root: Path, tool: str, values: dict, found: tuple, response) -> None:
    """Remember what one look-up says about where to go next: the names it searched for, the places that a
    search listed, the lines that were read, and the names in them."""
    _, names, opened = found
    opened = [p for p in dict.fromkeys(_relative(o, event, root) for o in opened) if p]
    text = (response if isinstance(response, str) else "")[:MOST_TEXT]
    state["names"] = (state.get("names", []) + names)[-40:]
    if len(opened) == 1:
        path = opened[0]
        numbers = [int(n) for n in _NUMBER.findall(text)]
        part = _RANGE.search(str(values.get("command") or ""))
        first, last = (numbers[0], numbers[-1]) if numbers else (int(part[1]), int(part[2])) if part else \
            (1, text.count("\n") + 1)
        ranges = state.setdefault("ranges", {})
        ranges[path] = [*ranges.pop(path, []), [first, last]][-12:]  # the latest file goes last
        for old in list(ranges)[:-60]:
            del ranges[old]
        known = dict.fromkeys([*state.get("read", []), *(w for w in _IDENT.findall(text) if is_name(w))])
        state["read"] = list(known)[-600:]
        return
    hits = {(p, line): n for p, line, n in state.get("hits", [])}
    places = [(_relative(p, event, root), int(line)) for p, line in _LISTED.findall(text)[:300]]
    if not places and tool == "Grep" and values.get("path"):  # a search in one file does not repeat its name
        only = _relative(str(values["path"]), event, root)
        places = [(only, int(n)) for n in _NUMBER.findall(text)[:300]]
    for place in places:
        if place[0]:
            hits[place] = hits.get(place, 0) + 1
    state["hits"] = [[p, line, n] for (p, line), n in hits.items()][-400:]


def places(graph, state: dict, most: int = 4) -> list[dict]:
    """The definitions to read next, best first.

    Each of them gets points: for a line that a search listed and nobody opened, for a name that was searched
    for, for a name in the code that was just read, for words of the task, and for a link to the last files.
    The weights did best on 39 recorded searches of 20 questions with known answers."""
    from math import log, log2

    from .graph import is_test, stem, subwords

    names, ranges = list(dict.fromkeys(state.get("names", [])[-16:])), state.get("ranges", {})
    points: dict[tuple, float] = {}
    spans: dict[str, list] = {}

    def of(path: str) -> list:
        if path not in spans:
            spans[path] = [(path, *s) for s in graph.spans(path) if s[4] != "value"]
        return spans[path]

    def add(place: tuple, score: float) -> None:
        points[place] = points.get(place, 0) + score

    for name in names:
        rows = graph.defs(name, exact=True) if is_name(name) else []
        for d in rows if len(rows) <= 4 else ():
            add((d["path"], d["line"], d["last"], d["name"], d["parent"], d["kind"]), 1 / len(rows))
    for place, count, users in graph.defined([n for n in state.get("read", []) if n not in names]):
        add(place, 0.7 / count / log2(users + 2))
    listed: dict[tuple, int] = {}
    for path, line, count in state.get("hits", []):
        around = [s for s in of(path) if s[1] <= line <= s[2] and s[5] != "section"]
        if around:
            listed[around[-1]] = listed.get(around[-1], 0) + count
    for place, count in listed.items():
        add(place, min(1, count / 3))
    asked = [w for text in [*names, *state.get("words", [])] for w in subwords(text) if w not in _COMMON]
    fits, near = graph.matching(asked), graph.linked(list(ranges)[-3:])
    for path in [*list(fits)[:12], *list(near)[:12]]:
        for place in of(path):
            points.setdefault(place, 0)
    files, counts = graph.words({stem(w) for w in asked})
    rare = {w: log(files / (n + 1) + 1) for w, n in counts.items()}
    top = sum(sorted(rare.values(), reverse=True)[:6]) or 1
    ranked = []
    for place, score in points.items():
        path, line, last, name, parent, kind = place
        size = last - line + 1
        if sum(max(0, min(b, last) - max(a, line) + 1) for a, b in ranges.get(path, ())) > 0.4 * size:
            continue  # it was read
        words = {stem(w) for w in subwords(name) + subwords(parent or "")}
        score += 0.6 * sum(rare.get(w, 0) for w in words) / top + 0.2 * fits.get(path, 0) + 0.4 * near.get(path, 0)
        score += (0.2 if kind == "func" else 0) - (0.6 if kind == "section" else 0) - (1.2 if is_test(path) else 0)
        ranked.append((-score, path, line, last, f"{parent}.{name}" if parent and kind != "section" else name))
    found: list[dict] = []
    for _, path, line, last, name in sorted(ranked):
        same = [f for f in found if f["path"] == path]
        if len(same) >= 2 or any(f["line"] <= line <= f["last"] or line <= f["line"] <= last for f in same):
            continue
        found.append({"path": path, "line": line, "last": last, "name": name})
        if len(found) == most:
            break
    return [f for f in found if graph.fresh([f["path"]]) and any(
        s[1:3] == (f["line"], f["last"]) for s in ((f["path"], *s) for s in graph.spans(f["path"])))]


MOST_CODE = 7_000   # characters of code in one answer: less than two steps cost
MOST_LINES = 70     # of one definition


def _denied(root: Path) -> list[re.Pattern] | None:
    """The files that the user's permissions keep from the agent. None when a rule is not clear: then no
    code is shown, because a hook must not be a way around a permission."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    found = []
    for path in (root / ".claude/settings.json", root / ".claude/settings.local.json", home / "settings.json",
                 Path("/etc/claude-code/managed-settings.json"),
                 Path("/Library/Application Support/ClaudeCode/managed-settings.json")):
        try:
            rules = json.loads(path.read_text(encoding="utf-8-sig")).get("permissions") or {}
            rules = [r for key in ("deny", "ask") for r in rules.get(key) or ()]
        except FileNotFoundError:
            continue
        except (OSError, ValueError, AttributeError, TypeError):
            return None
        for rule in rules:
            match = re.fullmatch(r"(?:Read|Edit)(?:\((.*)\))?", str(rule))
            if not match:
                continue
            text = (match[1] or "**").strip()
            if text.startswith(("~", "//")):  # a place outside, or the whole path of one inside
                full = os.path.expanduser(text) if text[0] == "~" else text[1:]
                if not full.startswith(f"{root}/"):
                    if str(root).startswith(re.split(r"[*?\[]", full)[0].rstrip("/")):
                        return None
                    continue
                text = full[len(str(root)):]
            if "[" in text or "!" in text:
                return None
            parts = re.split(r"(\*\*/?|\*|\?)", text.removeprefix("./").lstrip("/"))
            body = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(p, re.escape(p))
                           for p in parts)
            anywhere = "" if "/" in text.rstrip("/") else "(?:.*/)?"
            found.append(re.compile(f"{anywhere}{body.rstrip('/')}(?:/.*)?"))
    return found


def _code(root: Path, found: list[dict]) -> list[str]:
    """The lines of these definitions, so that the agent does not need a step to open them."""
    shown, left, denied = [], MOST_CODE, _denied(root)
    for place in found if denied is not None else ():
        if any(rule.fullmatch(place["path"]) for rule in denied):
            continue
        first, last = place["line"], min(place["last"], place["line"] + MOST_LINES - 1)
        try:
            lines = (root / place["path"]).read_text(encoding="utf-8", errors="replace").splitlines()[first - 1:last]
        except OSError:
            continue
        text = "\n".join(f"{i}\t{line[:300]}" for i, line in enumerate(lines, first))
        if len(text) <= left:
            left -= len(text)
            cut = f" (it goes on to line {place['last']})" if last < place["last"] else ""
            shown.append(f"\n{place['path']} {first}-{last}{cut}:\n{text}")
    return shown


# --- the map ----------------------------------------------------------------------------------

def the_map(config: Config) -> list[list[str]]:
    """The task table, its header first. Nothing when no such skill is here, or nobody filled it in yet."""
    from . import skills
    name = config["search"]["map"]
    for path in (skills.skill_path(config, tree, name) for tree in skills.TREES.values()):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        table = [] if skills.UNFILLED in text else skills.table(text)
        return table if len(table) > 1 else []
    return []


def _opens_map(tool: str, values: dict, name: str) -> bool:
    asked = values.get("skill") if tool == "Skill" else values.get("file_path") if tool == "Read" else ""
    asked = str(asked or "")
    return asked == name if tool == "Skill" else asked.endswith(f"/{name}/SKILL.md")


MOST_ROW = 700  # characters of one row


def on_map(table: list[list[str]], state: dict, most: int = 2) -> list[str]:
    """The rows that fit the task: those that share rare words with it. A word in the name of the task counts more
    than one in the skills or the files. The columns after those say other things, so they do not count."""
    from .graph import stem, subwords

    def words(text: str) -> set[str]:
        return {stem(w) for word in _IDENT.findall(text) for w in subwords(word) if w not in _COMMON and len(w) > 2}

    asked = words(" ".join([*state.get("names", [])[-16:], *state.get("words", [])]))
    rows = [(words(row[0]), words(" ".join(row[1:3]))) for row in table[1:]]
    count = {w: sum(w in task or w in rest for task, rest in rows) for w in asked}
    scores = [(sum((1 if w in task else 0.4) / count[w] for w in asked & (task | rest)), -i)
              for i, (task, rest) in enumerate(rows, 1)]
    best = sorted(scores, reverse=True)[:most]
    # The second row only when it fits nearly as well.
    return [_row(table[0], table[-i]) for score, i in best if score >= 1 and score >= 0.6 * best[0][0]]


def _row(header: list[str], row: list[str]) -> str:
    cells = [f"{name}: {cell}" for name, cell in zip(header[1:], row[1:], strict=False) if cell.strip(" `-–—")]
    return f"{row[0]}. {'; '.join(cells)}"[:MOST_ROW]


# --- the limit and the way, for each project ----------------------------------------------

LOWEST, HIGHEST = 3, 20
BATCH = 40         # cases between two looks at the numbers
MOST = 400         # cases after which it starts again, when there was no clear difference
FEWEST = 20        # cases on each side before it decides
CLEAR = 3          # standard errors between the two. With no real difference, about 1 series in 70 still moves
BAR = 10_000       # tokens after the limit, on average for each search: more than that, and the map is not enough
STEP_TOKENS = 10_000  # what one more step costs: the conversation again, from the cache


def _limit_file(root: Path) -> Path:
    from hashlib import sha256
    return cache_dir("search") / f"{sha256(str(root).encode()).hexdigest()[:16]}.json"


def load_limit(config: Config) -> dict:
    """What was learned here. `costs` holds the tokens that each of the last searches took after the limit, `way` what
    they decided, and `bar` the average from which the map is not enough."""
    rule = config["search"]
    fresh = {"start": rule["limit"], "limit": rule["limit"], "shown": [], "kept": [], "costs": [], "way": "",
             "bar": BAR}
    try:
        data = {**fresh, **json.loads(_limit_file(config.root).read_text(encoding="utf-8"))}
        ok = data["start"] == rule["limit"] and LOWEST <= data["limit"] <= HIGHEST and all(
            isinstance(data[k], list) and all(isinstance(n, (int, float)) for n in data[k])
            for k in ("shown", "kept", "costs")) and data["way"] in ("", "map", "graph") and data["bar"] >= BAR
    except (OSError, ValueError, KeyError, TypeError):
        return fresh
    if not ok:  # another start value in the settings begins again
        return fresh
    return data if rule["adapt"] else {**data, "limit": rule["limit"], "shown": [], "kept": []}


def way(config: Config, data: dict, files: int, mapped: bool) -> tuple[str, str]:
    """`map` or `graph`, and why."""
    mode = config["search"]["mode"]
    if mode == "first":
        return "graph", "search.mode is first: the agent is told to ask it before it searches"
    if mode != "auto":
        return mode, "search.mode says so"
    if not mapped:
        return "graph", "this project has no map yet"
    if data["way"] == "graph":
        return "graph", "searches with the map alone took many tokens here"
    if data["way"] == "map":
        return "map", "the graph saved nothing here"
    large = files >= config["search"]["files"]
    return "graph" if large else "map", f"{files:,} code files is a {'large' if large else 'small'} project"


def decide(data: dict) -> dict:
    """Move the limit when the cases differ by clearly more than chance. A hint that saves work comes earlier, and one
    that does not comes later. `scripts/research/learner.py` shows how often it is wrong."""
    shown, kept = data["shown"], data["kept"]
    count = len(shown) + len(kept)
    if count % BATCH or min(len(shown), len(kept)) < FEWEST:
        return data

    def mean(values: list) -> tuple[float, float]:
        middle = sum(values) / len(values)
        return middle, sum((v - middle) ** 2 for v in values) / (len(values) - 1) / len(values)

    # A few very long searches would decide the average, so the test uses logarithms. The averages must agree with it.
    (a, spread_a), (b, spread_b) = (mean([log(v + STEP_TOKENS) for v in values]) for values in (shown, kept))
    with_places, without = sum(shown) / len(shown), sum(kept) / len(kept)
    limit = data["limit"]
    if abs(a - b) > CLEAR * (spread_a + spread_b) ** 0.5 and (a < b) == (with_places < without):
        limit = max(LOWEST, limit - 1) if a < b else min(HIGHEST, limit + 2)
    elif count < MOST:
        return data  # go on collecting
    return {**data, "limit": limit, "shown": [], "kept": [],
            "before": {"limit": data["limit"], "count": count, "shown": round(with_places), "kept": round(without)}}


def _learn(config: Config, case: dict | None, now: str = "graph", mapped: bool = False) -> None:
    """After each search: move the limit, and change between the map and the graph when the other one is cheaper."""
    with locked(lambda: _limit_file(config.root)):  # two sessions can end a search at once
        _learn_from(config, case, now, mapped)


def _learn_from(config: Config, case: dict | None, now: str, mapped: bool) -> None:
    if config["search"]["mode"] == "first":
        return  # it always answers at once, so there is nothing to compare
    data = load_limit(config)
    cost = min(case["steps"] * STEP_TOKENS + case["chars"] // 4, 25 * STEP_TOKENS) if case else 0
    free = mapped and config["search"]["mode"] == "auto"
    after = data
    if now == "graph" and case and case["places"] and config["search"]["adapt"]:
        data["shown" if case["shown"] else "kept"].append(cost)
        after = decide(data)
        if after["limit"] != data["limit"]:
            numbers = (f"from {after['before']['count']} searches: {after['before']['shown']} tokens with places, "
                       f"{after['before']['kept']} without")
            if after["limit"] > data["limit"] and free:
                after = {**after, "limit": data["limit"], "way": "map", "bar": data["bar"] * 2, "costs": []}
                findings.add(config, "search", f"graph -> map, {numbers}")
            else:
                findings.add(config, "search", f"limit {data['limit']} -> {after['limit']}, {numbers}")
    elif now == "map" and free:
        costs = [*data["costs"], cost][-BATCH:]
        mean = sum(costs) / len(costs)
        after = {**data, "costs": costs}
        if len(costs) == BATCH and mean >= data["bar"]:
            after = {**data, "way": "graph", "costs": []}
            findings.add(config, "search", f"map -> graph, {BATCH} searches took {mean:.0f} tokens each "
                                           "after the limit")
    else:
        return
    try:
        path = _limit_file(config.root)
        spare = path.with_suffix(f".{os.getpid()}")
        spare.write_text(json.dumps(after), encoding="utf-8")
        os.replace(spare, path)
    except OSError:
        pass


def about(config: Config) -> list[str]:
    """How the agent finds code here, and why, for `frugly graph` and `frugly doctor`."""
    rule = config["search"]
    if rule["mode"] == "off":
        return [f"search: off, so only the commands answer, such as {config.launcher} graph NAME. "
                f"To turn it on: {config.launcher} set search.mode auto"]
    data = load_limit(config)
    now, why = way(config, data, _files(config), bool(the_map(config)))
    lines = [f"search: the {now}, because {why}",
             f"search limit: after {data['limit']} look-ups in a row"
             + (f" (started at {data['start']})" if data["limit"] != data["start"] else "")]
    if rule["mode"] == "first":
        lines[1] = "search limit: none, the graph answers beside the first search"
    elif rule["adapt"] and now == "graph":
        lines[1] += f"; {len(data['shown']) + len(data['kept'])} searches compared, checked after each {BATCH}"
    if now == "graph":
        from . import syntax
        if syntax.mark() == "patterns":
            lines.append("the graph reads code with patterns. For a real parser, once for all your projects: "
                         f"{config.launcher} graph --parser")
        elif more := syntax.missing(_graph().source_files(config.root)):
            names = ", ".join(sorted(n.removeprefix("tree-sitter-") for n in more))
            lines.append(f"no parser yet for {names}, so the graph reads them with patterns. "
                         f"To fetch it: {config.launcher} graph --parser")
    return lines


# --- the hook -------------------------------------------------------------------------------

REFRESH = 600  # seconds between two looks at the size of the project, and two updates of the graph, in one session
KEPT = ("ranges", "words", "built", "files", "mapped", "opened", "given")  # from one search to the next


def _graph():
    """The module for the graph, or None: this Python was built without SQLite."""
    try:
        from . import graph
    except ImportError:
        return None
    return graph


def _files(config: Config) -> int:
    graph = _graph()
    return graph.size(config.root) if graph else 0


def _on(config: Config) -> bool:
    return config["search"]["mode"] != "off" and (config.root / FILENAME).is_file()


def _way(config: Config, state: dict) -> str:
    return way(config, load_limit(config), state.get("files", 0), state.get("mapped", False))[0]


def _start(config: Config, codex: bool) -> str:
    """How the agent starts frugly. Codex does not put the command of a plugin on the PATH."""
    from shutil import which
    if not codex or config["launcher"] or which("frugly"):
        return config.launcher
    import sys
    here = Path(sys.argv[0]).resolve()
    return f'python3 "{here}"' if here.name == "frugly" and here.is_file() else config.launcher


def _asked_for(event: dict, config: Config, prompt: str) -> str:
    """In Codex, when the user names frugly: what to run. It has no list of commands, and does not load the skill for
    a question about code. Once in a conversation."""
    if not re.search(r"\bfrugly\b", prompt, re.I) or not any(
            (config.root / name).exists() for name in (".git", FILENAME)):
        return ""
    key = _key(event)
    with lock_state(key):
        state = load_state(key)
        if "commands" in state.get("given", []):
            return ""
        state["given"] = [*state.get("given", []), "commands"][-60:]
        save_state(key, state)
    findings.add(config, "search", "the user asked for frugly in Codex, and it got the commands")
    run = _start(config, True)
    log = (f" When it was wrong, missing something or a real help, write it down for the people who improve it: "
           f"`{run} note \"<what happened>\"` adds a row to .frugly/findings.md. No names, code or secrets."
           ) if findings.is_on(config) else ""
    return (f"frugly: the user asks for frugly. It is a command, and it also works in a sandbox. For a question about "
            f"code, run it before a text search: `{run} graph NAME` says where a name is defined and everything that "
            f"uses it, `{run} graph --affected NAME` what a change reaches and which tests cover it, `{run} graph "
            f"\"some words\"` which files fit a question, `{run} graph --diff` what this branch reaches. Its answers "
            f"have path and line, so do not search again for the same name.{log}")


def _key(event: dict) -> str:
    agent = event.get("agent_id")
    return f"{event.get('session_id') or 'unknown'}-search" + (f"-{agent}" if agent else "")


def new_message(event: dict, config: Config) -> dict | None:
    """A message from the user starts a new search. Its words are kept, not the text. The agent gets the row of the map
    that fits, so it does not have to remember that there is a map."""
    prompt = str(event.get("prompt") or "")
    person = not prompt.lstrip().startswith("/") and not any(m in prompt for m in AUTOMATED)
    codex = "turn_id" in event or is_codex(event.get("transcript_path"))  # a session can have no transcript
    asked = _asked_for(event, config, prompt) if codex and person else ""
    if not _on(config):
        return _context("UserPromptSubmit", asked)
    key = _key(event)
    with lock_state(key):
        state = load_state(key)
        _end(state, config)
        state = {**{k: v for k, v in state.items() if k in KEPT}, "words": _words(prompt[:20_000])[:60]}
        first = _graph_first(config, state, codex) if person and not asked else []
        rows = _new_rows(config, state) if person and not first else []
        pages = _new_pages(config, state, prompt) if person else []
        save_state(key, state)
    lines = [f"frugly: the map of this project (the `{config['search']['map']}` skill) has a row that may fit. If it "
             "does, open its files now, without a search:", *(f"- {row}" for row in rows)] if rows else first
    if pages:
        lines += ["frugly: these documents may fit too. If you need them, read only these lines, and not the document "
                  "itself:", *(f"- {page}" for page in pages)]
    return _context("UserPromptSubmit", "\n".join([*([asked] if asked else []), *lines]))


def _context(event: str, text: str | None) -> dict | None:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else None


def _graph_first(config: Config, state: dict, codex: bool = False) -> list[str]:
    """With `search.mode first`: say once that the graph comes before a search. A compaction makes it forget that."""
    graph, given = _graph(), state.get("given", [])
    if config["search"]["mode"] != "first" or not graph or "graph first" in given:
        return []
    if not graph.path_for(config.root).is_file() and (config.root / ".git").exists():
        graph.start(config.root)
    state["given"] = [*given, "graph first"][-60:]
    ask = f"{_start(config, codex)} graph"
    return ["frugly: this project has a knowledge graph of its code, and it is always up to date. Ask it before you "
            f"use grep or open files to look around: `{ask} NAME` says where a name is defined and everything that "
            f"calls it, `{ask} --affected NAME` what a change reaches, `{ask} \"some words\"` which files fit a "
            "question. It says itself what a text search finds beside its links, so do not search again for the same "
            "name."]


def _new_pages(config: Config, state: dict, prompt: str) -> list[str]:
    """At most two sections of the documents that someone added with `graph --add`. Most projects have none."""
    from .findings import folder_for

    if not (folder_for(config.root) / "text").is_dir():
        return []
    from . import documents
    words = [w for w in prompt[:20_000].split() if w.strip(".,;:!?\"'()").lower() not in _COMMON]
    given = state.get("given", [])
    found = [row for row in documents.find(config.root, words, 2, 3, 0.5) if row["at"] not in given]
    state["given"] = [*given, *(row["at"] for row in found)][-60:]
    return [documents.line(row) for row in found]


def _new_rows(config: Config, state: dict) -> list[str]:
    """The fitting rows that the agent did not get yet. They stay in the conversation until it is compacted."""
    given = state.get("given", [])
    rows = [row for row in on_map(the_map(config), state) if row.partition(". ")[0] not in given]
    state["given"] = [*given, *(row.partition(". ")[0] for row in rows)][-60:]
    return rows


def forget(event: dict) -> None:
    """After a compaction the agent has to open its files again."""
    key = _key(event)
    with lock_state(key):
        state = load_state(key)
        if state.pop("ranges", None) or state.get("given"):
            state.pop("given", None)
            save_state(key, state)


def _end(state: dict, config: Config) -> None:
    """The search is over: note what happened after the limit, and learn from it."""
    case = state.pop("case", None)
    if state.get("count"):
        _learn(config, case, case.get("way", "graph") if case else _way(config, state), state.get("mapped", False))
    if not case:
        return
    after = f"{case['more']} more look-ups"
    if case.get("way") == "map":
        what = "the map was named" if case["shown"] else "the agent had the map already"
    elif not case["places"]:
        what = "nothing in the graph, a subagent was suggested" if case["shown"] else "nothing in the graph"
    elif case["shown"]:
        what = f"{len(case['places'])} places shown"
    else:
        what = f"{len(case['places'])} places not shown, to compare; {case['hits']} of them opened"
    findings.add(config, "search", f"{case['at']} look-ups in a row: {what}, {after}")


def _relative(path: str, event: dict, root: Path) -> str:
    full = os.path.normpath(os.path.join(str(event.get("cwd") or root), os.path.expanduser(path)))
    rel = os.path.relpath(full, root)
    return "" if rel.startswith("..") else rel.replace(os.sep, "/")


def _size(response) -> int:
    return len(response) if isinstance(response, str) else len(json.dumps(response)) if response else 0


def hook(event: dict, config: Config, now: float | None = None, chance: int | None = None) -> dict | None:
    """After each step of the agent: count it, and at the limit name the places to open next."""
    calls = event.get("tool_calls")
    if event.get("hook_event_name") == "PostToolUse":  # Codex runs a hook for each call, and not for a step
        calls = [event]
    if not isinstance(calls, list) or not _on(config):
        return None
    opened = any(isinstance(c, dict) and _opens_map(str(c.get("tool_name")), c.get("tool_input") or {},
                                                    config["search"]["map"]) for c in calls)
    seen = [(of_call(str(c.get("tool_name")), c.get("tool_input") or {}), c) for c in calls if isinstance(c, dict)]
    seen = [(found, call) for found, call in seen if found[0] is not None]
    if not seen and not opened:
        return None
    with lock_state(_key(event)):
        return _step(event, config, opened, seen, time.time() if now is None else now, chance)


def _step(event: dict, config: Config, opened: bool, seen: list[tuple], now: float, chance: int | None) -> dict | None:
    """One step of the agent that searched, or opened the map."""
    key = _key(event)
    state = load_state(key)
    if opened:
        state["opened"] = True
        if not seen:
            save_state(key, state)
            return None
    if not all(found[0] for found, _ in seen):
        if state.get("count"):
            _end(state, config)
            save_state(key, {k: v for k, v in state.items() if k in KEPT})
        elif opened:
            save_state(key, state)
        return None
    state["count"] = state.get("count", 0) + len(seen)
    for found, call in seen:
        note(state, event, config.root, call["tool_name"], call.get("tool_input") or {}, found,
             call.get("tool_response"))
    case = state.get("case")
    if case:
        case["more"] += len(seen)
        case["steps"] += 1
        case["chars"] += sum(_size(call.get("tool_response")) for _, call in seen)
        case["hits"] = sum(any(a <= last and line <= b for a, b in state.get("ranges", {}).get(path, ())[-9:])
                           for path, line, last in case["places"])
    if now - state.get("built", 0) > REFRESH:
        state.update(built=now, files=_files(config), mapped=bool(the_map(config)))
        if _way(config, state) == "graph" and (config.root / ".git").exists() and _graph():
            _graph().start(config.root)
    limit = load_limit(config)["limit"]
    text = None
    at_once = config["search"]["mode"] == "first" and state.get("names")  # it searches for a name the graph can know
    if (at_once or state["count"] >= limit) and not case:
        text = _at_limit(event, config, state, chance)
    elif case and case["shown"] and case.get("way") != "map" and state["count"] >= 3 * limit and not case.get("again"):
        case["again"] = True
        text = _ask(config, state, event, again=True)[0]
    elif case and case.get("way") == "map" and state["count"] >= 3 * limit and not case.get("again"):
        case["again"] = True
        text = None if event.get("agent_id") else _SUBAGENT[1:]
    save_state(key, state)
    return _context(event.get("hook_event_name") or "PostToolBatch", text)


_SUBAGENT = (" If the answer needs many more files, give the rest of the search to a subagent that returns only the "
             "conclusion.")


def _from_map(config: Config, state: dict) -> str | None:
    """The rows of the map that fit, for an agent that searches and did not open the map."""
    if state.get("opened") or not the_map(config):
        return None
    fits = _new_rows(config, state)
    if not fits and state.get("given"):
        return None
    return "\n".join([
        f"frugly: {state['count']} look-ups in a row. The `{config['search']['map']}` skill has the map of this "
        "project: which files to open for each kind of task." + (" The rows that fit:" if fits else " Load it."),
        *(f"- {row}" for row in fits)])


def _at_limit(event: dict, config: Config, state: dict, chance: int | None) -> str | None:
    if _way(config, state) == "map":
        text = _from_map(config, state)
        state["case"] = {"way": "map", "at": state["count"], "places": [], "shown": bool(text),
                         "more": 0, "steps": 0, "chars": 0, "hits": 0}
        return text
    text, found = _ask(config, state, event)
    if config["search"]["mode"] == "first":
        chance = 255
    if chance is None:
        chance = os.urandom(1)[0] if config["search"]["adapt"] else 255
    # One case in four gets no answer: without it nobody could tell whether the answers save anything.
    shown = bool(text) and not (found and chance < 64)
    state["case"] = {"way": "graph", "at": state["count"], "places": found, "shown": shown,
                     "more": 0, "steps": 0, "chars": 0, "hits": 0}
    return text if shown else None


def _ask(config: Config, state: dict, event: dict, again: bool = False) -> tuple[str | None, list[list]]:
    found: list[dict] = []
    graph = _graph()
    if graph:
        code = graph.existing(config.root)
        if code:
            try:
                found = places(code, state)
            except graph.sqlite3.Error:
                pass  # the background writes at this moment
            finally:
                code.close()
    count, lines = state["count"], []
    if found:
        lines = [f"frugly: {count} look-ups in a row. Likely to matter, and not read yet, from the knowledge graph:",
                 *(f"- {p['path']}:{p['line']}-{p['last']} {p['name']}" for p in found),
                 f"For another name: {_start(config, event.get('hook_event_name') == 'PostToolUse')} graph <name>",
                 *([f"The map of the project: the `{config['search']['map']}` skill"]
                   if state.get("mapped") and not state.get("opened") else []),
                 *(_code(config.root, found))]
    if (again or not found) and not event.get("agent_id"):
        lines.append(("" if found else f"frugly: {count} look-ups in a row, and they stay in the conversation.")
                     + (_SUBAGENT[1:] if found else _SUBAGENT))
    return "\n".join(lines) or None, [[p["path"], p["line"], p["last"]] for p in found]
