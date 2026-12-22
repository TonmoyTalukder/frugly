"""The command in the user's own terminal, when frugly is a Claude Code plugin.

Claude Code puts the command of a plugin on the PATH of its own sessions only, and a plugin cannot run
anything when it is installed. So `init` adds a link in `~/.local/bin`, and says so.
"""
from __future__ import annotations

import os
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "bin" / "frugly"


def _plugins() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").resolve() / "plugins"


def _target(source: Path) -> Path | None:
    """The file to link to, or None when this is not a plugin. The copy that runs is in a folder with the
    version in its name, which an update replaces. The marketplace beside it keeps its name."""
    try:
        parts = source.relative_to(_plugins()).parts
    except ValueError:
        return None
    if parts[0] == "cache" and len(parts) > 2:
        source = _plugins() / "marketplaces" / parts[1] / "bin" / "frugly"
    return source if source.is_file() else None


def _elsewhere(folders: list[Path]) -> bool:
    """Whether the terminal finds the command already, not counting what Claude Code added."""
    return any((folder / "frugly").is_file() for folder in folders
               if _plugins() not in (folder, *folder.resolve().parents))


def link(dry_run: bool = False, source: Path = SOURCE) -> list[str]:
    """Add the command to the terminal. Gives lines for the user; none when there is nothing to do."""
    target = _target(source)
    folders = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if target is None or _elsewhere(folders):
        return []
    path = Path.home() / ".local" / "bin" / "frugly"
    by_hand = f"To use frugly in your own terminal, run: ln -s {target} {path}"
    if path.is_symlink() and not path.exists():
        if _plugins() not in Path(os.readlink(path)).parents:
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
             "With it, frugly works in your own terminal too, not only in Claude Code."]
    if path.parent not in folders:
        lines.append(f"{path.parent} is not on your PATH yet. Add it, then open a new terminal.")
    return lines
