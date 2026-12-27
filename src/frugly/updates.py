"""Automatic updates of the Claude Code plugin.

Claude Code does the work: it can refresh a marketplace and its plugins in the background. For a marketplace
that is not from Anthropic this is off, and only the user can turn it on, because new code then runs without
another question. So `init` names the command, and never turns it on by itself. frugly makes no network calls.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from itertools import pairwise
from pathlib import Path

from .files import FileError, apply, describe, read_json_object

NAME = "frugly"  # of the marketplace, from .claude-plugin/marketplace.json
SOURCE = {"source": "github", "repo": "TonmoyTalukder/frugly"}
BLOCKERS = ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
PAGE = "https://tonmoytalukder.github.io/frugly/docs/installation.html#update"
CODEX = ("codex plugin marketplace upgrade frugly", "codex plugin add frugly@frugly")
GIT = "git+https://github.com/TonmoyTalukder/frugly"
HERE = Path(__file__).resolve()
ONLY_CLAUDE = "automatic updates work only for the plugin of Claude Code, and it is not installed here."


def _home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def _known() -> dict | None:
    """What Claude Code recorded about the marketplace, or None when the user does not have it."""
    try:
        entry = read_json_object(_home() / "plugins" / "known_marketplaces.json").get(NAME)
    except FileError:
        return None
    return entry if isinstance(entry, dict) else None


def _declared(settings: dict) -> dict:
    places = settings.get("extraKnownMarketplaces")
    entry = places.get(NAME) if isinstance(places, dict) else None
    return entry if isinstance(entry, dict) else {}


def _in_codex() -> bool:
    """Whether Codex has the frugly marketplace. `codex plugin marketplace add` does not refresh its copy."""
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return (codex / ".tmp" / "marketplaces" / NAME).is_dir()


def by_hand() -> str:
    """How to update without the Claude Code plugin: the commands for what is installed here."""
    pairs = list(pairwise(part.lower() for part in HERE.parts))
    commands = []
    if ("pipx", "venvs") in pairs:
        commands.append(f"pipx install --force {GIT}")
    elif ("uv", "tools") in pairs:
        commands.append(f"uv tool install --force {GIT}")
    if _in_codex():
        commands += CODEX
    if not commands:
        return f"Update by hand: {PAGE}"
    lines = ["To update frugly, run:", *(f"  {command}" for command in commands)]
    if _in_codex():
        lines.append("Then enter /hooks in Codex, and trust the hooks if it asks again.")
    return "\n".join(lines)


def _codex_too() -> list[str]:
    if not _in_codex():
        return []
    return [f"This does not update the plugin in Codex. For that, run: {' && '.join(CODEX)}"]


def is_on() -> bool | None:
    """Whether Claude Code updates frugly by itself. None without the plugin's marketplace."""
    known = _known()
    if known is None:
        return None
    try:
        declared = _declared(read_json_object(_home() / "settings.json")).get("autoUpdate")
    except FileError:
        declared = None
    return bool(known.get("autoUpdate") if declared is None else declared)  # the settings win


def _blocked() -> list[str]:
    try:
        own = read_json_object(_home() / "settings.json").get("env")
    except FileError:
        own = None
    env = dict(os.environ)
    if env.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop":
        env.pop("DISABLE_AUTOUPDATER", None)  # the app sets it for Claude Code itself; plugins still update
    env.update(own if isinstance(own, dict) else {})
    unset = ("", "0", "false", "no", "off")
    found = [name for name in BLOCKERS if str(env.get(name, "")).lower() not in unset]
    if not found or env.get("FORCE_AUTOUPDATE_PLUGINS"):
        return []
    return [f"But {found[0]} is set, and it stops the updates of plugins."]


def set_to(on: bool) -> list[str]:
    known = _known()
    if known is None:
        raise FileError(f"{ONLY_CLAUDE} {by_hand()}")
    path = _home() / "settings.json"
    settings = copy.deepcopy(read_json_object(path))
    places = settings.setdefault("extraKnownMarketplaces", {})
    if not isinstance(places, dict):
        raise FileError(f"'extraKnownMarketplaces' in {path} must be an object. Nothing was changed.")
    source = known.get("source") if isinstance(known.get("source"), dict) else SOURCE
    places[NAME] = {"source": source, **_declared(settings), "autoUpdate": on}
    if is_on() == on and _declared(read_json_object(path)).get("autoUpdate") == on:
        more = [*_blocked(), *_codex_too()] if on else []
        return [f"Automatic updates are {'on' if on else 'off'} already.", *more]
    done = describe(apply([(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")]))
    if not on:
        return [*done, "Automatic updates are off."]
    return [*done, "Automatic updates are on. Claude Code looks for a new version in the background during a "
            "session. It runs from your next start of Claude Code, or after /reload-plugins.",
            *_blocked(), *_codex_too()]


def _seen(root: Path) -> Path:
    """The record for this project. All the worktrees of a repository have one."""
    from .config import cache_dir, main_checkout

    top = next((folder for folder in (root, *root.parents) if (folder / ".git").exists()), root)
    project = main_checkout(top) / root.relative_to(top)
    return cache_dir("projects") / hashlib.sha256(str(project).encode()).hexdigest()[:16]


def notice(config) -> str:
    """After an update: what `init` would change in this project. Once for each version and project, and only words:
    the files belong to everybody in the project, so a person decides."""
    from . import __version__
    from .config import FILENAME, ConfigError

    if not (config.root / FILENAME).is_file():
        return ""
    seen = _seen(config.root)
    if seen.is_file() and seen.read_text(encoding="utf-8") == __version__:
        return ""
    try:
        text = _news(config)
    except (ConfigError, FileError):
        return ""  # `init` cannot run here now. `doctor` says why, and the notice comes when that is repaired
    try:
        seen.write_text(__version__, encoding="utf-8")
    except OSError:
        return ""  # without the record it would come with every message
    return text


def _news(config) -> str:
    from . import __version__, install, team

    platforms = install.platforms_here(config.root)
    if not platforms or team.newer(config.root):
        return ""
    ask = ("First do what the user asked. Then tell them this in one line, and ask whether you should {}. "
           "frugly says this once.")
    copy = team.old_copy(config)
    if copy:
        return (f"frugly: version {__version__} is here, and this project has its own copy, {config.launcher}, of "
                f"version {copy}. To bring the project up to date, first replace that copy ({install.COPY}), then run "
                f"`{config.launcher} init`. {ask.format('do that')}")
    crew: dict[str, set[str]] = {}
    rest = set()
    for line in install.init(config.root, platforms, dry_run=True):
        verb, _, path = line.partition(": ")
        if not verb.startswith("would "):
            continue
        if Path(path).parent.name == "agents":
            crew.setdefault(verb.removeprefix("would "), set()).add(Path(path).stem)
        elif Path(path).parent.name != ".frugly" and Path(path).is_relative_to(config.root):
            rest.add(Path(path).relative_to(config.root).as_posix())
    new, newer, gone = (sorted(crew.get(verb, ())) for verb in ("create", "update", "remove"))
    parts = [*([f"add {_count(new)}, which are subagents that fit this project ({', '.join(new)})"] if new else []),
             *([f"bring newer text into {_count(newer)} ({', '.join(newer)})"] if newer else []),
             *([f"remove {_count(gone)} that this project does not need any more ({', '.join(gone)})"] if gone else []),
             *([f"bring the newer text into {', '.join(sorted(rest))}"] if rest else [])]
    if not parts:
        return ""
    return (f"frugly: version {__version__} is here, and this project still has the setup of an earlier one. "
            f"`{config.launcher} init` would {' and '.join(parts)}. {ask.format('run it')}")


def _count(names: list[str]) -> str:
    return f"{len(names)} engineer{'' if len(names) == 1 else 's'}"


def status() -> list[str]:
    on = is_on()
    if on is None:
        return [f"{ONLY_CLAUDE[0].upper()}{ONLY_CLAUDE[1:]} {by_hand()}"]
    if on:
        return ["Automatic updates are on. To turn them off, run: frugly auto-update off", *_blocked(), *_codex_too()]
    return ["Automatic updates are off. To turn them on, run: frugly auto-update on"]
