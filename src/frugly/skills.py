"""Starter skills: where they go, and whether the task table still matches the repository.

The templates name no language and no framework. The setup skill fills in the task table from the
repository itself, so the same templates serve every kind of project.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import banner, companions, team
from .config import Config, load_for_hook
from .rules import budget_rules

TEMPLATES = Path(__file__).parent / "templates"
ENTRY = "change-workflow"
SETUP = "frugly-setup"
STARTERS = (ENTRY, "ask-first", "project-notes")
OPTIONAL = {  # name: when it fits a project
    "pr-review": "someone reviews pull requests or branches here, and not everybody has the plugin, which brings it",
    "grill-me": "someone wants a plan or an idea tested with hard questions before the work starts",
    "spec-and-plan": "changes take more than one sitting, or several people agree on them first",
    "architecture-review": "the project has layers or modules, and someone reviews how it is built",
    "database-changes": "the project has its own stored data and migrations",
    "api-changes": "other code calls this project: a client, another service, or users of a package",
    "access-and-security": "users sign in, or records belong to a user, a team or a customer",
    "design-styles": "the project has its own screens, and someone picks or follows a visual style",
}
IN_THE_PLUGIN = ("pr-review",)  # sync_plugin.py puts these into the plugin, so an update brings them to everybody
DOCS = ("CLAUDE.md", "AGENTS.md", "GEMINI.md")
UNFILLED = "<!-- frugly:unfilled -->"
TREES = {"claude": ".claude/skills", "agents": ".agents/skills"}  # Gemini has no skills folder here
DOC_TREES = {"CLAUDE.md": ".claude/skills", "AGENTS.md": ".agents/skills"}

_CELL = re.compile(r"(?<!\\)\|")
_CODE = re.compile(r"`\s*([^`\s][^`]*)`")
_PATH = re.compile(r"^\.?[\w@()\[\]-][\w.@()\[\]+-]*(?:/[\w.@()\[\]+-]+)*/?$")
_ROOT_FILE = re.compile(r"\.(?:md|json|toml|ya?ml|xml)$")


def template(name: str) -> str:
    return (TEMPLATES / f"{name}.md").read_text(encoding="utf-8")


# In a repository with the generator, the installed skill is a copy that is written again each time.
_NOTES_HERE = "Put it in `<area>.md` in this folder, add new areas to the table, and keep it short:"
_NOTES_SOURCE = ("The file you are reading is generated, so do not change it. Put the note in\n"
                 "`{source}/project-notes/<area>.md`, with a lowercase name such as `builds.md`. Add\n"
                 "new areas to the table in `{source}/project-notes.md`, then run\n"
                 "`{launcher} generate`. Keep a note short:")


_NOTES_ELSEWHERE = ("The file you are reading is generated, so do not change it. Put the note in its source: one file\n"
                    "`<area>.md` for each area, beside the source of this skill. Add new areas to the table there,\n"
                    "then run the generator of this project. Keep a note short:")


def _started(name: str, config: Config) -> str:
    """The template, with the way that this project starts frugly."""
    return template(name).replace("`frugly ", f"`{config.launcher} ")


def text_of(name: str, config: Config, source: bool) -> str:
    """A skill as it is installed: `source` when the generator renders it."""
    text = _started(name, config)
    if source and name == "project-notes":
        folder = f"{config['generate']['source']}/skills"
        text = text.replace(_NOTES_HERE, _NOTES_SOURCE.format(source=folder, launcher=config.launcher))
    return text


def for_the_source(name: str, config: Config) -> str:
    """A skill for the source of the project's own generator."""
    text = _started(name, config).replace(_NOTES_HERE, _NOTES_ELSEWHERE)
    if name == SETUP:
        text = text.replace("Run `{finish}`", f"Run that generator, then `{config.launcher} doctor`")
        text = text.replace("{entry}", f"the source of `{ENTRY}`, which this project's own generator reads")
        text = text.replace("{launcher}", config.launcher)
    return text


def generated(root: Path) -> dict[Path, str]:
    """The folders of skills that the project's own generator writes, each with a file and its banner."""
    found = {}
    for tree in TREES.values():
        for path in sorted((root / tree).glob("*/SKILL.md")):
            line = banner.foreign(path)
            if line:
                found[root / tree] = f"{path.parent.name}/{path.name} says: {line!r}"
                break
    return found


def show(name: str, config: Config) -> str:
    """The text of a skill for `frugly skill`: the project's own when it has one, else ours. So an engineer can use a
    skill that nobody added, and no session pays for its description."""
    for path in (*(skill_path(config, tree, name) for tree in TREES.values()), source_path(config, name)):
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
    if name not in OPTIONAL and name != "ask-first":  # the others are empty until a project fills them
        raise ValueError(f"no skill {name!r} here; choose from {', '.join(['ask-first', *OPTIONAL])}")
    return text_of(name, config, False)


def choose(value: str) -> list[str]:
    """The skills of `--skills [NAMES]`: nothing is the usual set, `all` adds the optional ones."""
    known = [*STARTERS, *OPTIONAL]
    listed = [n.strip() for n in value.split(",") if n.strip()]
    names = {"": list(STARTERS), "all": known}.get(value) or listed
    wrong = [n for n in names if n not in known]
    if wrong:
        raise ValueError(f"unknown skill {', '.join(wrong)}; choose from {', '.join(known)} or all")
    return names


def skill_path(config: Config, tree: str, name: str) -> Path:
    return config.root / tree / name / "SKILL.md"


def source_path(config: Config, name: str) -> Path:
    return config.root / config["generate"]["source"] / "skills" / f"{name}.md"


def plan(config: Config, platforms: list[str], names: list[str], source: bool) -> tuple[list, list[str]]:
    """What to write, and notes. A skill that exists is the user's and stays as it is."""
    trees = [TREES[p] for p in platforms if p in TREES]
    if not trees:
        return [], ["No skills written: they need the platform claude or agents."]
    writes, notes = [], []
    closed = generated(config.root)
    missing: dict[Path, list[str]] = {config.root / t: [] for t in trees if config.root / t in closed}
    if "frugly" in companions.in_project(config.root) and set(names) & set(IN_THE_PLUGIN):
        notes.append(f"Not added, because the frugly plugin is on for everybody here and brings it: "
                     f"{', '.join(n for n in names if n in IN_THE_PLUGIN)}.")
        names = [n for n in names if n not in IN_THE_PLUGIN]
    for name in names:
        for path in [source_path(config, name)] if source else [skill_path(config, t, name) for t in trees]:
            if path.exists():
                notes.append(f"Kept your {path.relative_to(config.root).as_posix()}")
            elif path.parent.parent in closed:
                missing[path.parent.parent].append(name)
            else:
                writes.append((path, text_of(name, config, source)))
    for folder, absent in missing.items():
        if absent:
            notes.append(f"Your own generator writes {folder.relative_to(config.root).as_posix()}/ "
                         f"({closed[folder]}), so frugly wrote no skills there. Add these to the source of that "
                         f"generator: {', '.join(absent)}. To print one, run: {config.launcher} show {absent[0]}")
    if (writes or any(missing.values())) and ENTRY not in names and any(
            p.is_file()
            for p in (source_path(config, ENTRY), *(skill_path(config, t, ENTRY) for t in trees))):
        notes.append(f"Next: name the new skill in the rows of {ENTRY} where it helps. "
                     f"The {SETUP} skill can do it.")
    trees = [t for t in trees if config.root / t not in closed]
    if ENTRY in names and not trees:
        notes.append(f"Next: fill in the task table of {ENTRY}, in the source of your generator. Tell your assistant: "
                     f"run `{config.launcher} show {SETUP}` and follow it.")
    elif ENTRY in names:
        entries = [source_path(config, ENTRY)] if source else [skill_path(config, t, ENTRY) for t in trees]
        shown = " and ".join(f"`{p.relative_to(config.root).as_posix()}`" for p in entries)
        finish = f"{config.launcher} doctor"
        if source:
            finish = f"{config.launcher} generate && {finish}"
        text = template(SETUP)
        for key, value in {"entry": shown, "finish": finish, "launcher": config.launcher}.items():
            text = text.replace("{" + key + "}", value)
        # Always beside the other skills, never in the source: a person starts it, so its
        # description must not be sent in every session, and the generator would drop that key.
        writes += [(skill_path(config, t, SETUP), text) for t in trees]
        notes.append(f"Next: start your assistant here and run the {SETUP} skill (Claude Code: /{SETUP}). "
                     f"It fills in the task table and asks you before it saves.")
        if "superpowers" in companions.active(config.root):
            notes.append(f"Note: {CLASH}.")
    return writes, notes


def same_file(root: Path, doc: str) -> list[str]:
    """`doc` and every other rules file that is a link to it, or that it is a link to."""
    real = (root / doc).resolve()
    return [name for name in DOCS if (root / name).resolve() == real]


def has_entry(root: Path, doc: str, planned: list[Path] = ()) -> bool:
    """Whether an assistant that reads `doc` has the entry skill, now or after `planned`."""
    trees = [DOC_TREES[name] for name in same_file(root, doc) if name in DOC_TREES]
    paths = [root / tree / ENTRY / "SKILL.md" for tree in trees]
    return any(path.is_file() or path in planned for path in paths)


def has_map(config: Config) -> bool:
    """Whether the project has the entry skill, or the skill of its own that `search.map` names."""
    return any(path.is_file() for name in (ENTRY, config["search"]["map"])
               for path in (source_path(config, name), *(skill_path(config, t, name) for t in TREES.values())))


def rules_for(config: Config, doc: str, planned: list[Path] = (), entry: bool = False,
              crew: dict[Path, str | None] | None = None) -> str:
    """The rules for `doc`. The hooks that some rules need run in Claude Code only."""
    return budget_rules(config.launcher, entry or has_entry(config.root, doc, planned),
                        hooks="CLAUDE.md" in same_file(config.root, doc), findings=config["findings"],
                        team=team.is_here(config, same_file(config.root, doc), crew),
                        graph=config["search"]["mode"] in ("auto", "graph", "first"))


def listing(config: Config) -> list[str]:
    """For `frugly suggest`: the optional skills of this package, then those by others."""
    lines = ["Optional skills of frugly, for any language. Add the ones that fit:",
             f"  {config.launcher} init --skills NAME,NAME", ""]
    for name, fits in OPTIONAL.items():
        paths = [source_path(config, name), *(skill_path(config, t, name) for t in TREES.values())]
        lines.append(f"  {name}{' (here)' if any(p.is_file() for p in paths) else ''}: {fits}")
    return [*lines, "", *team.listing(config), "", *companions.listing(config.root)]


def untouched(root: Path) -> list[Path]:
    """Installed skills that `uninstall` can remove: the setup skill, and unchanged templates."""
    found, seen, closed, config = [], set(), generated(root), load_for_hook(root)
    for tree in (tree for tree in TREES.values() if root / tree not in closed):
        for name in (*STARTERS, *OPTIONAL, SETUP):
            path = root / tree / name / "SKILL.md"
            if not path.is_file() or path.resolve() in seen:
                continue
            seen.add(path.resolve())
            alone = len(list(path.parent.iterdir())) == 1
            text = path.read_text(encoding="utf-8", errors="replace")
            if name == SETUP or (alone and text in (template(name), _started(name, config))):
                found.append(path)
    return found


def rows(text: str) -> list[list[str]]:
    """The cells of the task table, without its header."""
    return table(text)[1:]


def table(text: str) -> list[list[str]]:
    """The first table whose header starts with Task: the header, then the rows."""
    out: list[list[str]] = []
    inside = False
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            if inside:
                break
            continue
        cells = [c.strip().replace("\\|", "|") for c in _CELL.split(line.strip("|"))]
        if inside:
            if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                out.append(cells)
        elif cells[0].lower() == "task":
            out, inside = [cells], True
    return out


def is_path(token: str) -> bool:
    """A path that can be checked: no placeholder or pattern, no command, URL, route or package."""
    token = token.strip()
    return bool(_PATH.match(token)) and not token.startswith("@") and (
        "/" in token or bool(_ROOT_FILE.search(token)))


CLASH = (f"superpowers is on together with {ENTRY}, and each wants to start every task its own way. Keep "
         f"one: claude plugin disable superpowers --scope local, or delete the {ENTRY} skill")


def _missing(name: str, known: set[str], plugins: set[str]) -> str:
    """What is wrong with a skill that the table names, or nothing."""
    plugin, colon, _ = name.partition(":")
    if not colon:
        return "" if name in known else f"no skill {name!r} here"
    if plugin in plugins:
        return ""
    return (f"{name!r} is from a plugin that .claude/settings.json does not turn on, so others may not "
            f"have it. Install it with --scope project")


def _wrong_place(root: Path, token: str) -> str:
    """What is wrong with `path` or `path:Name` in the map, or nothing."""
    path, colon, name = token.partition(":")
    if not is_path(path) or (colon and not re.fullmatch(r"[A-Za-z_$][\w$.]*", name)):
        return ""
    if not (root / path).exists():
        return f"{path} does not exist"
    if name and (root / path).is_file() and not re.search(
            rf"(?<![\w$]){re.escape(name.rsplit('.', 1)[-1])}(?![\w$])",
            (root / path).read_text(encoding="utf-8", errors="replace")):
        return f"{path} has no {name}"
    return ""


def check(config: Config) -> list[tuple[str, str]]:
    """(level, text) for `doctor`. Nothing when the entry skill is not installed."""
    root, source = config.root, source_path(config, ENTRY)
    if source.is_file():
        files = [source]
        known = {p.stem for p in source.parent.glob("*.md")}
    else:
        files = [p for t in TREES.values() if (p := skill_path(config, t, ENTRY)).is_file()]
        known = set()
    known |= {p.parent.name for t in TREES.values() for p in (root / t).glob("*/SKILL.md")}
    if not files:
        return []
    out, texts = [], [p.read_text(encoding="utf-8", errors="replace") for p in files]
    plugins = companions.in_project(root)
    if "superpowers" in companions.active(root):
        out.append(("warning", CLASH))
    if len(set(texts)) > 1:
        out.append(("warning", f"{ENTRY} differs between {TREES['claude']} and {TREES['agents']}"))
    where, table = files[0].relative_to(root).as_posix(), rows(texts[0])
    if UNFILLED in texts[0] or not table:
        out.append(("warning", f"the task table in {where} is not filled in. Run the {SETUP} skill"))
    for cells in table:
        task, skills, *paths = [*cells, "", ""][:4]
        for name in _CODE.findall(skills):
            problem = _missing(name.split()[0], known, plugins)
            if problem:
                out.append(("warning", f"{where}, row {task!r}: {problem}"))
        for token in _CODE.findall(" ".join(paths)):
            problem = _wrong_place(root, token.strip())
            if problem:
                out.append(("warning", f"{where}, row {task!r}: {problem}"))
    return out or [("ok", f"task table in {where}, {len(table)} row(s)")]
