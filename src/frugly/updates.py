"""Automatic updates of the Claude Code plugin.

Claude Code does the work: it can refresh a marketplace and its plugins in the background. For a marketplace
that is not from Anthropic this is off, and only the user can turn it on, because new code then runs without
another question. So `init` names the command, and never turns it on by itself. frugly makes no network calls.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

from .files import FileError, apply, describe, read_json_object

NAME = "frugly"  # of the marketplace, from .claude-plugin/marketplace.json
SOURCE = {"source": "github", "repo": "TonmoyTalukder/frugly"}
BLOCKERS = ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
BY_HAND = ("Without the Claude Code plugin, update by hand: "
           "https://tonmoytalukder.github.io/frugly/docs/installation.html#update")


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
        raise FileError(f"the frugly marketplace of Claude Code is not there. {BY_HAND}")
    path = _home() / "settings.json"
    settings = copy.deepcopy(read_json_object(path))
    places = settings.setdefault("extraKnownMarketplaces", {})
    if not isinstance(places, dict):
        raise FileError(f"'extraKnownMarketplaces' in {path} must be an object. Nothing was changed.")
    source = known.get("source") if isinstance(known.get("source"), dict) else SOURCE
    places[NAME] = {"source": source, **_declared(settings), "autoUpdate": on}
    if is_on() == on and _declared(read_json_object(path)).get("autoUpdate") == on:
        return [f"Automatic updates are {'on' if on else 'off'} already.", *(_blocked() if on else [])]
    done = describe(apply([(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")]))
    if not on:
        return [*done, "Automatic updates are off."]
    return [*done, "Automatic updates are on. Claude Code looks for a new version in the background during a "
            "session. It runs from your next start of Claude Code, or after /reload-plugins.", *_blocked()]


def status() -> list[str]:
    on = is_on()
    if on is None:
        return [BY_HAND]
    if on:
        return ["Automatic updates are on. To turn them off, run: frugly auto-update off", *_blocked()]
    return ["Automatic updates are off. To turn them on, run: frugly auto-update on"]
