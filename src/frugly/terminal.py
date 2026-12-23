"""The command in the user's own terminal, when frugly is a plugin of Claude Code or Codex.

Claude Code puts the command of a plugin on the PATH of its own sessions only, and Codex may not even do
that. A plugin cannot run anything when it is installed. So `init` and `link` add a link in `~/.local/bin`.
"""
from __future__ import annotations

import os
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "bin" / "frugly"


def _homes() -> list[tuple[Path, Path, Path]]:
    """For Claude Code and Codex: its folder, that of the plugins it runs, and that of the marketplaces."""
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").resolve() / "plugins"
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
    return [(claude, claude / "cache", claude / "marketplaces"),
            (codex, codex / "plugins" / "cache", codex / ".tmp" / "marketplaces")]


def _in_a_plugin(path: Path) -> bool:
    return any(home in (path, *path.parents) for home, _, _ in _homes())


def _target(source: Path) -> Path | None:
    """The file to link to, or None when this is not a plugin. The copy that runs is in a folder with the
    version in its name, which an update replaces. The marketplace beside it keeps its name."""
    for _, cache, markets in _homes():
        for folder in (cache, markets):
            if folder in source.parents:
                target = markets / source.relative_to(folder).parts[0] / "bin" / "frugly"
                return target if target.is_file() else None
    return None


def _elsewhere(folders: list[Path]) -> bool:
    """Whether the terminal finds the command already, not counting what the assistant added."""
    return any((folder / "frugly").is_file() for folder in folders if not _in_a_plugin(folder.resolve()))


def link(dry_run: bool = False, source: Path = SOURCE) -> list[str]:
    """Add the command to the terminal. Gives lines for the user; none when there is nothing to do."""
    target = _target(source)
    folders = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if target is None or _elsewhere(folders):
        return []
    path = Path.home() / ".local" / "bin" / "frugly"
    by_hand = f"To use frugly in your own terminal, run: ln -s {target} {path}"
    if path.is_symlink() and not path.exists():
        if not _in_a_plugin(Path(os.readlink(path))):
            return [f"{path} is a broken link that frugly did not make, so it stays. {by_hand}"]
    elif path.exists():
        return [f"{path.parent} is not on your PATH, so your terminal does not find frugly."]
    if not dry_run:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)  # only a broken link of our own gets here
            path.symlink_to(target)
        except OSError as exc:
            return [f"The terminal command was not added ({exc.strerror}). {by_hand}"]
    lines = [f"{'would create' if dry_run else 'created'}: {path} -> {target}",
             "With it, frugly works in your own terminal too, not only in your assistant."]
    if path.parent not in folders:
        lines.append(f"{path.parent} is not on your PATH yet. Add it, then open a new terminal.")
    return lines
