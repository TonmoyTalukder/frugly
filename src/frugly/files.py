"""Write files safely: atomic, with a backup of anything this tool did not create."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
from pathlib import Path


class FileError(Exception):
    """A file cannot be changed safely."""


def write_atomic(path: Path, text: str) -> None:
    path = path.resolve()  # write through a symlink, never replace it
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        if path.exists():
            shutil.copymode(path, temp)
        else:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(temp, 0o666 & ~umask)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def read_json_object(path: Path) -> dict:
    """Refuse a file that is not a JSON object: rewriting it would lose the user's text."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise FileError(f"{path} is not valid JSON ({exc}). Nothing was changed; fix it first.") from exc
    if not isinstance(data, dict):
        raise FileError(f"{path} must hold a JSON object. Nothing was changed.")
    return data


def read_text(path: Path) -> str:
    """The text with plain newlines, or a FileError that names the file."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise FileError(f"{path} is not UTF-8 text. Nothing was changed; save it as UTF-8 first.") from exc
    except OSError as exc:
        raise FileError(f"cannot read {path}: {exc.strerror}. Nothing was changed.") from exc


def _backup(path: Path, old: bytes) -> str:
    """Copy the file beside itself. An earlier backup stays: it can be the only copy of the original."""
    number = 0
    while True:
        copy = path.with_name(f"{path.name}{f'.{number}' if number else ''}.bak")
        if not copy.exists():
            shutil.copy2(path, copy)
            return copy.name
        if copy.read_bytes() == old:
            return copy.name
        number += 1


def _in_format_of(old: bytes, text: str) -> str:
    """The text with the line endings and the byte order mark that the file has."""
    if b"\r\n" in old:
        text = text.replace("\n", "\r\n")
    if old.startswith(b"\xef\xbb\xbf") and not text.startswith("\ufeff"):
        text = "\ufeff" + text
    return text


def apply(writes: list[tuple[Path, str | None]], dry_run: bool = False, exact: bool = False,
          own: frozenset[Path] | set[Path] = frozenset()) -> list[tuple[str, Path, str]]:
    """Write every text that differs, and delete the files whose text is None: all of them or none.

    Gives (what was done, path, name of the backup). A file in `own` was written by this tool and gets no
    backup. `exact` writes the text as it is, instead of in the format of the old file. Two paths that
    lead to the same file count once: the first one wins."""
    todo, seen = [], set()
    try:
        for path, text in writes:
            real = path.resolve()
            if real in seen:
                continue
            seen.add(real)
            old = path.read_bytes() if path.exists() else None
            if text is None:
                if old is not None:
                    todo.append(("remove", path, old, None))
                continue
            if old is not None and not exact:
                text = _in_format_of(old, text)
            if old is None or old != text.encode("utf-8"):
                todo.append(("create" if old is None else "update", path, old, text))
        if dry_run:
            return [(f"would {verb}", path, "") for verb, path, _, _ in todo]
        backups = {path: _backup(path, old) for verb, path, old, _ in todo
                   if verb == "update" and path not in own}
    except OSError as exc:
        raise FileError(f"cannot change {exc.filename}: {exc.strerror}. Nothing was changed.") from exc
    finished: list[tuple[Path, bytes | None]] = []
    try:
        for _, path, old, text in todo:
            if text is None:
                path.unlink()
            else:
                write_atomic(path, text)
            finished.append((path, old))
    except OSError as exc:
        for path, old in reversed(finished):
            with contextlib.suppress(OSError):
                if old is None:
                    path.unlink()
                else:
                    path.write_bytes(old)
        raise FileError(f"cannot change {path}: {exc.strerror}. Every file is as it was.") from exc
    return [(f"{verb}d", path, backups.get(path, "")) for verb, path, _, _ in todo]


def describe(done: list[tuple[str, Path, str]]) -> list[str]:
    return [f"{verb}: {path}" + (f" (previous version: {backup})" if backup else "")
            for verb, path, backup in done]


def remove_empty(folder: Path, root: Path) -> None:
    """Remove the folder and its parents below `root` while they are empty. A link stays."""
    while folder != root and root in folder.parents and not folder.is_symlink() and folder.is_dir() \
            and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent
