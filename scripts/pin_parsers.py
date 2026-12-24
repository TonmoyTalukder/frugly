#!/usr/bin/env python3
"""Write the list of parsers that `frugly graph --parser` fetches: exact files on PyPI with their checksums.

    python3 scripts/pin_parsers.py
"""
import json
import urllib.request
from pathlib import Path

VERSIONS = {
    "tree-sitter": "0.25.2",  # the last version for Python 3.10
    "tree-sitter-python": "0.25.0", "tree-sitter-javascript": "0.25.0", "tree-sitter-typescript": "0.23.2",
    "tree-sitter-go": "0.25.0", "tree-sitter-rust": "0.24.2", "tree-sitter-java": "0.23.5",
    "tree-sitter-c": "0.24.2", "tree-sitter-cpp": "0.23.4", "tree-sitter-ruby": "0.23.1",
    "tree-sitter-c-sharp": "0.25.0", "tree-sitter-php": "0.25.2", "tree-sitter-kotlin": "1.1.0",
    "tree-sitter-scala": "0.26.15", "tree-sitter-swift": "0.7.4", "tree-sitter-bash": "0.25.1",
}
TARGET = Path(__file__).resolve().parents[1] / "src/frugly/templates/parsers.json"


def main() -> None:
    packages = {}
    for name, version in VERSIONS.items():
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as answer:
            files = json.load(answer)["urls"]
        packages[name] = {"version": version, "files": [
            [f["url"], f["size"], f["digests"]["sha256"]] for f in sorted(files, key=lambda f: f["filename"])
            if f["filename"].endswith(".whl")]}
    TARGET.write_text(json.dumps(packages, indent=1) + "\n", encoding="utf-8")
    print(f"{TARGET.name}: {len(packages)} packages, {sum(len(p['files']) for p in packages.values())} files")


if __name__ == "__main__":
    main()
