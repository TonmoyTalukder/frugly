"""Show and change the settings of a project from the terminal, instead of editing `.frugly.json`.

The window for compaction is a setting of Claude Code, so a change of it goes to two files: `.frugly.json`,
and the settings that Claude Code reads. With `personal`, only the file that is not committed changes.
"""
from __future__ import annotations

import copy
import difflib
import json
import os
import re
from pathlib import Path

from . import config as cfg
from . import install
from .files import FileError, apply, read_json_object

WINDOW = "compact.window"
KEY = "autoCompactWindow"
VARIABLE = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
SMALLEST = cfg.SMALLEST_WINDOW
BY_HAND = ("generate.skill_line_caps",)
IN_FILES = ("hooks", "launcher", "findings", "engineers")  # `init` writes these into the files of the assistant
WORDS = {"on": True, "true": True, "yes": True, "off": False, "false": False, "no": False}
SIZE = re.compile(r"(\d+(?:\.\d+)?)([km]?)", re.I)
HELP = "https://tonmoytalukder.github.io/frugly/docs/configuration.html"


def names() -> dict[str, object]:
    """Every setting by its full name, with its default."""
    found: dict[str, object] = {}
    for key, value in cfg.DEFAULTS.items():
        if isinstance(value, dict):
            found.update({f"{key}.{sub}": inner for sub, inner in value.items()})
        else:
            found[key] = value
    return found


def value_of(data: dict, name: str):
    for part in name.split("."):
        data = data[part]
    return data


def _known(name: str) -> None:
    if name.split(".")[0] in cfg.REMOVED:
        raise FileError(f"{name} does nothing since 0.1.0-beta.13: the trim was taken out. To cut long file reads and "
                        "searches, use limit.max_chars")
    if name not in names():
        near = difflib.get_close_matches(name, names(), 1)
        raise FileError(f"unknown setting {name!r}. {f'Did you mean {near[0]}? ' if near else ''}"
                        "To see them all, run: frugly set")


def parse(name: str, values: list[str]):
    """The words from the terminal as the type that the setting has."""
    default = names()[name]
    if isinstance(default, list):
        items = [part.strip() for text in values for part in text.split(",")] if name == "presets" else values
        return [item for item in items if item]
    if name == "engineers":
        from . import team
        try:
            team.choose(",".join(values))
        except ValueError as exc:
            raise FileError(str(exc)) from exc
        return ",".join(word.strip() for text in values for word in text.split(",") if word.strip()) or "auto"
    if len(values) != 1:
        raise FileError(f"{name} takes one value, got {len(values)}. Put a text with spaces in quotes.")
    text = values[0].strip()
    if isinstance(default, bool):
        if text.lower() not in WORDS:
            raise FileError(f"{name} is on or off, got {text!r}")
        return WORDS[text.lower()]
    if isinstance(default, int):
        match = SIZE.fullmatch(text.replace(",", "").replace("_", ""))
        number = float(match[1]) * {"": 1, "k": 1_000, "m": 1_000_000}[match[2].lower()] if match else 0.5
        if number != int(number):
            raise FileError(f"{name} is a whole number, such as {default} or 200k, got {text!r}")
        return int(number)
    return text


def _shown(value) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return f"{value:,}" if isinstance(value, int) else json.dumps(value, ensure_ascii=False)


def listing(root: Path) -> list[str]:
    config, rows = cfg.load(root), names()
    here = (root / cfg.FILENAME).is_file()
    lines = [f"Settings in {root / cfg.FILENAME}, * = not the default:" if here else
             "frugly is not set up in this folder. These are the defaults:"]
    for name, default in rows.items():
        value = value_of(config.data, name)
        changed = value != default
        lines.append(f"{'*' if changed else ' '} {name:<33} {_shown(value)}"
                     + (f"   (default {_shown(default)})" if changed else ""))
    return [*lines, "", "Change one:          frugly set <name> <value>",
            "Back to the default: frugly set <name> default", f"What each one does:  {HELP}"]


def show(root: Path, name: str) -> list[str]:
    _known(name)
    if name == WINDOW:
        return window(root)
    return [f"{name} is {_shown(value_of(cfg.load(root).data, name))} (default {_shown(names()[name])})"]


def _with(user: dict, name: str, value) -> dict:
    """The file's content with the setting changed. None takes the setting out."""
    user = copy.deepcopy(user)
    *group, key = name.split(".")
    place = user.setdefault(group[0], {}) if group else user
    if not isinstance(place, dict):
        raise FileError(f"{group[0]!r} in {cfg.FILENAME} must be an object. Nothing was changed.")
    if value is None:
        place.pop(key, None)
        if group and not place:
            del user[group[0]]
    else:
        place[key] = value
    return user


def change(root: Path, name: str, values: list[str], personal: bool = False) -> list[str]:
    _known(name)
    if name in BY_HAND:
        raise FileError(f"{name} is a structure, so change it in {cfg.FILENAME} by hand: {HELP}")
    path = root / cfg.FILENAME
    if not path.is_file():
        raise FileError(f"frugly is not set up in {root}. Run there first: frugly init")
    reset = values == ["default"]
    value = None if reset else parse(name, values)
    if name == WINDOW and not reset and value < SMALLEST:
        hint = f" Did you mean {value}k?" if SMALLEST <= value * 1000 <= 1_000_000 else ""
        raise FileError(f"the window must be at least {SMALLEST:,} tokens, got {value:,}.{hint}")
    if personal:
        return _personal(root, value)
    user = read_json_object(path)
    changed = _with(user, name, value)
    config = cfg.build(root, changed)  # an error stops here, before anything is written
    try:
        old = _shown(value_of(cfg.build(root, user).data, name))
    except cfg.ConfigError:
        old = "a value that does not work"
    size, new = value_of(config.data, name), _shown(value_of(config.data, name))
    writes = [(path, _text(changed))]
    if name == WINDOW:
        writes += _claude_settings(root, size)
    apply(writes, own={path for path, _ in writes})  # one value changes, so no backup: the old one is shown
    lines = [f"{name}: {old} -> {new}" if old != new else f"{name} is {new}"]
    if name == WINDOW:
        return [*lines, *window(root)]
    if name in IN_FILES:
        platforms = install.platforms_here(root)
        lines += [line for line in install.init(root, platforms) if not line.startswith(("nothing", "Beta:"))
                  ] if platforms else [f"Now run: {config.launcher} init"]
    elif name.startswith("generate.") and (root / config["generate"]["source"]).is_dir():
        lines.append(f"Now run: {config.launcher} generate")
    return lines


def _text(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _uses_claude(root: Path) -> bool:
    here = install.platforms_here(root)
    return not here or "claude" in here


def _claude_settings(root: Path, size: int) -> list[tuple[Path, str]]:
    path = root / install.SETTINGS
    settings = read_json_object(path)
    if KEY not in settings and not _uses_claude(root):
        return []
    return [(path, _text({**settings, KEY: size}))]


def _personal(root: Path, size: int | None) -> list[str]:
    """Only for this user: the local file wins over the project's settings, and is not committed."""
    path = root / install.LOCAL_SETTINGS
    settings = read_json_object(path)
    if size is None:
        settings.pop(KEY, None)
    else:
        settings[KEY] = size
    if size is not None or path.exists():
        apply([(path, _text(settings))], own={path})
    return [*([f"Only for you, in {install.LOCAL_SETTINGS}. Do not commit that file."] if size else
              ["Your own window is gone, so the project's window counts."]), *window(root)]


def window(root: Path) -> list[str]:
    """The window that counts, and where it comes from."""
    config = cfg.load(root)
    if not _uses_claude(root):
        return ["This setting is for Claude Code, and this project is set up for another assistant only."]
    project = read_json_object(root / install.SETTINGS).get(KEY)
    local = read_json_object(root / install.LOCAL_SETTINGS).get(KEY)
    size, where = (local, install.LOCAL_SETTINGS) if local is not None else (project, install.SETTINGS)
    if not isinstance(size, int):
        return [f"No window is set in {install.SETTINGS}, so Claude Code uses its own. "
                f"To set it, run: {config.launcher} compact-window {config['compact']['window']}"]
    lines = [f"Compaction starts at about {size:,} tokens (from {where}). A model with a smaller context "
             "compacts earlier. New sessions use a changed value."]
    if os.environ.get(VARIABLE):
        lines.append(f"But {VARIABLE} is set to {os.environ[VARIABLE]}, and Claude Code uses that instead.")
    if size >= config["compact"]["ceiling"]:
        lines.append(f"compact.ceiling is {config['compact']['ceiling']:,}, so compaction never waits for a "
                     f"failing check. To change that: {config.launcher} set compact.ceiling <size>")
    return lines
