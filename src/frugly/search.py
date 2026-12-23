"""Look-ups in a row, and what to say when they become many.

A call counts when it searches or reads, also when several run at once. An edit, a test or a message from the
user sets the count to zero. At the limit the graph is asked with the names that the agent searched for, and its answer
goes beside the result that the agent is about to read, so it costs no extra model call.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from . import findings
from .config import Config, cache_dir
from .gate import load_state, save_state
from .shell import commands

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
        elif state == "find" and token.startswith("*") or state == "find" and token.endswith("*"):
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


# --- the limit, for each project ----------------------------------------------------------

LOWEST, HIGHEST = 3, 20
BATCH = 40         # cases between two decisions
STEP_TOKENS = 10_000  # what one more step costs: the conversation again, from the cache


def _limit_file(root: Path) -> Path:
    from hashlib import sha256
    return cache_dir("search") / f"{sha256(str(root).encode()).hexdigest()[:16]}.json"


def load_limit(config: Config) -> dict:
    rule = config["search"]
    fresh = {"start": rule["limit"], "limit": rule["limit"], "shown": [], "kept": []}
    if not rule["adapt"]:
        return fresh
    try:
        data = json.loads(_limit_file(config.root).read_text(encoding="utf-8"))
        ok = data["start"] == rule["limit"] and LOWEST <= data["limit"] <= HIGHEST and all(
            isinstance(data[k], list) and all(isinstance(n, (int, float)) for n in data[k]) for k in ("shown", "kept"))
        return data if ok else fresh  # another start value in the settings begins again
    except (OSError, ValueError, KeyError, TypeError):
        return fresh


def decide(data: dict) -> dict:
    """Move the limit when enough cases differ by more than chance. A hint that saves work comes earlier,
    and one that does not comes later."""
    shown, kept = data["shown"], data["kept"]
    if len(shown) + len(kept) < BATCH or min(len(shown), len(kept)) < BATCH // 8:
        return data

    def mean(values: list) -> tuple[float, float]:
        middle = sum(values) / len(values)
        return middle, sum((v - middle) ** 2 for v in values) / max(1, len(values) - 1) / len(values)

    (a, spread_a), (b, spread_b) = mean(shown), mean(kept)
    limit = data["limit"]
    if abs(a - b) > (spread_a + spread_b) ** 0.5:
        limit = max(LOWEST, limit - 1) if a < b else min(HIGHEST, limit + 2)
    return {**data, "limit": limit, "shown": [], "kept": [],
            "before": {"limit": data["limit"], "shown": round(a), "kept": round(b)}}


def _learn(config: Config, case: dict) -> None:
    data = load_limit(config)
    cost = case["steps"] * STEP_TOKENS + case["chars"] // 4
    data["shown" if case["shown"] else "kept"].append(min(cost, 25 * STEP_TOKENS))
    after = decide(data)
    if after["limit"] != data["limit"]:
        findings.add(config, "search", f"limit {data['limit']} -> {after['limit']}, from {BATCH} searches: "
                                       f"{after['before']['shown']} tokens with places, "
                                       f"{after['before']['kept']} without")
    try:
        path = _limit_file(config.root)
        spare = path.with_suffix(f".{os.getpid()}")
        spare.write_text(json.dumps(after), encoding="utf-8")
        os.replace(spare, path)  # two sessions can end a search at once
    except OSError:
        pass


def about(config: Config) -> list[str]:
    """One line on the limit, for the map."""
    rule = config["search"]
    if not rule["enabled"]:
        return [f"help in a long search: off. To turn it on: {config.launcher} set search.enabled on"]
    data = load_limit(config)
    lines = [f"search limit: after {data['limit']} look-ups in a row"
             + (f" (started at {data['start']})" if data["limit"] != data["start"] else "")]
    if rule["adapt"]:
        lines[0] += f"; {len(data['shown']) + len(data['kept'])} of {BATCH} searches until it is checked again"
    return lines


# --- the hook -------------------------------------------------------------------------------

REFRESH = 600  # seconds between two updates of the graph in one session


def _graph(config: Config):
    """The module for the graph, or None: it is turned off, or this Python was built without SQLite."""
    if not config["search"]["graph"]:
        return None
    try:
        from . import graph
    except ImportError:
        return None
    return graph


def _key(event: dict) -> str:
    agent = event.get("agent_id")
    return f"{event.get('session_id') or 'unknown'}-search" + (f"-{agent}" if agent else "")


def new_message(event: dict, config: Config) -> None:
    """A message from the user starts a new search. Its words are kept, not the text."""
    if not config["search"]["enabled"]:
        return
    key = _key(event)
    state = load_state(key)
    _end(state, config)
    words = _words(str(event.get("prompt") or "")[:20_000])[:60]
    save_state(key, {"ranges": state.get("ranges", {}), "words": words, "built": state.get("built", 0)})


def forget(event: dict) -> None:
    """After a compaction the agent has to open its files again."""
    key = _key(event)
    state = load_state(key)
    if state.pop("ranges", None):
        save_state(key, state)


def _end(state: dict, config: Config) -> None:
    """The search is over: note what happened after the limit, and learn from it."""
    case = state.pop("case", None)
    if not case:
        return
    if case["places"] and config["search"]["adapt"]:
        _learn(config, case)
    after = f"{case['more']} more look-ups"
    if not case["places"]:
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
    rule = config["search"]
    calls = event.get("tool_calls")
    if not rule["enabled"] or not isinstance(calls, list):
        return None
    seen = [(of_call(str(c.get("tool_name")), c.get("tool_input") or {}), c) for c in calls if isinstance(c, dict)]
    seen = [(found, call) for found, call in seen if found[0] is not None]
    if not seen:
        return None
    now = time.time() if now is None else now
    key = _key(event)
    state = load_state(key)
    if not all(found[0] for found, _ in seen):
        if state.get("count"):
            _end(state, config)
            save_state(key, {k: v for k, v in state.items() if k in ("ranges", "words", "built")})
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
    if now - state.get("built", 0) > REFRESH and (config.root / ".git").exists() and _graph(config):
        state["built"] = now
        _graph(config).start(config.root)
    limit = load_limit(config)["limit"]
    text = None
    if state["count"] >= limit and not case:
        text = _at_limit(event, config, state, chance)
    elif case and case["shown"] and state["count"] >= 3 * limit and not case.get("again"):
        case["again"] = True
        text = _ask(config, state, event, again=True)[0]
    save_state(key, state)
    if not text:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolBatch", "additionalContext": text}}


def _at_limit(event: dict, config: Config, state: dict, chance: int | None) -> str | None:
    text, found = _ask(config, state, event)
    if chance is None:
        chance = os.urandom(1)[0] if config["search"]["adapt"] else 255
    # One case in four gets no answer: without it nobody could tell whether the answers save anything.
    shown = bool(text) and not (found and chance < 64)
    state["case"] = {"at": state["count"], "places": found, "shown": shown,
                     "more": 0, "steps": 0, "chars": 0, "hits": 0}
    return text if shown else None


def _ask(config: Config, state: dict, event: dict, again: bool = False) -> tuple[str | None, list[list]]:
    found: list[dict] = []
    graph = _graph(config)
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
        lines = [f"frugly: {count} look-ups in a row. Likely to matter, and not read yet, from the code graph:",
                 *(f"- {p['path']}:{p['line']}-{p['last']} {p['name']}" for p in found),
                 f"For another name: {config.launcher} graph <name>",
                 *(_code(config.root, found))]
    if (again or not found) and not event.get("agent_id"):
        lines.append(("" if found else f"frugly: {count} look-ups in a row, and they stay in the conversation. ")
                     + "If the answer needs many more files, give the rest of the search to a subagent that "
                       "returns only the conclusion.")
    return "\n".join(lines) or None, [[p["path"], p["line"], p["last"]] for p in found]
