"""Requests over HTTP: which function of a backend answers the call that a frontend makes, also in another repository.

One side names a path in a route table, a decorator or a file name. The other side names it in `fetch("/orders")` or
`api.get(...)`. Both are read with patterns, because each framework writes them in its own way. Then the paths are
compared, without what stands before them on every server, such as `/api/v1`.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

VERBS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
_V = "get|post|put|patch|delete|head|options"
_BEFORE = re.compile(r"^(?:api|rest|v\d+)$", re.I)
_SERVER = re.compile(r"(?:^|\.)(?:app|router|server|fastify|hono|\w*[rR]outer|\w*[rR]outes?)$")
_CLIENT = re.compile(r"(?i)^(?:\w*(?:fetch|request|axios)\w*|useSWR\w*|ky|got)$")


class Http(NamedTuple):
    line: int
    # `serves` or `requests`; `mounts`: a prefix for the routes of a function or a file; `names`: a constant with a path
    side: str
    method: str    # empty when it is not said
    path: str      # `/orders/{}`
    name: str = ""  # the function that answers, or the one that sends the request
    on: str = ""    # what stands before its dot


# --- reading --------------------------------------------------------------------------------------

def _close(text: str, at: int, pair: str = "()") -> int:
    """The end of the bracket that opens at `at`. Brackets inside of strings do not count."""
    deep, quote, i, end = 0, "", at, min(len(text), at + 60_000)
    while i < end:
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote or (c == "\n" and quote != "`"):
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c == pair[0]:
            deep += 1
        elif c == pair[1]:
            deep -= 1
            if not deep:
                return i
        i += 1
    return end


def _parts(text: str) -> list[str]:
    """The arguments of a call."""
    found, deep, quote, start, i = [], 0, "", 0, 0
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c in "([{":
            deep += 1
        elif c in ")]}":
            deep -= 1
        elif c == "," and not deep:
            found.append(text[start:i].strip())
            start = i + 1
        i += 1
    return [p for p in [*found, text[start:].strip()] if p]


def clean(path: str) -> str:
    """`https://x.org/api/orders/${id}?all=1` and `/orders/:id` as `/api/orders/{}` and `/orders/{}`."""
    path = re.sub(r"^\w+://[^/`'\"]*", "", path)
    path = re.sub(r"\$\{(?:[^{}]|\{[^{}]*\})*\}", "\0", path).partition("?")[0].partition("#")[0]
    parts = []
    for part in path.split("/"):
        if part != "\0" and part.endswith("\0") and part.strip("\0"):
            part = part.rstrip("\0")  # `/orders${query}`
        if part.startswith("@") and not parts:
            parts.append(part)  # `${API}/orders`, with API from another file
            continue
        if "\0" in part or re.match(r"^(?::|\{|<|\[|\*|%[sdv]|\$\w)", part) or "{" in part:
            part = "{}"
        if part:
            parts.append(part)
    return "/" + "/".join(parts)


def key(path: str) -> tuple[str, ...]:
    parts = [p for p in path.split("/") if p]
    while len(parts) > 1 and _BEFORE.match(parts[0]):
        parts.pop(0)
    return tuple(parts)


def read(text: str, language: str, rel: str) -> list[Http]:
    if language not in ("go", "script", "python", "java", "ruby", "php", "rust") or len(text) > 600_000:
        return []
    found = {"go": _go, "script": _script, "python": _python, "java": _java, "ruby": _ruby, "php": _php,
             "rust": _rust}[language](text, rel)
    lines = text.splitlines()
    return [h for h in dict.fromkeys(found)
            if not lines[h.line - 1].lstrip().startswith(("//", "#!", "* ", "/*", "# ")) and h.path != "/{}"]


class _Text:
    def __init__(self, text: str) -> None:
        self.text = text
        self.starts = [m.end() for m in re.finditer(r"\n", text)]
        self.scopes: list[tuple[int, int, str]] = []  # a prefix holds from here to there
        self.names: list[tuple[int, str, str]] = []   # from here on, this variable stands for this prefix

    def line(self, at: int) -> int:
        from bisect import bisect_right
        return bisect_right(self.starts, at) + 1

    def prefix(self, at: int, on: str = "") -> str:
        own = [p for start, name, p in self.names if start < at and name == on]
        around = "".join(p for a, b, p in self.scopes if a < at < b)
        return around + (own[-1] if own else "")

    def group(self, at: int, on: str, path: str, name: str) -> None:
        self.names.append((at, name, self.prefix(at, on) + "/" + path.strip("/")))


def _handler(argument: str) -> tuple[str, str]:
    """The name in `h.Create`, `http.HandlerFunc(h.Create)`, `h.Chart(key)`, and what stands before it."""
    if re.match(r"(?:async\s+)?(?:func|function)\b|\(.*=>|^\w+\s*=>", argument, re.S):
        return "", ""
    bare = argument
    while (inner := re.match(r"[\w.]+\(\s*([\w.$]+)\s*\)$", bare)) and "." in inner[1]:
        bare = inner[1]
    whole = re.match(r"([\w.$]+)", bare)
    on, _, name = whole[1].rpartition(".") if whole else ("", "", "")
    return name, on


_GO_ROUTE = re.compile(r"\.\s*(Get|Post|Put|Patch|Delete|Head|Options|GET|POST|PUT|PATCH|DELETE|HEAD|"
                       r"OPTIONS|HandleFunc|Handle|Any|Method|MethodFunc)\(\s*(?:(?:http\.Method|\")(\w+)\"?\s*,\s*)?"
                       r"\"([^\"\n]*)\"\s*,")
_GO_NEW = re.compile(r"\bNewRequest(?:WithContext)?\(\s*(?:[\w.()]+\s*,\s*)??(?:http\.Method(\w+)|\"(\w+)\")\s*,\s*"
                     r"(?:[\w.]+\s*\+\s*)?\"([^\"\n]*)\"")


def _go(text: str, rel: str) -> list[Http]:
    t, found = _Text(text), []
    for m in re.finditer(r"\.(?:Route|PathPrefix)\(\s*\"([^\"\n]*)\"\s*,\s*func\s*\([^)]*\)\s*\{", text):
        t.scopes.append((m.end() - 1, _close(text, m.end() - 1, "{}"), "/" + m[1].strip("/")))
    for m in re.finditer(r"\b(\w+)\s*:?=\s*([\w.]+)\.(?:Group|PathPrefix)\(\s*\"([^\"\n]*)\"", text):
        t.group(m.end(), m[2], m[3], m[1])
    for m in _GO_ROUTE.finditer(text):
        path, method, verb = m[3], (m[2] or "").upper(), m[1].upper()
        if verb in VERBS:
            method = verb
        elif " /" in path:  # Go 1.22: "GET /orders/{id}"
            method, _, path = path.partition(" ")
        if path and not path.startswith("/"):
            continue
        end = _close(text, text.index("(", m.start()))
        more = re.match(r"\)\.Methods\(\s*(?:http\.Method|\")(\w+)", text[end:end + 60])
        arguments = _parts(text[m.end():end])
        if not arguments or arguments[0] in ("nil",):
            continue  # `http.Get("/x", nil)`: a request
        on = re.search(r"([\w.]+)$", text[max(0, m.start() - 80):m.start()])
        name, before = _handler(arguments[-1])
        found.append(Http(t.line(m.start(1)), "serves", (more[1] if more else method).upper(),
                          clean(t.prefix(m.start(), on[1] if on else "") + "/" + path.strip("/")), name, before))
    for m in re.finditer(r"(?<![\w.])(?:[\w.]+\.)?(\w+)\(\s*(\w+)\s*[,)]", text):  # `registerOrders(r, deps)`
        prefix = t.prefix(m.start(), m[2])
        if prefix and m[1] not in ("func", "Use", "With") and m[1].upper() not in VERBS:
            found.append(Http(t.line(m.start()), "mounts", "", clean(prefix), m[1]))
    for m in re.finditer(r"\bhttp\.(Get|Post|Head|PostForm)\(\s*(?:[\w.()]+\s*\+\s*)?"
                         r"\"(https?://[^\"\n]*|/[^\"\n]*)\"\s*(?:\)|\+|,\s*(?:\"|nil|url\.))", text):
        found.append(Http(t.line(m.start()), "requests", m[1].upper().removesuffix("FORM"), clean(m[2])))
    for m in _GO_NEW.finditer(text):
        found.append(Http(t.line(m.start()), "requests", (m[1] or m[2]).upper(), clean(m[3])))
    return [h for h in found if h.path != "/" or h.side == "serves"]


_JS_CALL = re.compile(r"(?<![\w$.])((?:[\w$]+(?:\(\))?\s*\??\.\s*)*)([\w$]+)\s*(?=[<(])")
_JS_LITERAL = re.compile(r"[`'\"]((?:https?://|/|\$\{)[^`'\"\n]*)[`'\"]")


def _script(text: str, rel: str) -> list[Http]:
    t, found = _Text(text), []
    path = re.search(r"(?:^|/)(?:app|routes)/((?:.+/)?)(?:route|\+server)\.[jt]sx?$", rel)
    if path:  # Next.js and SvelteKit: the folders are the path
        parts = "/".join(p for p in path[1].split("/") if not re.match(r"\(.*\)$", p))
        for m in re.finditer(rf"^export\s+(?:async\s+)?(?:function\s+|const\s+)({'|'.join(VERBS)})\b", text, re.M):
            found.append(Http(t.line(m.start()), "serves", m[1], clean("/" + parts), m[1]))
    path = re.search(r"(?:^|/)pages/(api/.+?)(?:/index)?\.[jt]sx?$", rel)
    if path and (m := re.search(r"export\s+default\s+(?:async\s+)?(?:function\s+)?(\w+)", text)):
        found.append(Http(t.line(m.start()), "serves", "", clean("/" + path[1]), m[1]))
    nest = re.search(r"@Controller\(\s*(?:\{[^}]*path:\s*)?['\"`]([^'\"`]*)", text)
    if "@Controller(" in text:
        for m in re.finditer(rf"@({_V})\(\s*(?:['\"`]([^'\"`]*)['\"`])?\s*\)", text, re.I):
            after = re.search(r"\)\s*(?:@\w+\((?:[^()]|\([^()]*\))*\)\s*)*(?:(?:public|private|async)\s+)*(\w+)\s*\(",
                              text[m.end() - 1:m.end() + 1500])
            found.append(Http(t.line(m.start()), "serves", m[1].upper(),
                              clean(f"/{nest[1] if nest else ''}/{m[2] or ''}"), after[1] if after else "", ":"))
    literals, calls = {}, []  # `calls`: from where to where the requests stand

    def literal(argument: str, at: int, deep: int = 0) -> str:
        """The path in an argument: a string, a variable of this file, or a string in a call such as `url("/x")`."""
        if m := re.match(r"[`'\"]", argument):
            value = argument[1:_quote(argument, 0)]
            lead = re.match(r"\$\{\s*([\w$.]+)\s*\}", value) if m[0] == "`" else None
            if lead:
                value = (literal(lead[1], at, deep + 1) if deep < 3 else "") + value[lead.end():]
            return value if value.startswith(("/", "http", "@")) else ""
        if re.match(r"[A-Z][\w$]*(?:\.\w+)+$", argument):
            return f"@{argument}"
        if name := re.match(r"([\w$]+)$", argument):
            if name[1] not in literals:
                literals[name[1]] = [(m.end(), text[m.end():m.end() + 1200]) for m in re.finditer(
                    rf"\b(?:const|let|var)\s+{re.escape(name[1])}\s*(?::[^=\n]+)?=\s*(?!=)", text)]
            near = [e for e in literals[name[1]] if e[0] < at] or literals[name[1]]
            if near and deep < 3:
                value = near[-1][1]
                value = re.split(r";|\n\s*\n|\n(?=\s*(?:const|let|return|if)\b)", value, maxsplit=1)[0]
                return literal(value.strip(), near[-1][0], deep + 1) or next(
                    (found for m in _JS_LITERAL.finditer(value) if (found := literal(m[0], near[-1][0], deep + 1))), "")
            return f"@{name[1]}" if name[1].isupper() else ""
        if re.match(r"(?:new\s+)?[\w$.]+\(|\(?[\w$.!]+\s*\?|\(", argument):
            for m in _JS_LITERAL.finditer(argument):
                if deep < 3 and (value := literal(m[0], at, deep + 1)):
                    return value
        return ""

    for m in _JS_CALL.finditer(text):
        on, name = re.sub(r"\s|\?", "", m[1]).rstrip("."), m[2]
        verb = name.lower() if name.lower() in VERBS_LOW else "delete" if name == "del" else ""
        if not verb and not _CLIENT.match(name) and name not in ("use", "route", "group", "basePath"):
            continue
        at = m.end()
        if text[at] == "<":
            at = _close(text, at, "<>") + 1
            if text[at:at + 1] != "(":
                continue
        end = _close(text, at)
        arguments = _parts(text[at + 1:end])
        if not arguments or re.search(r"\bfunction\s*$", text[max(0, m.start() - 12):m.start()]):
            continue
        if _SERVER.search(on) or name in ("use", "route", "group", "basePath"):
            first = re.match(r"[`'\"]([^`'\"]*)[`'\"]$", arguments[0])
            if not first or not (_SERVER.search(on) or name == "use"):
                continue
            if name == "use" and len(arguments) > 1:
                target, before = _handler(arguments[-1])
                found.append(Http(t.line(m.start()), "mounts", "", clean("/" + first[1].strip("/")), before or target))
            elif verb and len(arguments) > 1:
                target, before = _handler(arguments[-1])
                found.append(Http(t.line(m.start()), "serves", verb.upper(), clean(first[1]), target, before))
            continue
        path = literal(arguments[0], m.start())
        if not path or len(key(clean(path))) == 0:
            continue
        calls.append((m.start(), end))
        said = re.search(r"\bmethod:\s*['\"`](\w+)", text[at:end])
        found.append(Http(t.line(m.start()), "requests", (verb or (said[1] if said else "GET")).upper(), clean(path),
                          name if name != verb else on.rpartition(".")[2]))
    for m in re.finditer(r"^export\s+const\s+([A-Z][\w$]*)\s*(?::[^=\n]+)?=\s*(?:[`'\"](/[^`'\"\n]*)[`'\"]|\{)",
                         text, re.M):
        if m[2]:
            found.append(Http(t.line(m.start()), "names", "", clean(m[2]), m[1]))
            continue
        inner = text[m.end():_close(text, m.end() - 1, "{}")]
        for part in re.finditer(r"\b(\w+)\s*:\s*[`'\"](/[^`'\"\n]*)[`'\"]", inner):
            found.append(Http(t.line(m.end() + part.start()), "names", "", clean(part[2]), f"{m[1]}.{part[1]}"))
    for m in _SAID.finditer(text):  # `<Select url="/api/shops">`: something else sends the request
        if not any(a <= m.start() < b for a, b in calls) and (m["name"] or "") not in literals:
            found.append(Http(t.line(m.start()), "said", "", clean(m["one"] or m["two"])))
    return found


_SAID = re.compile(r"(?:\b(?:const|let|var)\s+(?P<name>[\w$]+)\s*(?::[^=\n]+)?=\s*)?"
                   r"(?:(?P<a>['\"`])(?P<one>/(?:api|v\d+|rest)/[^'\"`\s]+)(?P=a)|"
                   r"\b(?:\w*[uU]rl|\w*[eE]ndpoint)\s*[=:]\s*\{?\s*(?P<b>['\"`])(?P<two>/[^'\"`\s]+)(?P=b))")
VERBS_LOW = tuple(v.lower() for v in VERBS)


def _quote(text: str, at: int) -> int:
    """The end of the string that opens here. A template can hold strings of its own."""
    quote, i, deep = text[at], at + 1, 0
    while i < len(text):
        if text[i] == "\\":
            i += 1
        elif quote == "`" and text[i:i + 2] == "${":
            deep += 1
        elif deep and text[i] == "}":
            deep -= 1
        elif text[i] == quote and not deep:
            return i
        i += 1
    return len(text)


_PY_NEXT = re.compile(r"\n\s*(?:async\s+)?def\s+(\w+)")


def _python(text: str, rel: str) -> list[Http]:
    t, found = _Text(text), []
    for m in re.finditer(r"^(\w+)\s*=\s*(?:\w+\.)?(?:APIRouter|Blueprint)\(([^)]*)\)", text, re.M):
        prefix = re.search(r"\b(?:url_)?prefix\s*=\s*['\"]([^'\"]*)", m[2])
        if prefix:
            t.group(m.end(), "", prefix[1], m[1])
    for m in re.finditer(rf"^\s*@(\w+)\.({_V}|route|websocket)\(\s*(?:path\s*=\s*)?['\"]([^'\"]*)['\"]([^\n]*)",
                         text, re.M):
        after = _PY_NEXT.search(text, m.end())
        methods = re.findall(r"['\"](\w+)['\"]", m[4]) if m[2] == "route" and "methods" in m[4] else [
            m[2].upper() if m[2] in VERBS_LOW else "GET" if m[2] == "route" else ""]
        for method in methods:
            found.append(Http(t.line(m.start(1)), "serves", method, clean(f"{t.prefix(m.start(), m[1])}/{m[3]}"),
                              after[1] if after else ""))
    if rel.endswith("urls.py"):  # Django
        for m in re.finditer(r"\b(?:re_)?path\(\s*r?['\"]\^?([^'\"$]*)\$?['\"]\s*,\s*([\w.]+)(\()?", text):
            if m[2] == "include":
                continue
            name, before = _handler(m[2].removesuffix(".as_view"))
            found.append(Http(t.line(m.start()), "serves", "", clean("/" + m[1]), name, before))
    for m in re.finditer(r"\.include_router\(\s*([\w.]+)([^)]*)\)", text):
        prefix = re.search(r"\bprefix\s*=\s*['\"]([^'\"]*)", m[2])
        if prefix:
            on, _, name = m[1].rpartition(".")
            found.append(Http(t.line(m.start()), "mounts", "", clean(prefix[1]), on.rpartition(".")[2] or name))
    for m in re.finditer(rf"\b(requests|httpx|\w*client|\w*session|http)\.({_V})\(\s*f?['\"]([^'\"\n]*)['\"]", text):
        path = re.sub(r"^\{\w[\w.]*\}(?=/)", "", m[3])
        if path.startswith(("/", "http")):
            found.append(Http(t.line(m.start()), "requests", m[2].upper(), clean(path)))
    return found


def _java(text: str, rel: str) -> list[Http]:
    """Spring, ASP.NET, and the clients Retrofit (Kotlin, Java) and dio or http (Dart)."""
    t, found = _Text(text), []
    if rel.endswith(".dart"):
        for m in re.finditer(rf"\b(?:\w*[dD]io|\w*[cC]lient|http|\w*[aA]pi)\.({_V})(?:<[^()]*>)?\(\s*"
                             r"(?:Uri\.parse\(\s*)?['\"]([^'\"\n]*)", text):
            path = re.sub(r"^\$(?:\{[^}]*\}|\w+)(?=/)", "", m[2])
            if path.startswith(("/", "http")):
                found.append(Http(t.line(m.start()), "requests", m[1].upper(), clean(re.sub(r"\$(\w+)", "${x}", path))))
        return found
    owner = re.search(r"@RequestMapping\(\s*(?:value\s*=\s*|path\s*=\s*)?\"([^\"]*)\"[^)]*\)\s*"
                      r"(?:@\w+(?:\([^)]*\))?\s*)*(?:public\s+)?(?:abstract\s+)?class\b", text)
    spring = r"@(Get|Post|Put|Patch|Delete|Request)Mapping(?:\(([^)]*)\))?"
    for m in re.finditer(spring, text) if "Mapping" in text else ():
        if owner and owner.start() == m.start():
            continue
        said, method = re.search(r"\"([^\"]*)\"", m[2] or ""), re.search(r"RequestMethod\.(\w+)", m[2] or "")
        after = re.search(r"\n[^\n@/]*?\b(?:fun\s+)?(\w+)\s*\(", text[m.end():m.end() + 1500])
        verb = method[1] if method else "" if m[1] == "Request" else m[1].upper()
        path = clean(f"/{owner[1] if owner else ''}/{said[1] if said else ''}")
        found.append(Http(t.line(m.start()), "serves", verb, path, after[1] if after else "", ":"))
    if rel.endswith(".cs"):
        base = re.search(r"\[Route\(\"([^\"]*)\"\)\][^;{]*?\bclass\s+(\w+?)(?:Controller)?\b", text, re.S)
        for m in re.finditer(r"\[Http(Get|Post|Put|Patch|Delete)(?:\(\"([^\"]*)\"[^)]*\))?\]", text):
            after = re.search(r"\n[^\n\[/]*?\b(\w+)\s*(?:<\w+>)?\(", text[m.end():m.end() + 1500])
            start = re.sub(r"(?i)\[controller\]", base[2].lower(), base[1]) if base else ""
            found.append(Http(t.line(m.start()), "serves", m[1].upper(), clean(f"/{start}/{m[2] or ''}"),
                              after[1] if after else "", ":"))
        for m in re.finditer(r"\.Map(Get|Post|Put|Patch|Delete)\(\s*\"([^\"]*)\"\s*,", text):
            name, before = _handler(_parts(text[m.end():_close(text, text.index("(", m.start()))])[-1:][0]
                                    if text[m.end():m.end() + 1] else "")
            found.append(Http(t.line(m.start()), "serves", m[1].upper(), clean(m[2]), name, before))
    for m in re.finditer(r"@(GET|POST|PUT|PATCH|DELETE)\(\s*\"([^\"]*)\"\s*\)", text):  # Retrofit
        found.append(Http(t.line(m.start()), "requests", m[1], clean("/" + m[2])))
    return found


_RAILS = {"index": ("GET", ""), "create": ("POST", ""), "new": ("GET", "/new"), "show": ("GET", "/{}"),
          "edit": ("GET", "/{}/edit"), "update": ("PATCH", "/{}"), "destroy": ("DELETE", "/{}")}


def _controller(name: str) -> str:
    return "".join(w.capitalize() for w in name.split("_")) + "Controller"


def _ruby(text: str, rel: str) -> list[Http]:
    """The routes of Rails. How far a line stands to the right says which block it is in."""
    if not re.search(r"(?:^|/)routes(?:\.rb$|/)", rel):
        return []
    found: list[Http] = []
    blocks: list[tuple[int, str, str]] = []  # how far right, the prefix, the controller
    for number, line in enumerate(text.splitlines(), 1):
        m = re.match(r"(\s*)(\w+)[ (]+(?::(\w+)|['\"]([^'\"]*)['\"])?(.*)$", line)
        if not m or not m[2] or m[2] == "end":
            continue
        far, word, name, more = len(m[1]), m[2], (m[3] or m[4] or "").strip("/"), m[5]
        while blocks and blocks[-1][0] >= far:
            blocks.pop()
        prefix, owner = blocks[-1][1:] if blocks else ("", "")
        opens = re.search(r"\bdo\s*(?:\|.*\|)?\s*$", line)
        if word in ("resources", "resource") and name:
            path = re.search(r"\bpath:\s*['\"]([^'\"]*)", more)
            path = f"{prefix}/{path[1].strip('/') if path else name}"
            plural = name if word == "resources" or name.endswith("s") else name + "s"
            who = re.search(r"\bcontroller:\s*['\":](\w+)", more)
            who = _controller(who[1] if who else plural)
            said = re.search(r"\b(only|except):\s*(\[[^\]]*\]|:\w+)", more)
            listed = set(re.findall(r"\w+", said[2])) if said else set()
            for action, (verb, rest) in _RAILS.items():
                if (said and (action in listed) != (said[1] == "only")) or (word == "resource" and action == "index"):
                    continue
                rest = rest.replace("/{}", "") if word == "resource" else rest
                found += [Http(number, "serves", v, clean(path + rest), action, who)
                          for v in ((verb, "PUT") if action == "update" else (verb,))]
            if opens:
                blocks.append((far, path + ("/{}" if word == "resources" else ""), who))
        elif word in ("namespace", "scope", "member", "collection") and opens:
            here = f"{prefix}/{name}" if name else prefix
            blocks.append((far, prefix.removesuffix("/{}") if word == "collection" else here, owner))
        elif word.upper() in VERBS and name:
            to = re.search(r"(?:\bto:|=>)\s*['\"]([\w/]*)#(\w+)['\"]", more)
            if not to and not (m[3] and owner):  # `post :close` in the block of `resources :shops`
                continue
            who = _controller(to[1].rpartition("/")[2]) if to else owner
            if "on: :collection" in more:
                prefix = prefix.removesuffix("/{}")
            found.append(Http(number, "serves", word.upper(), clean(f"{prefix}/{name}"), to[2] if to else name, who))
    return found


def _php(text: str, rel: str) -> list[Http]:
    t, found = _Text(text), []
    for m in re.finditer(r"(?:->|Route::)prefix\(\s*['\"]([^'\"]*)['\"]\s*\)[^;{]*?->group\(\s*(?:static\s+)?"
                         r"function\s*\([^)]*\)[^{;]*\{", text):
        t.scopes.append((m.end() - 1, _close(text, m.end() - 1, "{}"), "/" + m[1].strip("/")))
    for m in re.finditer(rf"(?:Route::|->)({_V})\(\s*['\"]([^'\"]*)['\"]\s*,\s*"
                         r"(?:\[\s*\\?([\w\\]+)::class\s*,\s*['\"](\w+)['\"]|['\"]([\w\\]+)@(\w+)['\"])", text):
        found.append(Http(t.line(m.start()), "serves", m[1].upper(),
                          clean(t.prefix(m.start()) + "/" + m[2].strip("/")), m[4] or m[6],
                          (m[3] or m[5]).rpartition("\\")[2]))
    return found


def _rust(text: str, rel: str) -> list[Http]:
    t, found = _Text(text), []
    for m in re.finditer(r"\.route\(\s*\"([^\"]*)\"\s*,", text):  # axum
        for verb in re.finditer(rf"\b({_V})\(\s*([\w:]+)", text[m.end():_close(text, text.index("(", m.start()))]):
            found.append(Http(t.line(m.start()), "serves", verb[1].upper(), clean(m[1]), verb[2].rpartition("::")[2],
                              verb[2].rpartition("::")[0]))
    # actix and Rocket
    for m in re.finditer(rf"#\[({_V})\(\s*\"([^\"]*)\"[^\]]*\]\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)", text):
        found.append(Http(t.line(m.start()), "serves", m[1].upper(), clean(m[2]), m[3]))
    return found


# --- which route a request means --------------------------------------------------------------------

class Table:
    """The routes of one project or of several, to find the one that a request means."""

    def __init__(self, routes) -> None:
        self.whole: dict[tuple, list] = defaultdict(list)  # by its number of parts
        self.ends: dict[str, list] = defaultdict(list)     # by its last word
        for route in routes:  # (method, path, anything)
            parts = key(route[1])
            self.whole[len(parts)].append((parts, route))
            words = [p for p in parts if p != "{}"]
            if words:
                self.ends[words[-1]].append((parts, route))

    def find(self, method: str, path: str) -> tuple[list, bool]:
        """The routes that fit best, and whether the whole path fits."""
        asked = key(path)
        if not any(p != "{}" for p in asked):
            return [], False
        fits = [(self._fit(asked, parts), route) for parts, route in self.whole[len(asked)]
                if route[0] in (method, "") or not method]
        best = max((score for score, _ in fits), default=-1)
        if best >= 0:
            return [route for score, route in fits if score == best], True
        last = [p for p in asked if p != "{}"][-1]
        near = []
        for parts, route in self.ends[last]:
            short, long = sorted((asked, parts), key=len)
            if route[0] in (method, "") and len(short) > 1 and self._fit(long[len(long) - len(short):], short) >= 0:
                near.append((len(short), route))
        most = max((n for n, _ in near), default=0)
        near = [route for n, route in near if n == most]
        return (near, False) if len(near) == 1 else ([], False)

    @staticmethod
    def _fit(asked: tuple, parts: tuple) -> int:
        """How many words are the same, or -1. A route with `{}` takes any word."""
        score = 0
        for a, b in zip(asked, parts, strict=True):
            if a == b:
                score += a != "{}"
            elif b != "{}":
                return -1
        return score


def connect(links) -> None:
    """Join the requests and the routes of one project, and keep both with their definitions, for other projects."""
    from .graph import is_test

    db, rows = links.db, defaultdict(list)
    for file, line, side, method, path, name, on in db.execute(
            "SELECT file, line, side, method, path, name, receiver FROM http ORDER BY file, line").fetchall():
        if side in ("requests", "said") or not is_test(links.paths[file]):
            rows[side].append((file, line, method, path, name, on))
    passed: dict[tuple, list] = defaultdict(list)
    for file, line, name, on in db.execute("SELECT r.file, r.line, n.name, r.receiver FROM refs r JOIN names n "
                                           "ON n.id = r.name WHERE r.kind = 'passes'"):
        passed[file, name].append((line, on))
    mounts: dict[tuple, list] = defaultdict(list)
    for file, line, _, path, name, _ in rows["mounts"]:
        inside = links.holder(file, line)
        for target in _mounted(links, file, name):
            mounts[target].append((path, (links.family[file], inside[3]) if inside else None))

    def before(target, deep: int = 0) -> list[str]:
        found = [up + path for path, outer in mounts.get(target, ())[:8]
                 for up in (before(outer, deep + 1) if outer and deep < 5 and outer != target else [""])]
        return list(dict.fromkeys(found)) or [""]

    keep = []
    for file, line, method, path, name, on in rows["serves"]:
        inside = links.holder(file, line)
        target = _answers(links, file, line, name, on, passed) or (inside[2] if inside else -file)
        prefixes = before((links.family[file], inside[3])) if inside else [""]
        for prefix in prefixes if prefixes != [""] else before(file):
            keep.append(("serves", method, clean(prefix + path), target, line))
    table = Table([(method, path, target) for _, method, path, target, _ in keep])
    known: dict[str, set[str]] = defaultdict(set)
    for _, _, _, path, name, _ in rows["names"]:
        known[name].add(path)
    asked = []
    for file, line, method, path, name, _ in rows["requests"]:
        if path.startswith("/@"):
            first, _, rest = path[2:].partition("/")
            first = first if first in known else ".".join((first.split(".")[0], first.split(".")[-1]))
            start = next(iter(known[first])) if len(known.get(first, ())) == 1 else ""
            path = clean(f"{start}/{rest}")
        if path == "/":
            continue  # `cookies().get(NAME)`
        asked.append((file, line, method, path, name))
    # What the functions that answer a request use to send one themselves goes to another server.
    serving = {file for file, *_ in rows["serves"]}
    away = {name for file, _, _, _, name in asked if file in serving and name and not is_test(links.paths[file])}
    for file, line, method, path, name in asked:
        inside = links.holder(file, line)
        source = inside[2] if inside else -file
        found, whole = table.find(method, path)
        if name in away or file in serving:
            found = [route for route in found if route[1] == path]
        targets = {route[2] for route in found}
        if len(targets) == 1:
            links.add(source, targets.pop(), "requests", int(whole), line)
        keep.append(("requests" if found else "asks", method, path, source, line))  # `asks`: no route here
    for file, line, method, path, _, _ in rows["said"]:
        inside = links.holder(file, line)
        keep.append(("said", method, path, inside[2] if inside else -file, line))
    db.execute("DELETE FROM ways")
    db.executemany("INSERT INTO ways VALUES (?,?,?,?,?)", dict.fromkeys(keep))


def _mounted(links, file: int, name: str) -> list:
    """What a prefix is for: a function that sets up routes, or the file that a router comes from."""
    if links.family[file] == "go":
        return [("go", name)]
    word = re.sub(r"(?i)_?(?:routers?|routes?|controller|api)$", "", name).lower()
    module = links.source.get((file, name))
    homes = {links.number[p] for p in links.find(links.paths[file], module)} if module else {
        i for i in links.imports[file]
        if word and re.split(r"[._-]", os.path.basename(links.paths[i]))[0].lower().rstrip("s") == word.rstrip("s")}
    return list(homes) if len(homes) == 1 else [(links.family[file], name)]


def _answers(links, file: int, line: int, name: str, on: str, passed: dict) -> int | None:
    """The definition that answers a route."""
    if not name:
        return None
    if on == ":" or not on:  # it stands under a decorator, or in this file
        here = [r for r in links.named.get(name, ()) if r[1] == file and r[2] == "func"]
        near = [r for r in here if r[4] >= line] or here
        if near:
            return min(near, key=lambda r: abs(r[4] - line))[0]
    near = [(at - line, o) for at, o in passed.get((file, name), ()) if 0 <= at - line <= 12]
    known = min(near)[1] if near else on
    found = links.call(name, known, file) or links.call(name, on, file)
    if not found and on not in ("", ":"):  # a controller that is named by its type, or the only method with this name
        rows = [r for r in links.named.get(name, ()) if r[3] and links.family[r[1]] == links.family[file]]
        typed = [r for r in rows if r[3] == re.split(r"[.:\\]", on)[-1]]
        found = (typed[0], 1) if len(typed) == 1 else (rows[0], 0) if len(rows) == 1 else None
    return found[0][0] if found else None


# --- other repositories -------------------------------------------------------------------------------

def _file(root: Path) -> Path:
    """It is in `.frugly`, which Git ignores: the other repository lies somewhere else for each developer."""
    from .findings import folder_for
    return folder_for(root) / "repositories"


def others(root: Path) -> list[Path]:
    """The repositories that someone named with `frugly graph --with`."""
    try:
        lines = _file(root).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    base = _file(root).parent.parent.resolve()
    found = [Path(os.path.normpath(base / line)) for line in lines if line.strip()]
    return [p for p in dict.fromkeys(found) if p.is_dir() and p != root.resolve()]


def keep(root: Path, folders: list[Path]) -> None:
    path = _file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    path.write_text("".join(f"{os.path.relpath(p, path.parent.parent.resolve())}\n" for p in folders), encoding="utf-8")
