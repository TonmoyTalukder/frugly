"""Install into a repository, remove it again, and check the result.

Every change is a merge: a key the user set stays as it is, a file that cannot be parsed stops
the command before anything is written, and removal takes out only what this tool put in.
"""
from __future__ import annotations

import copy
import fnmatch
import json
import os
import re
from pathlib import Path

from . import __version__, banner, companions, findings, project, team
from . import config as cfg
from . import skills as starter
from .files import FileError, apply, describe, read_json_object, read_text, remove_empty
from .generate import GENERATED_IN, SourceError, generate, is_generated, render
from .presets import MARKERS
from .rules import END, START, add_block, has_block, remove_block

SETTINGS = ".claude/settings.json"
CODEX_HOOKS_FILE = ".codex/hooks.json"
LOCAL_SETTINGS = ".claude/settings.local.json"
PLATFORMS = {"claude": "CLAUDE.md", "agents": "AGENTS.md", "gemini": "GEMINI.md"}

# (event, matcher, subcommand, timeout, status message)
HOOKS = (
    ("PostToolUse", "Bash", "output", 15, None),
    ("PreCompact", "auto", "gate", 15, "Checking whether compaction should wait"),
    ("UserPromptSubmit", None, "idle", 15, "Checking whether the prompt cache expired"),
    ("SessionStart", "compact", "recap", 15, "Reading the repository state again"),
    ("PostToolBatch", None, "search", 15, None),
    ("PreToolUse", "SendMessage", "reuse", 15, None),
    ("PreToolUse", "Bash", "wait", 15, None),
)
# Codex: no gate, because Codex ends the whole turn when a hook stops a compaction; the recap names the
# failing check instead. No limit, because a hook there can only reject an output, not shorten it. It has no hook for
# a whole step, so the search hook runs after each command, and after an edit, which ends a search.
CODEX_HOOKS = (
    ("UserPromptSubmit", None, "idle", 15, "Checking whether the prompt cache expired"),
    ("SessionStart", "compact", "recap", 15, "Reading the repository state again"),
    ("PostToolUse", "Bash|apply_patch", "search", 15, None),
)
OWN_HOOK = re.compile(r"\bfrugly[\"']? hook (?:output|trim|gate|idle|recap|search|reuse|wait)\b")

# In a committed settings file: a teammate without frugly gets no error.
SETTINGS_COMMAND = "command -v frugly >/dev/null 2>&1 || exit 0; {event}frugly hook {name}"
# With a copy in the repository. Nothing to install, and an old branch without it gets no error.
LAUNCHER_COMMAND = ('r="${{CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null)}}"; '
                    '[ -f "$r/LAUNCHER" ] || exit 0; {event}python3 "$r/LAUNCHER" hook {name}')
# `python3 <a missing file>` has status 2, which would block every prompt when the plugin was moved.
PLUGIN_COMMAND = ('[ -f "${{CLAUDE_PLUGIN_ROOT}}/bin/frugly" ] || exit 0; '
                  '{event}python3 "${{CLAUDE_PLUGIN_ROOT}}/bin/frugly" hook {name}')
CODEX_PLUGIN_COMMAND = PLUGIN_COMMAND.replace("CLAUDE_PLUGIN_ROOT", "PLUGIN_ROOT")
FOR_SH = "sh -c '{command}'"  # Codex uses the user's own shell, which can be fish
# This one runs after every step. So it looks at the settings before it starts Python: a project that was not set
# up, or that turned it off, does not wait for it.
# A session can start in a folder below the settings, so it looks upwards, as far as the repository goes. Only words of
# the shell itself, so it starts no other program. The last test ends the loop at the top of the disk.
SEARCH_GUARD = ("""d="${CLAUDE_PROJECT_DIR:-$PWD}"; while [ ! -f "$d/.frugly.json" ] && [ ! -e "$d/.git" ] && """
                """[ "$d" != "${d%/*}" ]; do d="${d%/*}"; done; f="$d/.frugly.json"; [ -f "$f" ] || exit 0; """
                """! grep -Eq '"mode": *"off"' "$f" || exit 0; """)
# This one runs before every shell command. The shell looks for a wait of a subagent first, and starts Python only then.
WAIT_GUARD = """e=$(cat); case "$e" in *'"agent_id"'*sleep*|*sleep*'"agent_id"'*) ;; *) exit 0;; esac; """
EVENT = "printf '%s' \"$e\" | "  # the guard has read the event, so it hands it on
GUARDS = {"search": SEARCH_GUARD, "wait": WAIT_GUARD}


def hook_groups(command: str, hooks: tuple = HOOKS, codex: bool = False) -> dict[str, list[dict]]:
    """The hooks object, with `command` as the way to start frugly."""
    groups: dict[str, list[dict]] = {}
    for event, matcher, name, timeout, message in hooks:
        group: dict = {"matcher": matcher} if matcher else {}
        start = GUARDS.get(name, "") + command.format(name=name, event=EVENT if name == "wait" else "")
        if codex:
            start = FOR_SH.format(command=start.replace("'", "'\\''"))
        group["hooks"] = [{"type": "command", "command": start, "timeout": timeout,
                           **({"statusMessage": message} if message else {})}]
        groups.setdefault(event, []).append(group)
    return groups


def strip_hooks(settings: dict) -> dict:
    """The settings without this tool's hooks. Other hooks in the same group stay."""
    settings = copy.deepcopy(settings)
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return settings
    removed = False
    for event in list(hooks):
        if not isinstance(hooks[event], list):
            continue
        kept, touched = [], False
        for group in hooks[event]:
            inner = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(inner, list):
                rest = [h for h in inner if not (
                    isinstance(h, dict) and OWN_HOOK.search(str(h.get("command", ""))))]
                if len(rest) != len(inner):
                    touched = removed = True
                    if not rest:
                        continue
                    group = dict(group, hooks=rest)
            kept.append(group)
        if touched and not kept:
            del hooks[event]
        else:
            hooks[event] = kept
    if removed and not hooks:
        del settings["hooks"]
    return settings


def settings_command(launcher: str) -> str:
    return LAUNCHER_COMMAND.replace("LAUNCHER", launcher) if launcher else SETTINGS_COMMAND


def own_hooks(settings: dict) -> dict[str, list[tuple]]:
    """This tool's hooks in the settings: name -> (event, matcher, command) for each copy of it."""
    found: dict[str, list[tuple]] = {}
    hooks = settings.get("hooks")
    for event, groups in (hooks if isinstance(hooks, dict) else {}).items():
        for group in groups if isinstance(groups, list) else ():
            for hook in (group.get("hooks") or ()) if isinstance(group, dict) else ():
                command = str(hook.get("command", "")) if isinstance(hook, dict) else ""
                match = OWN_HOOK.search(command)
                if match:
                    found.setdefault(match.group().split()[-1], []).append(
                        (event, group.get("matcher") or None, command))
    return found


def add_hooks(settings: dict, launcher: str = "", codex: bool = False) -> dict:
    where = CODEX_HOOKS_FILE if codex else SETTINGS
    settings = strip_hooks(settings)
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise FileError(f"'hooks' in {where} must be an object. Nothing was changed.")
    for event, groups in _wanted(launcher, codex).items():
        if not isinstance(hooks.setdefault(event, []), list):
            raise FileError(f"'hooks.{event}' in {where} must be a list. Nothing was changed.")
        hooks[event].extend(groups)
    return settings


def _wanted(launcher: str, codex: bool = False) -> dict[str, list[dict]]:
    return hook_groups(settings_command(launcher), CODEX_HOOKS if codex else HOOKS, codex)


def _codex_config() -> str:
    """The settings of the user's Codex, or nothing."""
    try:
        return (Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _not_trusted(root: Path, present: dict[str, list[tuple]]) -> list[str]:
    """Our hooks that this user never trusted in Codex. One that changed since then cannot be seen from here."""
    text = _codex_config()
    if not text:
        return []  # no Codex on this computer
    return [name for name, copies in present.items() for event, _, _ in copies[:1]
            if f"{root / CODEX_HOOKS_FILE}:{re.sub(r'(?<!^)(?=[A-Z])', '_', event).lower()}:" not in text]


def codex_plugin_enabled() -> bool:
    """Whether the user's Codex has the frugly plugin on."""
    text = _codex_config()
    table = re.search(r"^\[plugins\.[\"']?frugly@[^\]]*\]\n((?:(?!\[).*\n?)*)", text, re.M)
    return bool(table) and not re.search(r"^\s*enabled\s*=\s*false\b", table.group(1), re.M)


def plugin_enabled(settings: dict) -> bool:
    plugins = settings.get("enabledPlugins")
    return isinstance(plugins, dict) and any(
        on and str(name).split("@")[0] == "frugly" for name, on in plugins.items())


def detect_presets(root: Path) -> list[str]:
    names = {path.rsplit("/", 1)[-1] for path in project.files(root)}
    return [preset for preset, marks in MARKERS.items() if any(fnmatch.filter(names, m) for m in marks)]


def platforms_here(root: Path) -> list[str]:
    """The platforms that an earlier `init` set up."""
    found = []
    for platform, doc in PLATFORMS.items():
        path = root / doc
        try:
            ours = path.is_file() and has_block(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            ours = False
        # The generator writes AGENTS.md always, so that file does not show that anyone uses Codex.
        ours = ours or (platform == "claude" and is_generated(path))
        rel = {"claude": SETTINGS, "agents": CODEX_HOOKS_FILE}.get(platform)
        try:
            ours = ours or bool(rel and own_hooks(read_json_object(root / rel)))
        except FileError:
            pass
        if ours:
            found.append(platform)
    return found


def _dump(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


STARTER = {
    "rules/00-project.md": "## Project rules\n\nWrite the rules that apply to every task here.\n",
    "skills/example.md": (
        '---\nname: example\ndescription: "Use when: say in one line which task needs this skill."\n'
        "---\n# Example\n\nReplace this with steps that only some tasks need.\n"),
}


def init(root: Path, platforms: list[str], hooks: bool | None = None, rules: bool = False,
         subagent_model: str | None = None, dry_run: bool = False,
         skills: list[str] | None = None, engineers: str | None = None) -> list[str]:
    """Set up the repository. `hooks` None keeps the choice that `.frugly.json` holds."""
    # Read and compute everything first, so an error leaves the repository as it was.
    path = root / cfg.FILENAME
    notes: list[str] = []
    user = read_json_object(path)
    before = copy.deepcopy(user) if path.is_file() else None
    if before is None:
        found = detect_presets(root)
        user = {"presets": found or list(cfg.DEFAULTS["presets"])}
        notes.append(f"Toolchains found: {', '.join(found)}." if found else
                     "No known toolchain found, so every preset is on.")
    config = cfg.build(root, user)
    source = root / config["generate"]["source"]
    if hooks is not None and hooks != config["hooks"]:
        user["hooks"] = hooks
    if engineers is not None and engineers != config["engineers"]:
        user["engineers"] = engineers
    if "gemini" in platforms and (rules or source.exists()) and not config["generate"]["gemini"]:
        user.setdefault("generate", {})["gemini"] = True
    config = cfg.build(root, user)
    writes: list[tuple[Path, str | None]] = [(path, _dump(user))] if user != before else []
    later = team.newer(root)
    if later:
        notes.append(f"This project was set up by frugly {later}, and yours is {__version__}. So the engineers, rules "
                     "and hooks that are here stay as they are. Update frugly to change them.")
    copy_version = team.old_copy(config)
    if copy_version:
        notes.append(f"The copy of frugly in this project, {config.launcher}, is version {copy_version}, and this is "
                     f"{__version__}. Replace the copy too: {COPY}." + ("" if team.fits_copy(config) else
                     " Until then you get no new engineers, because the copy does not know the command that they use."))

    if "claude" in platforms:
        path = root / SETTINGS
        old = read_json_object(path)
        new = copy.deepcopy(old) if later and config["hooks"] and own_hooks(old) else \
            _claude_hooks(root, old, config, notes)
        want = config["compact"]["window"]
        if new.setdefault("autoCompactWindow", want) != want:
            notes.append(f"Kept your autoCompactWindow of {new['autoCompactWindow']} "
                         f"(compact.window is {want}). To change it, run: "
                         f"{config.launcher} compact-window <size>")
        if subagent_model:
            env = new.setdefault("env", {})
            if not isinstance(env, dict):
                raise FileError(f"'env' in {SETTINGS} must be an object. Nothing was changed.")
            if env.setdefault("CLAUDE_CODE_SUBAGENT_MODEL", subagent_model) != subagent_model:
                notes.append("Kept your CLAUDE_CODE_SUBAGENT_MODEL.")
        if new != old:
            writes.append((path, _dump(new)))
    if "agents" in platforms:
        path = root / CODEX_HOOKS_FILE
        old = read_json_object(path)
        if later and config["hooks"] and own_hooks(old):
            new = old
        elif config["hooks"] and not codex_plugin_enabled():
            new = add_hooks(old, config["launcher"], codex=True)
        else:
            new = strip_hooks(old)
        if new != old:
            writes.append((path, _dump(new) if new else None))
            if new:
                notes.append("Codex runs a new or changed hook only after you trust it: open Codex here "
                             "and enter /hooks.")

    planned: list[Path] = []
    if skills:
        found, more = starter.plan(config, platforms, skills, rules or source.exists())
        writes += found
        notes += more
        planned = [path for path, _ in found]
    crew, more = _crew(config, platforms, rules or source.exists())
    writes += crew
    notes += more
    if rules and not source.exists():
        writes += [(source / rel, text) for rel, text in STARTER.items()
                   if not (skills and rel.startswith("skills/"))]
        notes.append(f"Edit {config['generate']['source']}/, then run: {config.launcher} generate")
    elif source.exists():
        notes.append(f"{config['generate']['source']}/ holds the rules. Run: {config.launcher} generate")
    else:
        told: set[Path] = set()  # two names can lead to one file
        for platform in platforms:
            path = root / PLATFORMS[platform]
            text = read_text(path) if path.exists() else ""
            line = banner.foreign(path)
            if line:
                if path.resolve() not in told:
                    notes += _for_the_source(config, path.name, text, line, planned, dict(crew))
                told.add(path.resolve())
            elif not is_generated(path) and not (later and has_block(text)):
                block = starter.rules_for(config, path.name, planned, crew=dict(crew))
                writes.append((path, add_block(text, block, str(path))))

    log = findings.path_for(config)
    if config["findings"] and not log.exists() and not log.parent.is_symlink():
        ignore = log.parent / ".gitignore"
        writes += [*([] if ignore.exists() else [(ignore, "*\n")]), (log, findings.head(config))]
        notes.append(f"Beta: the hooks log what they do in {findings.FOLDER}/{findings.NAME}. It stays on "
                     f"this machine, and Git ignores it. To turn it off, run: "
                     f"{config.launcher} set findings off")
    changes = describe(apply(writes, dry_run))
    if not dry_run:
        for path in {path.parent for path, text in crew if text is None}:
            remove_empty(path, root)
    if changes and not skills and not starter.has_map(config):
        notes.append(f"This project has no map yet: a table that names the files to open for each kind of task. "
                     f"To add it, run: {config.launcher} init --skills")
    return (changes or ["nothing to change"]) + notes


def _crew(config: cfg.Config, platforms: list[str], source: bool) -> tuple[list, list[str]]:
    """The plan for the engineers. With the generator, each one is a line in CLAUDE.md, and that file has a limit: new
    ones that do not fit stay out, because `generate` would refuse all of it."""
    crew, notes = team.plan(config, platforms, source)
    new = [path for path, text in crew if text is not None and not path.exists()]
    if not new or not source:
        return crew, notes
    try:
        render(config)
    except (SourceError, FileError):
        return crew, notes  # there is no source yet, or `generate` fails without them too, and says why
    try:
        render(config, dict(crew))
    except SourceError as exc:
        names = ", ".join(path.stem for path in new)
        return [(path, text) for path, text in crew if path not in new], [
            f"No new engineers: {names}. With them, {exc} You can also allow more lines, with: {config.launcher} set "
            f"generate.root_line_cap NUMBER. Then run init again. For fewer engineers: {config.launcher} set engineers "
            "NAME,NAME"]
    return crew, notes


def _rules_state(config: cfg.Config, text: str, planned: list[Path] = (), crew: dict | None = None) -> str:
    """For a file of the project's own generator: whether our rules in it are `current`, `old` or `missing`.

    Such a generator often writes one text into all the files, so the rules for any of them are right."""
    if any(starter.rules_for(config, doc, planned, crew=crew) in text for doc in PLATFORMS.values()):
        return "current"
    return "old" if has_block(text) else "missing"


def _for_the_source(config: cfg.Config, name: str, text: str, line: str, planned: list[Path],
                    crew: dict) -> list[str]:
    """What to say about a rules file that the project's own generator writes."""
    state = _rules_state(config, text, planned, crew)
    if state == "current":
        return []
    todo = (f"Its frugly rules are changed or from another version. In the source of that generator, replace the text "
            f"from {START} to {END} with what this prints" if state == "old" else
            "Add the frugly rules to the source of that generator. This prints them")
    return [f"Your own generator writes {name} (it says: {line!r}), so frugly did not change it. {todo}: "
            f"{config.launcher} show {name}"]


def show(config: cfg.Config, name: str) -> str:
    """The text that `init` would write, for the source of another generator: the rules, an engineer or a skill."""
    if name in PLATFORMS.values():
        return add_block("", starter.rules_for(config, name))
    if name in team.ROLES:
        return team.show(name, config.launcher)
    known = [*starter.STARTERS, *starter.OPTIONAL, starter.SETUP]
    if name in known:
        return starter.for_the_source(name, config)
    raise ValueError(f"nothing to show for {name!r}; choose from "
                     f"{', '.join([*PLATFORMS.values(), *team.ROLES, *known])}")


def _claude_hooks(root: Path, old: dict, config: cfg.Config, notes: list[str]) -> dict:
    """The settings with the hooks, or without them when something else supplies them."""
    if not config["hooks"]:
        return strip_hooks(old)
    if plugin_enabled(old):
        notes.append("The frugly plugin is enabled here, so settings hold no hooks.")
        return strip_hooks(old)
    if "frugly" in companions.active(root):  # for this user only
        if not own_hooks(old):
            notes.append("The frugly plugin is on for you, so the hooks were not added. For people "
                         f"without the plugin, run: {PLUGIN_OFF}, then init again.")
            return copy.deepcopy(old)
        notes.append("The hooks run twice for you, because your frugly plugin is on too. "
                     f"Run: {PLUGIN_OFF}")
    return add_hooks(old, config["launcher"])


COPY = "https://tonmoytalukder.github.io/frugly/docs/installation.html#a-copy-in-the-repository"
PLUGIN_OFF = "claude plugin disable frugly --scope local"


def uninstall(root: Path, dry_run: bool = False) -> list[str]:
    """Remove the hooks and the rules block. The user's own text and settings stay."""
    writes: list[tuple[Path, str | None]] = []
    for rel in (SETTINGS, CODEX_HOOKS_FILE):
        old = read_json_object(root / rel)
        new = strip_hooks(old)
        if new != old:
            # An empty Codex file held only our hooks. Claude's settings are the user's in any case.
            writes.append((root / rel, _dump(new) if new or rel == SETTINGS else None))
    settings = strip_hooks(read_json_object(root / SETTINGS))
    sources = []
    for name in PLATFORMS.values():
        doc = root / name
        if banner.foreign(doc):
            if has_block(read_text(doc)):
                sources.append(f"the rules in {name}, which your own generator writes: take them out of its source")
        elif doc.exists() and not is_generated(doc):
            text = read_text(doc)
            rest = remove_block(text, str(doc))
            if rest != text:
                # Only the block was in it, so this tool created the file. A link is the user's: it stays,
                # and so does the file it leads to.
                linked = doc.is_symlink() or len(starter.same_file(root, name)) > 1
                writes.append((doc, rest if rest.strip("\ufeff \n") or linked else None))
    skills = [*starter.untouched(root), *team.untouched(root)]
    writes += [(skill, None) for skill in skills]
    done = describe(apply(writes, dry_run))
    if not dry_run:
        for path in (*skills, root / CODEX_HOOKS_FILE):
            remove_empty(path.parent, root)
    left = [cfg.FILENAME] if (root / cfg.FILENAME).exists() else []
    if findings.folder_for(root).is_dir():
        left.append(f"{findings.FOLDER}/")
    left += _from_the_generator(root)
    if "autoCompactWindow" in settings:
        left.append(f"autoCompactWindow in {SETTINGS}")
    skill_trees = [tree for tree in starter.TREES.values() if root / tree not in starter.generated(root)]
    left += [f"{tree}/{name}" for tree in skill_trees
             for name in (*starter.STARTERS, *starter.OPTIONAL)
             if (root / tree / name / "SKILL.md").is_file() and root / tree / name / "SKILL.md" not in skills
             and not is_generated(root / tree / name / "SKILL.md")]
    closed = team.generated(root)
    left += [path.relative_to(root).as_posix() for name in team.ROLES
             for path in (root / team.CLAUDE / f"{name}.md", root / team.CODEX / f"{name}.toml")
             if path.is_file() and path not in skills and not is_generated(path) and path.parent not in closed]
    changed = (cfg.FILENAME, SETTINGS, CODEX_HOOKS_FILE, *PLATFORMS.values())
    left += [path.relative_to(root).as_posix() for rel in changed
             for path in sorted((root / rel).parent.glob(f"{Path(rel).name}*.bak"))]
    note = [f"Left in place: {text}" for text in sources]
    if left:
        note.append(f"Left in place; remove by hand if you do not want it: {', '.join(left)}")
    return (done or ["nothing to remove"]) + note


def _from_the_generator(root: Path) -> list[str]:
    """The source of the generator and what it wrote. The source is the user's text, so `uninstall` only names it."""
    try:
        source = cfg.load(root, [])["generate"]["source"]
    except cfg.ConfigError:
        source = cfg.DEFAULTS["generate"]["source"]
    made = [path for folder in GENERATED_IN for path in (root / folder).rglob("*")
            if path.suffix in (".md", ".toml") and path.is_file() and is_generated(path)]
    places = [*(name for name in PLATFORMS.values() if is_generated(root / name)),
              *(f"{folder}/" for folder in GENERATED_IN if any((root / folder) in path.parents for path in made))]
    here = (root / source).is_dir() and (places or (root / cfg.FILENAME).is_file())
    return [*([f"{source}/, the source of the generator"] if here else []),
            *([f"what `generate` wrote in {', '.join(places)}"] if places else [])]


def doctor(root: Path, strict: bool = False) -> tuple[list[str], int]:
    """Check the setup. Exit status 1 when something is wrong; for a warning only with `strict`."""
    lines: list[str] = []

    def report(level: str, text: str) -> None:
        lines.append(f"{level}: {text}")

    def settings_of(rel: str, level: str = "error") -> dict:
        try:
            return read_json_object(root / rel)
        except FileError as exc:
            report(level, str(exc))
            return {}

    skipped: list[str] = []
    try:
        config = cfg.load(root, skipped)
        for mistake in skipped:
            report("error", f"{cfg.FILENAME}: {mistake}. The hooks ignore it, and use the rest of the file. "
                            "If the key is right, this frugly is older than the file: update it.")
        if not skipped:
            report("ok", f"configuration, presets {', '.join(config['presets']) or 'none'}")
    except cfg.ConfigError as exc:
        report("error", f"{cfg.FILENAME}: {exc}. The hooks use the defaults until you fix it.")
        config = cfg.build(root, {})
    old = [key for key in cfg.REMOVED if key in settings_of(cfg.FILENAME, "warning")]
    if old:
        report("note", f"{', '.join(old)} in {cfg.FILENAME} does nothing any more, because that part was taken out. "
                       "You can delete it")
    missing = [name for name in detect_presets(root) if name not in config["presets"]]
    if missing:
        report("note", f"the repository also has {', '.join(missing)}. Add it to presets in {cfg.FILENAME}, "
                       f"unless you left it out on purpose")
    if config["launcher"] and not (root / config["launcher"]).is_file():
        report("error", f"launcher {config['launcher']} does not exist, so no hook runs")

    later = team.newer(root)
    if later:
        report("warning", f"this project was set up by frugly {later}, and yours is {__version__}. Update frugly")
    copy_version = team.old_copy(config)
    if copy_version:
        report("warning", f"the copy of frugly in this project, {config.launcher}, is version {copy_version}, and this "
                          f"is {__version__}. Replace the copy: {COPY}")

    platforms = platforms_here(root)
    settings = settings_of(SETTINGS)
    if "claude" in platforms or not platforms or "frugly" in companions.active(root):
        _check_claude(root, config, settings, settings_of(LOCAL_SETTINGS, "warning"), report)
    if "agents" in platforms or (not config["hooks"] and (root / ".codex").is_dir()):  # from a generator
        _check_codex(root, config, settings_of(CODEX_HOOKS_FILE), report)

    written: set[str] = set()
    if (root / config["generate"]["source"]).is_dir():
        written = {"CLAUDE.md", "AGENTS.md", *(["GEMINI.md"] if config["generate"]["gemini"] else [])}
        try:
            messages, status = generate(config, check=True)
            for message in messages:
                report("error" if status else "ok", message)
        except (SourceError, FileError) as exc:
            report("error", str(exc))
    blocks = 0
    used = {PLATFORMS[platform] for platform in platforms} or set(PLATFORMS.values())
    for name in PLATFORMS.values():
        if name in written or not (root / name).is_file():
            continue
        try:
            text = read_text(root / name)
            if later and has_block(text):
                blocks += 1
                report("ok", f"rules block in {name}, from the newer frugly")
                continue
            if banner.foreign(root / name):
                state = _rules_state(config, text)
                blocks += state != "missing" or name in used
                if state == "current":
                    report("ok", f"frugly rules in {name}, which your own generator writes")
                elif state == "old":
                    report("warning", f"the frugly rules in {name} are changed or from another version. Your own "
                                      f"generator writes that file, so change them in its source. To print them, "
                                      f"run: {config.launcher} show {name}")
                elif name in used:
                    report("note", f"your own generator writes {name}, so init adds no rules to it. To print them for "
                                   f"its source, run: {config.launcher} show {name}")
                continue
            if not has_block(text):
                continue
            blocks += 1
            if add_block(text, starter.rules_for(config, name), name) == text:
                report("ok", f"rules block in {name}")
            else:
                report("warning", f"the rules block in {name} is changed or from another version. "
                                  f"Run: {config.launcher} init")
        except FileError as exc:
            report("error", str(exc))
    if not blocks and not written:
        report("warning", "no rules block in CLAUDE.md, AGENTS.md or GEMINI.md")
    if config["findings"] and findings.path_for(config).is_file():
        report("ok", f"findings are logged in {findings.path_for(config)}")
    for level, text in starter.check(config):
        report(level, text)
    writes, _ = _crew(config, platforms, (root / config["generate"]["source"]).is_dir())
    if writes:
        names = ", ".join(sorted({path.stem for path, _ in writes}))
        report("note", f"the engineers do not match this project or this version: {names}. Run: {config.launcher} init")
    if "claude" in platforms or "frugly" in companions.active(root):
        from . import search
        report("ok", search.about(config)[0])
    return lines, int(any(line.startswith(("error:", "warning:") if strict else "error:") for line in lines))


def _compare(present: dict[str, list[tuple]], config: cfg.Config, codex: bool) -> tuple[list[str], list[str]]:
    """(hooks that are there more than once, hooks that are missing or differ)"""
    wanted = own_hooks({"hooks": _wanted(config["launcher"], codex)})
    return (sorted(name for name, found in present.items() if len(found) > 1),
            sorted(name for name in wanted if present.get(name, [None])[0] != wanted[name][0]))


def _check_claude(root: Path, config: cfg.Config, settings: dict, local: dict, report) -> None:
    present, run = own_hooks(settings), f"Run: {config.launcher} init"
    active = "frugly" in companions.active(root)
    twice, changed = _compare(present, config, codex=False)
    if present and plugin_enabled(settings):
        report("error", f"the hooks run twice: the plugin is enabled and the settings hold them too. {run}")
    elif present and active:
        report("error", "the hooks run twice for you: your frugly plugin is on and the project settings "
                        f"hold them too. Run: {PLUGIN_OFF}")
    elif active:
        report("ok", "the plugin supplies the hooks")
    elif not config["hooks"]:
        if present:
            report("warning", f"'hooks' is false in {cfg.FILENAME}, but {SETTINGS} holds them. {run}")
        else:
            report("ok", f"the hooks are off in {cfg.FILENAME}")
    elif twice:
        report("error", f"these hooks are in {SETTINGS} more than once: {', '.join(twice)}. {run}")
    elif present and len(present) < len(HOOKS):
        report("error", f"some hooks are missing from {SETTINGS}. {run}")
    elif not present:
        report("warning", f"no hooks in the project settings. {run}. When the plugin supplies them for each "
                          f"user, or nobody wants them, run it with --no-hooks")
    elif changed and not team.newer(root):
        report("warning", f"hooks changed or from another version: {', '.join(changed)}. {run}")
    else:
        report("ok", "all hooks are in the project settings")

    from .agents import without_tools
    wide = without_tools(root)
    if wide:
        report("note", f"{len(wide)} subagent(s) load every tool, so each starts large. "
                       f"To see what that costs, run: {config.launcher} agents")
    window, want = settings.get("autoCompactWindow"), config["compact"]["window"]
    if window == want:
        report("ok", f"autoCompactWindow is {window}")
    else:
        report("warning", f"autoCompactWindow is {window or 'not set'} in {SETTINGS}; "
                          f"compact.window is {want}. Run: {config.launcher} compact-window {want}")
    if want < cfg.SMALLEST_WINDOW:
        report("warning", f"compact.window is {want}, and Claude Code takes {cfg.SMALLEST_WINDOW} or more")
    # `local` is a personal file, not committed, that wins over the project settings.
    if local.get("autoCompactWindow", want) != want:
        report("warning", f"{LOCAL_SETTINGS} overrides autoCompactWindow: {local['autoCompactWindow']}")
    if settings.get("disableAllHooks") or local.get("disableAllHooks"):
        report("warning", "disableAllHooks is set, so no hook runs")
    if own_hooks(local) and (present or active):
        report("error", f"the hooks run twice: {LOCAL_SETTINGS} holds them too")


def _check_codex(root: Path, config: cfg.Config, settings: dict, report) -> None:
    present, run = own_hooks(settings), f"Run: {config.launcher} init"
    twice, changed = _compare(present, config, codex=True)
    if present and codex_plugin_enabled():
        report("error", f"the Codex hooks run twice: your plugin is on and {CODEX_HOOKS_FILE} holds them "
                        f"too. {run}")
    elif not present:
        if config["hooks"] and not codex_plugin_enabled():
            report("note", f"no hooks for Codex. {run}")
        elif not config["hooks"] and not codex_plugin_enabled() and _codex_config():
            report("note", "no hook of frugly runs in your Codex: `hooks` is off in this project, and your Codex does "
                           "not have the plugin. The commands work. To add it: codex plugin marketplace add "
                           "TonmoyTalukder/frugly, then codex plugin add frugly@frugly, then /hooks in Codex")
    elif twice:
        report("error", f"these hooks are in {CODEX_HOOKS_FILE} more than once: {', '.join(twice)}. {run}")
    elif changed and not team.newer(root):
        report("warning", f"Codex hooks changed or from another version: {', '.join(changed)}. {run}")
    elif new := _not_trusted(root, present):
        report("warning", f"your Codex skips these hooks, because you did not trust them yet: {', '.join(new)}. "
                          "Without them it gets no hints, and few findings. Open Codex here and enter /hooks")
    else:
        report("ok", f"Codex hooks are in {CODEX_HOOKS_FILE}; Codex runs them after you trust them "
                     f"with /hooks")
