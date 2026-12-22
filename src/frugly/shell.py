"""Read a shell command well enough to tell a run from a mention."""
from __future__ import annotations

import re

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2\b", re.S)
# In one pass, because a quote in a comment is no quote, and a `#` in a quote is no comment.
TOKEN = re.compile(r"\\.|(?<![^\s;&|(])#[^\n]*|'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)
# Quoted text after one of these is itself a command.
SHELL_C = re.compile(r"(?:\b(?:ba|z|da)?sh\s+(?:-\w+\s+){0,4}-\w*c|\bflock\b[^\n;|]*\s-c)\s+\Z")
WORD = re.compile(r"[\w./@:+=$~{}-]+")

REDIRECT = re.compile(r"&>{1,2}\s*[^\s;&|()]+|\d*>{1,2}\s*&?\s*[^\s;&|()]+|\d*<{1,3}\s*[^\s;&|()]+")
SPLIT = re.compile(r"[;&|()\n`]+|(?<!\S)[{}](?!\S)")
_PARTS = re.compile(f"({SPLIT.pattern})")
_TOOLS = r"(?:vitest|jest|mocha|ava|tsc|vue-tsc|eslint|biome|next|vite|playwright|cypress|turbo|nx)\b"


def _options(with_value: str) -> str:
    """Options before the command that a wrapper starts. The limit keeps the search short."""
    return rf"(?:\s+(?:{with_value})\s+\S+|\s+-\S+){{0,8}}"


# What can stand before the command that really runs: `CI=1 timeout 60 npx jest` runs jest.
PREFIX = re.compile("|".join((
    r"[A-Za-z_]\w*=\S*\s+",
    r"(?:if|then|else|elif|do|while|until|!|exec|nohup|setsid|builtin|time(?:\s+-p)?)\s+",
    r"command\s+(?!-)",
    r"env" + _options(r"-[uC]") + r"\s+",
    r"sudo" + _options(r"-[ugpC]") + r"\s+",
    r"timeout" + _options(r"-[ks]") + r"\s+\S+\s+",
    r"(?:nice|ionice|stdbuf|xargs)" + _options(r"-[ncpPILd]") + r"\s+",
    r"taskset(?:\s+-\S+){0,4}\s+\S+\s+",
    r"flock" + _options(r"-[wE]") + r"\s+\S+\s+",
    r"(?:npx|bunx|pnpx)" + _options(r"-p|--package") + r"\s+",
    r"(?:npm|pnpm|yarn|bun)\s+(?:exec|dlx|x)\s+(?:--\s+)?",
    r"(?:pnpm|yarn|bun)\s+(?=" + _TOOLS + ")",
    r"(?:uv|poetry|pdm|pipenv|hatch|rye|pixi)\s+run"
    + _options(r"--(?:with|group|extra|python|project|directory|package)|-[pe]") + r"\s+",
    r"bundle\s+exec\s+",
    r"(?:docker|podman)(?:-compose|\s+compose" + _options(r"-[fp]|--(?:file|project-name|profile|env-file)")
    + r")?\s+(?:exec|run)"
    + _options(r"-[euwvp]|--(?:env|user|workdir|volume|name|network|entrypoint|mount|index|env-file"
               r"|publish|platform)") + r"\s+\S+\s+",
    r"ssh" + _options(r"-[ipoFlJ]") + r"\s+\S+\s+",
    r"(?:kubectl|doppler|op|infisical|dotenv|mise|nix|devbox)\s[^\n]*?\s(?:--|-c|--command)\s+",
    r"[^\s=]*/(?=[\w.-])",  # the folder of a program: .venv/bin/pytest
)))


def runnable(command: str) -> str:
    """The command without heredoc bodies, comments and quoted text.

    `git commit -m "make go test pass"` only MENTIONS go test. The quoted text stays when a
    shell runs it, as in `sh -c "go test ./..."`, and when it is one word, such as a path."""
    def token(match: re.Match) -> str:
        text = match.group()
        if text[0] == "\\":
            return text
        if text[0] == "#":
            return ""
        inner = text[1:-1]
        if SHELL_C.search(match.string[max(0, match.start() - 200):match.start()]):
            return "\n" + runnable(inner.replace('\\"', '"') if text[0] == '"' else inner) + "\n"
        if inner.endswith("/frugly"):  # a path to this tool, perhaps with a space in it
            return re.sub(r"\s", "_", inner)
        return inner if WORD.fullmatch(inner) else '""'

    return TOKEN.sub(token, HEREDOC.sub(r"<<heredoc\3", command))


def commands(command: str) -> str:
    """Each simple command on its own line, starting with the program that runs.

    `cd api && CI=1 .venv/bin/pytest -q > out.txt` gives `cd api` and `pytest -q`. A pattern that
    starts with `^` then finds a run of pytest, but not `cat pytest.ini`."""
    text = REDIRECT.sub(" ", runnable(command).replace("\\\n", " "))
    lines = []
    for part in SPLIT.split(text):
        part = part.strip()
        for _ in range(12):
            prefix = PREFIX.match(part)
            if not prefix:
                break
            part = part[prefix.end():]
        if part:
            lines.append(part)
    return "\n".join(lines)


def is_piped(command: str) -> bool:
    """True when output goes through a real pipe. `||` and a quoted `|` are not pipes."""
    return "|" in runnable(command).replace("||", "")


def hides_status(command: str, is_run) -> bool:
    """True when the exit status can be that of something after the run, as in `go test | tail` or
    `go test; echo done`. `is_run` tells whether a part of the command is the run."""
    text = REDIRECT.sub(" ", runnable(command).replace("\\\n", " "))
    parts, pipes_count = _PARTS.split(text), "pipefail" not in text
    runs = [i for i in range(0, len(parts), 2) if parts[i].strip() and is_run(parts[i])]
    if not runs:
        return is_piped(command)
    between = ""
    for i in range(runs[-1] + 1, len(parts)):
        if i % 2:
            between += parts[i].replace("&&", "")
        elif parts[i].strip() and parts[i].strip() not in ("fi", "done", "esac"):
            if not pipes_count:
                between = re.sub(r"(?<!\|)\|&?(?!\|)", "", between)
            if re.search(r"[;|&\n]", between):
                return True
    return False
