"""Skills and plugins by other people that fit some projects.

This is a list of names, not a bundle: each one is installed from its own source, by the user, and
keeps its own licence and updates. frugly never installs one.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

OFFICIAL = "claude-plugins-official"  # Claude Code knows this marketplace without adding it
SETTINGS = (".claude/settings.json", ".claude/settings.local.json")

# id: plugin@marketplace. add: the repository of a marketplace that must be added first.
# skill: how the task table names it; empty when it is not a skill that a row can load.
COMPANIONS = (
    {"id": "impeccable@impeccable", "add": "pbakaus/impeccable", "skill": "impeccable:impeccable",
     "group": "interface", "licence": "Apache-2.0", "source": "https://github.com/pbakaus/impeccable",
     "fits": "the project often gets new screens, and quality matters more than cost: in a small test it "
             "was best for a new page, weakest for improving one, and used about twice the tokens",
     "effect": "a skill with its own helper program, which it downloads when it is missing, and a hook "
               "at the start of a session and after each edit"},
    {"id": "frontend-design@" + OFFICIAL, "skill": "frontend-design:frontend-design",
     "group": "interface", "licence": "Apache-2.0",
     "source": "https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design",
     "fits": "the project has its own screens. The usual choice: short, without hooks, and in the same test "
             "better than no skill for both new and existing pages",
     "effect": "a skill"},
    {"id": "unslop@heydamir", "add": "heydamir/unslop", "skill": "unslop:unslop",
     "group": "interface", "licence": "CC-BY-4.0", "source": "https://github.com/heydamir/unslop",
     "fits": "existing screens look generated and need a direction of their own",
     "effect": "a skill"},
    {"id": "ui-ux-pro-max@ui-ux-pro-max-skill", "add": "nextlevelbuilder/ui-ux-pro-max-skill",
     "skill": "ui-ux-pro-max:ui-ux-pro-max", "group": "interface", "licence": "MIT",
     "source": "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill",
     "fits": "the team starts many designs and wants a catalogue of styles, palettes and fonts to pick from",
     "effect": "7 skills, and a search script that needs Python"},
    {"id": "postgres-best-practices@supabase-agent-skills", "add": "supabase/agent-skills",
     "skill": "postgres-best-practices:supabase-postgres-best-practices", "group": "database",
     "licence": "MIT", "source": "https://github.com/supabase/agent-skills",
     "fits": "the project uses PostgreSQL, hosted anywhere, and people write queries, indexes or row rules",
     "effect": "a skill, and a connection to the documentation server of Supabase"},
    {"id": "engineering@knowledge-work-plugins", "add": "anthropics/knowledge-work-plugins",
     "skill": "engineering:system-design", "group": "architecture", "licence": "Apache-2.0",
     "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/engineering",
     "fits": "the team designs systems, handles incidents and writes decision records with an assistant",
     "effect": "10 skills, and connections to outside services such as Slack, Jira and Datadog, which ask "
               "for a sign-in"},
    {"id": "security-guidance@" + OFFICIAL, "group": "security", "licence": "Apache-2.0",
     "source": "https://github.com/anthropics/claude-plugins-official/tree/main/plugins/security-guidance",
     "fits": "the project handles sign-in, payments, personal data or uploads",
     "effect": "hooks after each edit and at the end of each answer; its reviews call a large model, "
               "which costs extra. Not a skill, so no row names it"},
    {"id": "skill-creator@" + OFFICIAL, "skill": "skill-creator:skill-creator", "group": "skills",
     "licence": "Apache-2.0",
     "source": "https://github.com/anthropics/claude-plugins-official/tree/main/plugins/skill-creator",
     "fits": "the project has several skills of its own and the team writes more",
     "effect": "a skill"},
    {"id": "superpowers@" + OFFICIAL, "group": "workflow", "licence": "MIT",
     "source": "https://github.com/obra/superpowers",
     "fits": "the team wants one strict method for all work: design first, then tests, then code. "
             "Use it instead of change-workflow, not together with it",
     "effect": "15 skills, and a hook at the start of a session"},
)


def name_of(plugin_id: str) -> str:
    return plugin_id.split("@")[0]


def install_commands(companion: dict) -> list[str]:
    """`--scope project` records the plugin in the project settings, so teammates see it too."""
    add = [f"claude plugin marketplace add {companion['add']}"] if companion.get("add") else []
    return [*add, f"claude plugin install {companion['id']} --scope project"]


def _enabled(path: Path) -> dict[str, bool]:
    try:
        plugins = json.loads(path.read_text(encoding="utf-8-sig"))["enabledPlugins"]
        return {str(k): bool(v) for k, v in plugins.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}  # `doctor` reports a broken settings file itself


def in_project(root: Path) -> set[str]:
    """The names of the plugins that the committed settings turn on."""
    return {name_of(k) for k, on in _enabled(root / SETTINGS[0]).items() if on}


def active(root: Path) -> set[str]:
    """The names of the plugins that are on for this user here. The nearest setting wins."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    merged = _enabled(home / "settings.json")
    for rel in SETTINGS:
        merged.update(_enabled(root / rel))
    return {name_of(k) for k, on in merged.items() if on}


def listing(root: Path) -> list[str]:
    """The list for `frugly suggest`."""
    on, lines = active(root), [
        "Skills and plugins by other people. frugly does not install, check or maintain them.",
        "Install only what the project needs, and one per group: the description of each skill is sent "
        "in every session."]
    for item in COMPANIONS:
        name = name_of(item["id"])
        lines += ["", f"{name} (group: {item['group']}{', already on here' if name in on else ''})",
                  f"  Fits when: {item['fits']}",
                  f"  Adds: {item['effect']}",
                  f"  Licence: {item['licence']}. Source: {item['source']}"]
        if item.get("skill"):
            lines.append(f"  In the task table: `{item['skill']}`")
        lines += [f"  Install: {command}" for command in install_commands(item)]
    return lines
