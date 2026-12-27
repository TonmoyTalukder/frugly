"""Which names a file takes from other files, and which it passes on: `import { a as b }`, `export { default } from`.

The name in the importing file can be another one than in the file that defines it. A row here says both, so that
`knowledge.py` can follow a name to its definition. Only JavaScript, TypeScript and Python are read.
"""
from __future__ import annotations

import re

LANGUAGES = ("script", "python")
ALL = "*"            # the whole module: `import * as orders`
DEFAULT = "default"  # what `export default` gives, under a name that each importing file chooses

# lines of JavaScript that are only a comment, so an import in them is switched off
_QUIET = re.compile(r"^[ \t]*(?://.*$|\{?/\*(?s:.*?)\*/)", re.M)
_ASIDE = re.compile(r"//[^\n]*|/\*(?s:.*?)\*/|#[^\n]*")
_FROM = r"\s*from\s*['\"](?P<module>[^'\"\n]+)['\"]"
_LATER = r"\(\s*['\"](?P<module>[^'\"\n]+)['\"]\s*\)"
_IMPORT = re.compile(r"\bimport\s+(?:type\s+)?(?:(?P<one>[\w$]+)\s*,?\s*)?"
                     r"(?:\{(?P<names>[^}]*)\}|\*\s*as\s+(?P<all>[\w$]+))?" + _FROM)
_TAKE = re.compile(r"\b(?:const|let|var)\s+(?:\{(?P<names>[^}]*)\}|(?P<all>[\w$]+))\s*=\s*"
                   r"(?:await\s+import|require)\s*" + _LATER)
# `const Page = lazy(() => import("./Page"))`, also with `.then((m) => ({ default: m.Page }))`
_LAZY = re.compile(r"\b(?:const|let|var)\s+(?P<one>[\w$]+)\s*(?::[^=\n]+)?=\s*[\w$.]+\("
                   r"\s*(?:async\s*)?\(\s*\)\s*=>\s*\{?\s*(?:return\s+)?import\s*" + _LATER +
                   r"(?:\s*\.then\(\s*\(?\s*\w+\s*\)?\s*=>\s*\(?\s*\{?\s*(?:default\s*:\s*)?\w+\.(?P<real>[\w$]+))?")
_PASS = re.compile(r"\bexport\s+(?:type\s+)?(?:\*(?:\s*as\s+(?P<all>[\w$]+))?|\{(?P<names>[^}]*)\})" + _FROM)
_LIST = re.compile(r"\bexport\s*\{(?P<names>[^}]*)\}(?!\s*from)")
_MAIN = re.compile(r"\bexport\s+default\s+(?:async\s+)?(?:function\s*\*?\s*|class\s+|[\w$.]+\([^()]*\)\(\s*|"
                   r"(?:[\w$.]+\(\s*)*)(?P<one>[A-Za-z_$][\w$]*)(?=\s*(?:[;,){(<]|extends\b|$))", re.M)
# a test that puts something else in the place of a module
_MOCK = re.compile(r"\b(?:vi|jest)\.(?:do)?[mM]ock\(\s*(?:import\(\s*)?['\"](?P<module>[^'\"\n]+)['\"]")
_PYTHON = re.compile(r"^[ \t]*from\s+(?P<module>\.*\w[.\w]*|\.+)\s+import\s+(?P<names>\([^)]*\)|[^\n#]+)", re.M)
_NAME = re.compile(r"\s*(?:type\s+)?([A-Za-z_$][\w$]*)(?:\s*(?:\bas\b|:)\s*([A-Za-z_$][\w$]*))?")


def _names(text: str) -> list[tuple[str, str]]:
    """(name there, name here) for each part of `a, b as c`."""
    found = [_NAME.match(part) for part in _ASIDE.sub("", text).strip("() \n").split(",")]
    return [(m[1], m[2] or m[1]) for m in found if m]


def read(text: str, language: str) -> set[tuple[str, str, str, str, int]]:
    """(side, name, real, module, line). With `in`, this file calls it `name`, and the module calls it `real`. With
    `out`, others get it from here as `name`; without a module, `real` stands in this file. With `mock`, a test has
    its own version of the module."""
    rows: set[tuple[str, str, str, str, int]] = set()
    if language not in LANGUAGES:
        return rows
    if language == "script":  # the lines keep their numbers
        text = _QUIET.sub(lambda m: "\n" * m[0].count("\n"), text)
    for side, pattern in (("in", _PYTHON),) if language == "python" else (
            ("in", _IMPORT), ("in", _TAKE), ("in", _LAZY), ("out", _PASS), ("out", _LIST), ("out", _MAIN),
            ("mock", _MOCK)):
        for match in pattern.finditer(text):
            part = match.groupdict()
            module, line = part.get("module") or "", text.count("\n", 0, match.start()) + 1
            for real, name in _names(part.get("names") or ""):
                if module or real != name:
                    rows.add((side, name, real, module, line))
            if part.get("one"):
                rows.add(("out", DEFAULT, part["one"], "", line) if pattern is _MAIN else
                         (side, part["one"], part.get("real") or DEFAULT, module, line))
            if part.get("all"):
                rows.add((side, part["all"], ALL, module, line))
            elif pattern is _MOCK:
                rows.add((side, "", ALL, module, line))
            elif pattern is _PASS and part["names"] is None:
                rows.add((side, ALL, ALL, module, line))
    return rows
