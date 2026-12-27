#!/usr/bin/env python3
"""Write the plugin manifests, hooks and shared skills from the package, so they cannot differ.

    python3 scripts/sync_plugin.py           write
    python3 scripts/sync_plugin.py --check   fail on drift (CI)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from frugly import __version__, skills  # noqa: E402
from frugly.install import CODEX_HOOKS, CODEX_PLUGIN_COMMAND, PLUGIN_COMMAND, hook_groups  # noqa: E402

TEXT = ("Keeps coding-agent sessions small: times compaction, finds code without long searches, "
        "keeps rules in one place.")
REPOSITORY = "https://github.com/TonmoyTalukder/frugly"
SITE = "https://tonmoytalukder.github.io/frugly/"


def outputs() -> dict:
    author = {"name": "Tonmoy Talukder"}
    plugin = {"name": "frugly", "version": __version__, "description": TEXT,
              "author": author, "repository": REPOSITORY, "license": "Apache-2.0", "skills": "./skills/"}
    listing = {  # shown in Anthropic's plugin directory; Codex does not know these keys
        "homepage": SITE, "documentationUrl": f"{SITE}docs/",
        "supportUrl": f"{REPOSITORY}/issues", "privacyPolicyUrl": f"{SITE}docs/privacy.html",
        "keywords": ["tokens", "context", "compaction", "hooks", "skills"]}
    return {
        ".claude-plugin/plugin.json": dict(plugin, **listing),
        # Without a `hooks` key, Codex would run hooks/hooks.json, which is for Claude Code.
        ".codex-plugin/plugin.json": dict(plugin, hooks="./hooks/codex.json"),
        ".claude-plugin/marketplace.json": {
            "name": "frugly", "owner": author, "metadata": {"description": TEXT},
            "plugins": [{"name": "frugly", "source": "./", "description": TEXT,
                         "version": __version__}]},
        "hooks/hooks.json": {"hooks": hook_groups(PLUGIN_COMMAND)},
        "hooks/codex.json": {"hooks": hook_groups(CODEX_PLUGIN_COMMAND, CODEX_HOOKS, codex=True)},
        **{f"skills/{name}/SKILL.md": skills.template(name) for name in skills.IN_THE_PLUGIN},
    }


def main() -> int:
    check, drift = "--check" in sys.argv, 0
    for rel, data in outputs().items():
        path, text = ROOT / rel, data if isinstance(data, str) else json.dumps(data, indent=2) + "\n"
        if path.exists() and path.read_text(encoding="utf-8") == text:
            continue
        drift += 1
        print(f"{'drift' if check else 'wrote'}: {rel}")
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return int(check and drift > 0)


if __name__ == "__main__":
    sys.exit(main())
