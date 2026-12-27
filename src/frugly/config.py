"""Load `.frugly.json`, the one file a repository edits instead of copying scripts."""
from __future__ import annotations

import contextlib
import copy
import json
import os
import re
from pathlib import Path

from .presets import FAILURES, LIKELY_FAILURES, LIKELY_PASSES, PASSES, PRESETS
from .shell import commands, runnable

FILENAME = ".frugly.json"
FOLDER = ".frugly"  # what frugly keeps in the project itself, for this computer only
SMALLEST_WINDOW = 100_000  # Claude Code takes no smaller one

DEFAULTS: dict = {
    "launcher": "",         # a copy inside the repository, instead of the installed command
    "hooks": True,          # false: `init` keeps the hooks out of the project settings
    "presets": sorted(PRESETS),
    "compact": {
        "window": 300_000,     # written to autoCompactWindow by `init`
        "ceiling": 700_000,    # the gate never blocks at or above this
        "hold_calls": 40,      # a hold expires after this many model calls
        "debug_calls": 60,     # an older failure no longer counts as debugging
        "stage": 200_000,      # after a commit or a passing check: advise /compact or a new session from here; 0 is off
    },
    "idle": {
        "enabled": True,
        "seconds": 0,          # prompt cache lifetime; 0 reads it from the session
        "min_context": 150_000,
        "resend_seconds": 900,
    },
    "subagents": {
        "warn": True,          # before a message to a subagent whose prompt cache is gone
        "min_context": 150_000,
    },
    "search": {
        "mode": "auto",        # auto: the map or the graph, by the size of the code and what searches cost here.
                               # first: ask the graph before a search. off: only the commands
        "map": "change-workflow",  # the skill whose table names the files for each kind of task
        "files": 500,          # auto: from this many code files on, start with the graph
        "limit": 5,            # look-ups in a row before frugly names the places to open next
        "adapt": True,         # move the limit to what saves most in this project
    },
    "trim": {"enabled": True, "save_full_output": True, "profiles": []},
    "limit": {"max_chars": 0},  # cut a longer file read or search; 0 is off
    "checks": [],
    "failures": [],
    "recap": {"plan_paths": ["docs/plan/", "docs/spec/"]},
    "engineers": "auto",    # the subagents that `init` adds: auto, all, off, or names; auto,-NAME leaves one out
    "findings": True,       # log what frugly did in .frugly/findings.md, for people who want to share it
    "generate": {
        "source": "agent-system",
        "title": "Agent Operating Rules",
        "token_rules": True,   # add the rules of rules.py to CLAUDE.md and AGENTS.md
        "gemini": False,       # write GEMINI.md too
        "root_line_cap": 200,
        "description_char_cap": 250,
        "skill_line_caps": {},
    },
}


SEARCH_MODES = ("auto", "map", "graph", "first", "off")
TEXTS = ("presets", "checks", "failures", "recap.plan_paths")
LAUNCHER = re.compile(r"^[\w-][\w.-]*(?:/[\w-][\w.-]*)*$")  # a relative path, safe in a shell


class ConfigError(Exception):
    """The configuration file cannot be used as written."""


# Plain classes: importing dataclasses costs 50 ms, and a hook starts on every command.
class Profile:
    def __init__(self, name: str, command: re.Pattern, kind: str, drop: list[re.Pattern], own: bool):
        self.name, self.command, self.kind, self.drop = name, command, kind, drop
        self.own = own  # from the repository: its pattern is matched anywhere in the command

    def fits(self, lines: str, whole: str) -> bool:
        """`lines` is from `shell.commands`, `whole` from `shell.runnable`."""
        return bool(self.command.search(lines) or (self.own and self.command.search(whole)))


class Config:
    def __init__(self, root: Path, data: dict, checks: list[re.Pattern], scripts: list[re.Pattern],
                 own_checks: list[re.Pattern], failures: list[re.Pattern], profiles: list[Profile]):
        self.root, self.data = root, data
        self.checks, self.scripts, self.own_checks = checks, scripts, own_checks
        self.failures, self.profiles = failures, profiles
        self.passes = [re.compile(p, re.M) for p in PASSES]
        self.likely_failures = [re.compile(p, re.M) for p in LIKELY_FAILURES]
        self.likely_passes = [re.compile(p, re.M) for p in LIKELY_PASSES]

    def is_check(self, command: str) -> bool:
        """Whether the command runs a test, a build or a linter. A mention is not a run."""
        lines = commands(command)
        if any(p.search(lines) for p in (*self.checks, *self.scripts, *self.own_checks)):
            return True
        return bool(self.own_checks) and any(p.search(runnable(command)) for p in self.own_checks)

    def __getitem__(self, key: str):
        return self.data[key]

    @property
    def launcher(self) -> str:
        """How a person or an agent starts frugly in this repository."""
        return self.data["launcher"] or "frugly"

    def knows_format(self, command: str) -> bool:
        """Whether every check in the command is a tool whose failures a preset describes."""
        found = [line for line in commands(command).splitlines() if self.is_check(line)]
        return bool(found) and all(any(p.search(line) for p in self.checks) for line in found)


def find_root(start: str | os.PathLike | None = None) -> Path:
    """The nearest folder upwards that has the config file or a .git entry."""
    here = Path(start or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / FILENAME).is_file() or (folder / ".git").exists():
            return folder
    return here


def main_checkout(root: Path) -> Path:
    """The main checkout, when `root` is a Git worktree. Else `root`."""
    link = root / ".git"
    try:
        if link.is_file():
            tree = Path(link.read_text(encoding="utf-8").partition("gitdir:")[2].strip())
            if tree.is_absolute() and tree.parent.name == "worktrees" and tree.parents[1].name == ".git":
                return tree.parents[2].resolve()  # as `find_root` gives it
    except (OSError, UnicodeError):
        pass
    return root


def _of_the_session(start: str | os.PathLike | None) -> str | os.PathLike | None:
    """Where a hook looks for the settings. The agent can go into another repository inside the project, such as a
    submodule. The session, its hooks and its rules are still those of the project where it started, so its settings
    count too, unless that repository has its own. A session that starts in there does not take them, and a worktree
    is a checkout of its own."""
    session = os.environ.get("CLAUDE_PROJECT_DIR")
    if not start or not session:
        return start
    here, project = find_root(start), find_root(session)
    inside = project in here.parents and (project / FILENAME).is_file()
    return project if inside and not (here / FILENAME).is_file() and main_checkout(here) == here else start


def _wrong(message: str, skipped: list[str] | None) -> None:
    """A mistake in the file. A command stops at it. A hook notes it in `skipped` and goes on with the rest."""
    if skipped is None:
        raise ConfigError(message)
    skipped.append(message)


def _error(name: str, value, want) -> str:
    # bool is an int in Python, so compare exact types.
    if type(value) is not type(want):
        return f"{name!r} must be {type(want).__name__}, got {type(value).__name__}"
    if type(value) is int and value < 0:
        return f"{name!r} must not be negative"
    if name in TEXTS and not all(isinstance(item, str) for item in value):
        return f"{name!r} must be a list of strings"
    if name == "generate.skill_line_caps" and not all(type(cap) is int for cap in value.values()):
        return f"{name!r} must hold whole numbers"
    if name == "launcher" and value and not (LAUNCHER.match(value) and value.endswith("frugly")):
        return "'launcher' must be a relative path that ends in 'frugly'"
    if name == "limit.max_chars" and 0 < value < 2000:
        return "'limit.max_chars' must be 0 (off) or at least 2000"
    if name == "search.limit" and not 3 <= value <= 20:
        return "'search.limit' must be from 3 to 20. To turn it off, set 'search.mode' to off"
    if name == "search.mode" and value not in SEARCH_MODES:
        return f"'search.mode' must be one of {', '.join(SEARCH_MODES)}"
    if name == "search.map" and not re.fullmatch(r"[\w-]+", value):
        return "'search.map' must be the name of a skill in this project"
    if name == "engineers" and not re.fullmatch(r"-?[a-z-]+(?: *, *-?[a-z-]+)*", value):
        return "'engineers' must be auto, all, off, or names with commas"
    if name == "compact.window" and not value:
        return "'compact.window' must be more than 0"
    return ""


def _merge(base: dict, extra: dict, where: str = "", skipped: list[str] | None = None) -> dict:
    for key, value in extra.items():
        if key == "$schema":
            continue
        name = f"{where}{key}"
        if key not in base:
            _wrong(f"unknown key {name!r}", skipped)
            continue
        want = base[key]
        if isinstance(want, dict) and name != "generate.skill_line_caps":
            if isinstance(value, dict):
                _merge(want, value, name + ".", skipped)
            else:
                _wrong(f"{name!r} must be an object", skipped)
            continue
        error = _error(name, value, want)
        if error:
            _wrong(error, skipped)
        else:
            base[key] = value
    return base


def _regex(pattern, where: str, flags: int = 0) -> re.Pattern:
    if not isinstance(pattern, str):
        raise ConfigError(f"{where}: a pattern must be a string")
    try:
        return re.compile(pattern, flags)
    except (re.error, OverflowError, RecursionError) as exc:
        raise ConfigError(f"{where}: bad pattern {pattern!r}: {exc}") from exc


def _profile(raw, where: str, own: bool = False) -> Profile:
    if not isinstance(raw, dict) or not (isinstance(raw.get("name"), str) and raw["name"]) \
            or not raw.get("command"):
        raise ConfigError(f"{where}: a profile needs 'name' and 'command'")
    unknown = set(raw) - {"name", "command", "kind", "drop"}
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {sorted(unknown)}")
    kind = raw.get("kind", "drop")
    if kind not in ("drop", "caret", "logs"):
        raise ConfigError(f"{where}: kind must be drop, caret or logs")
    drop = raw.get("drop", [])
    if not isinstance(drop, list) or (kind == "drop" and not drop):
        raise ConfigError(f"{where}: kind 'drop' needs a non-empty 'drop' list")
    return Profile(raw["name"], _regex(raw["command"], where, re.M), kind,
                   [_regex(p, where) for p in drop], own)


def build(root: Path, user: dict, skipped: list[str] | None = None) -> Config:
    """The configuration from what the file holds. With a list in `skipped`, a mistake costs only the value it is in."""
    if not isinstance(user, dict):
        raise ConfigError("the file must hold a JSON object")
    data = _merge(copy.deepcopy(DEFAULTS), user, "", skipped)
    unknown = [p for p in data["presets"] if p not in PRESETS]
    if unknown:
        _wrong(f"unknown preset(s) {unknown}; choose from {sorted(PRESETS)}", skipped)
        data["presets"] = [p for p in data["presets"] if p in PRESETS]

    if data["engineers"] != DEFAULTS["engineers"]:
        from .team import usable  # not at the top: a hook starts on every command, and most projects have the default
        data["engineers"], error = usable(data["engineers"])
        if error:
            _wrong(error, skipped)

    def each(make, items) -> list:
        made = []
        for i, item in enumerate(items):
            try:
                made.append(make(i, item))
            except ConfigError as exc:
                _wrong(str(exc), skipped)
        return made

    own_checks = each(lambda _, p: _regex(p, "checks", re.M), data["checks"])
    checks, scripts = [], []
    failures = each(lambda _, p: _regex(p, "failures", re.M), [*data["failures"], *FAILURES])
    # A repository's own profiles come first, so they win over a preset.
    profiles = each(lambda i, p: _profile(p, f"trim.profiles[{i}]", own=True), data["trim"]["profiles"])
    for name in data["presets"]:
        checks += [_regex(p, name, re.M) for p in PRESETS[name]["checks"]]
        scripts += [_regex(p, name, re.M) for p in PRESETS[name].get("scripts", ())]
        failures += [_regex(p, name, re.M) for p in PRESETS[name].get("failures", ())]
        profiles += [_profile(p, name) for p in PRESETS[name].get("profiles", ())]
    return Config(root, data, checks, scripts, own_checks, failures, profiles)


def load(start: str | os.PathLike | None = None, skipped: list[str] | None = None) -> Config:
    """Read the configuration. Raises ConfigError when the file is wrong, or notes a wrong value in `skipped`."""
    root = find_root(start)
    path = root / FILENAME
    if not path.is_file():
        return build(root, {})
    try:
        user = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    return build(root, user, skipped)


def load_for_hook(start: str | os.PathLike | None = None) -> Config:
    """The same, but a hook must not break a session: a value it cannot use gets its default, and a file that is not
    JSON gives all the defaults. So a project can have a setting that an older frugly does not know.
    `frugly doctor` reports the error."""
    start = _of_the_session(start)
    try:
        return load(start, [])
    except Exception:
        return build(find_root(start), {})


def hidden_folder(folder: Path) -> None:
    """Create it, and let it hide itself from Git."""
    folder.mkdir(exist_ok=True)
    ignore = folder / ".gitignore"
    if not ignore.is_symlink() and not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")


def cache_dir(name: str) -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    folder = Path(base) / "frugly" / name
    with contextlib.suppress(OSError):  # the sandbox of an assistant can forbid it, and reading may still work
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder
