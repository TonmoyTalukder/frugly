"""The team: subagents for the roles of a software company, in any language and framework.

They are optional, because the description of each one is sent in every session. A file has a short `tools` line,
so the subagent starts small, and those that only read have no tool that edits.
"""
from __future__ import annotations

from pathlib import Path

from .config import Config
from .files import read_text

TEMPLATES = Path(__file__).parent / "templates" / "agents"
GROUPS = {  # group: {name: when it fits a project}
    "Plan": {
        "product-analyst": "requests are vague, and someone has to turn them into criteria",
        "software-architect": "changes touch several parts and need a plan first",
        "ui-ux-engineer": "the project has its own screens",
    },
    "Build": {
        "backend-engineer": "there is server code",
        "frontend-engineer": "there are screens in a browser",
        "mobile-engineer": "there is an app for phones or tablets",
        "database-engineer": "the project has its own stored data and migrations",
        "data-engineer": "data is imported, exported, reported on or moved by jobs",
        "ai-engineer": "a feature uses a language model or a trained model",
        "systems-engineer": "it is a command line tool, a library, a desktop program or a device",
        "devops-engineer": "builds, checks, containers or infrastructure are in the repository",
    },
    "Check and care": {
        "test-engineer": "always",
        "debugger": "always",
        "pr-reviewer": "always",
        "security-reviewer": "users sign in, or outside input comes in",
        "performance-engineer": "speed or cost matters, with data of a real size",
        "reliability-engineer": "it runs for others, and somebody looks after it",
        "maintenance-engineer": "the code is old enough to need upgrades and cleaning",
        "release-engineer": "versions are published or deployed for others",
        "technical-writer": "there is documentation that people rely on",
    },
}
ROLES = {name: fits for group in GROUPS.values() for name, fits in group.items()}
USUAL = ("software-architect", "test-engineer", "debugger", "pr-reviewer")  # they fit every project
CLAUDE, CODEX = ".claude/agents", ".codex/agents"


def template(name: str) -> str:
    """The file as the generator reads it, with the key for Codex."""
    return (TEMPLATES / f"{name}.md").read_text(encoding="utf-8")


def for_claude(name: str) -> str:
    return "".join(line for line in template(name).splitlines(keepends=True) if not line.startswith("codex_"))


def for_codex(name: str) -> str:
    from .generate import codex_agent, split_frontmatter
    meta, body = split_frontmatter(template(name), TEMPLATES / f"{name}.md")
    return codex_agent(name, meta, body.replace(".claude/skills/", ".agents/skills/"))


def choose(value: str) -> list[str]:
    """The roles of `--agents [NAMES]`: nothing is the usual four, `all` is the whole team."""
    listed = [n.strip() for n in value.split(",") if n.strip()]
    names = {"": list(USUAL), "all": list(ROLES)}.get(value) or listed
    wrong = [n for n in names if n not in ROLES]
    if wrong:
        raise ValueError(f"unknown subagent {', '.join(wrong)}; choose from {', '.join(ROLES)} or all")
    return names


def source_path(config: Config, name: str) -> Path:
    return config.root / config["generate"]["source"] / "agents" / f"{name}.md"


def files(config: Config, platforms: list[str], name: str, source: bool) -> list[tuple[Path, str]]:
    if source:
        return [(source_path(config, name), template(name))]
    return [*([(config.root / CLAUDE / f"{name}.md", for_claude(name))] if "claude" in platforms else []),
            *([(config.root / CODEX / f"{name}.toml", for_codex(name))] if "agents" in platforms else [])]


def plan(config: Config, platforms: list[str], names: list[str], source: bool) -> tuple[list, list[str]]:
    """What to write, and notes. A file that exists is the user's and stays as it is."""
    if not {"claude", "agents"} & set(platforms):
        return [], ["No subagents written: they need the platform claude or agents."]
    writes, notes = [], []
    for name in names:
        for path, text in files(config, platforms, name, source):
            if path.exists():
                notes.append(f"Kept your {path.relative_to(config.root).as_posix()}")
            else:
                writes.append((path, text))
    if writes:
        notes.append("New sessions see the new subagents. Each description is sent in every session, so keep only the "
                     "ones that you use.")
    return writes, notes


def untouched(root: Path) -> list[Path]:
    """The installed subagents that nobody changed, for `uninstall`."""
    return [path for name in ROLES for path, text in ((root / CLAUDE / f"{name}.md", for_claude(name)),
                                                      (root / CODEX / f"{name}.toml", for_codex(name)))
            if path.is_file() and read_text(path) == text]


def is_here(config: Config, docs: list[str], planned: list[Path] = ()) -> bool:
    """Whether an assistant that reads one of `docs` has one of these subagents, now or after `planned`."""
    paths = [path for name in ROLES for path in (
        source_path(config, name),
        *([config.root / CLAUDE / f"{name}.md"] if "CLAUDE.md" in docs else []),
        *([config.root / CODEX / f"{name}.toml"] if "AGENTS.md" in docs else []))]
    return any(path in planned or path.is_file() for path in paths)


def listing(config: Config) -> list[str]:
    """For `frugly suggest`."""
    lines = ["Subagents of frugly, one for each role in a software team. Add the ones that fit:",
             f"  {config.launcher} init --agents NAME,NAME", ""]
    for name, fits in ROLES.items():
        here = any(p.is_file() for p in (source_path(config, name), config.root / CLAUDE / f"{name}.md",
                                         config.root / CODEX / f"{name}.toml"))
        lines.append(f"  {name}{' (here)' if here else ''}: {fits}")
    return lines
