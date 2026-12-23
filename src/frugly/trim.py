"""Trim noisy command output to what a reader needs: the faults.

A passing test run prints one line per package, and each line is sent to the model again on
every later call. This module drops those lines after the command has run.

It is a PostToolUse hook, so it never changes the command. The working directory, the exit
status and the permission check are those of the command Claude wrote. Claude Code lets a hook
replace the output of a SUCCESSFUL call only, so a failing run always reaches Claude whole.

The full output is saved to a file named in the last line, so nothing is lost.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import findings
from .config import Config, Profile, cache_dir
from .presets import START
from .shell import commands, is_piped, runnable

MARK = "[frugly trim:"
SAVED = re.compile(r"\bfrugly/(?:outputs/)?output-\w+\.txt")
TAIL = 20
KEEP_DAYS = 7

VERBOSE = re.compile(r"(?:^|\s)(?:-v+|-test\.v|--verbose|--?json)(?:=\S+)?(?:\s|$)|--reporter[=\s]")
# `-xvs` is -x -v -s, except in Go, where `-cover` is one flag.
BUNDLED_V = re.compile(r"(?:^|\s)-[a-zA-Z]{0,4}v[a-zA-Z]{0,4}(?:\s|$)")
FOLLOW = re.compile(r"(?:^|\s)(?:-f|--follow|--watch|watch)(?:\s|$)")
COMPOSE_FILE = re.compile(r"\bdocker\S*\s[^\n;&|]*?\slogs\b")  # `-f` before `logs` names a file
NEUTRAL = re.compile(r"(?:cd|export|set|source|sleep|true)\b|\.\s|[A-Za-z_]\w*=\S*$")  # prints nothing

# A whole file, a search or a diff. An explicit range (`sed -n 1,80p`) is already a choice.
READS = re.compile(START + r"(?:cat|grep|rg|find|ls|tree|git\s+(?:diff|show|log))\b", re.M)
RANGE = re.compile(r"\bsed\s+(?:-n|--quiet)\b|\b(?:head|tail)\b")

CARET = re.compile(r"^\s*\^+\s*$")
ISSUE = re.compile(r"^\S+:\d+(?::\d+)?: ")

# Wide on purpose: an extra routine line costs a few tokens, a missed fault costs an answer.
FAULT = re.compile(
    r"(?i)(?:error|exception)(?:s|ed)?\b"
    r"|\berr(?:s|ed)?\b|\bwarn(?:ing|ings|ed)?\b|\bfatal\b|\bpanic\w*|\bfail\w*|\btraceback\b"
    r"|\brefused\b|\breset by peer\b|\bbroken pipe\b|\btime(?:d\s*|-|\s)?outs?\b|\bdenied\b"
    r"|\bunauthori[sz]ed\b|\bforbidden\b|\bunhealthy\b|\bunavailable\b|\bunreachable\b"
    r"|\bkilled\b|\boom\w*|\bout of memory\b|\bcrash\w*|\babort\w*|\bdeadlock\w*|\bcorrupt\w*"
    r"|\bsegfault\b|\bsegmentation\b|\bSIG(?:KILL|SEGV|ABRT|TERM|BUS)\b"
    r"|\bexit(?:ed)?\s+(?:with\s+)?(?:code|status)[\s:=]+[1-9]"
    r"|\b(?:status|code|status_code)\W{1,3}5\d\d\b|\"\s5\d\d\s"
    r"|\b(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+\S+\s+(?:HTTP/\S+\s+)?5\d\d\b|\|\s*5\d\d\s*\|"
    r"|\bcrit(?:ical)?\b|\bsevere\b|\bemerg\w*|\[alert\]|\"level\":\s*[56]0\b"
    r"|\bcannot\b|\bcan't\b|\bcould(?: not|n't)\b|\bunable to\b|\bnot found\b|\bno such\b|\bno space\b"
    r"|\brejected\b|\brejection\b|\bunhandled\w*|\buncaught\b|\balready exists\b|\bviolates\b"
    r"|(?-i:\bE(?:CONN[A-Z]+|HOST[A-Z]+|ADDR[A-Z]+|AI_[A-Z]+|NOTFOUND|TIMEDOUT|NOSPC|NOENT|NOMEM|ACCES|PERM"
    r"|PIPE|MFILE|NFILE|EXIST|ISDIR|NOTDIR|INVAL|BUSY|ROFS|PROTO)\b)"
)
ANSI = re.compile(r"\x1b\[[0-9;]*m")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:?\d\d)\s")  # from `docker logs -t`
# A line without indentation that still belongs to the fault above it.
BELONGS = re.compile(
    r"goroutine \d+ |created by |\[signal |[\w./*()\[\]{}<>$-]+\(.*\)$|Caused by|During handling"
    r"|\.\.\. \d+ more|at |.{0,80}\b(?:DETAIL|HINT|CONTEXT|STATEMENT|QUERY):\s")
STACK = 60  # lines after a fault


def _drop(profile: Profile, lines: list[str]) -> list[str]:
    return [line for line in lines if not any(p.search(line) for p in profile.drop)]


def _caret(lines: list[str]) -> list[str]:
    """Drop a caret line and the source line above it, but never the finding itself."""
    kept: list[str] = []
    for line in lines:
        if CARET.match(line) and kept and not ISSUE.match(kept[-1]):
            kept.pop()
            continue
        kept.append(line)
    return kept


def _message(line: str) -> tuple[str, str]:
    """(service, the line without its `service-1  | ` prefix and time), so its indentation shows."""
    service, line = "", ANSI.sub("", line)
    head, bar, rest = line.partition("|")
    if bar and len(head) < 100 and re.fullmatch(r"[\w.-]+\s*", head):
        service, line = head.strip(), rest[1:] if rest.startswith(" ") else rest
    stamp = STAMP.match(line)
    return service, line[stamp.end():] if stamp else line


def _logs(lines: list[str]) -> list[str]:
    """Keep fault lines, the stack trace under them, and the tail."""
    kept: list[str] = []
    left: dict[str, int] = {}  # by service: how many more lines can belong to its latest fault
    trace: set[str] = set()  # services in a Python traceback, whose last line has no indentation
    tail_from = len(lines) - TAIL
    for i, line in enumerate(lines):
        service, text = _message(line)
        indented = text[:1] in (" ", "\t")
        if FAULT.search(text):
            left[service] = STACK
            if text.startswith("Traceback "):
                trace.add(service)
        elif left.get(service) and (
                not text.strip() or indented or BELONGS.match(text[:2000]) or service in trace):
            left[service] -= 1
            if text.strip() and not indented:
                trace.discard(service)
        else:
            left[service] = 0
        if left[service] or i >= tail_from:
            kept.append(line)
    return kept


def profile_for(command: str, config: Config) -> Profile | None:
    if not config["trim"]["enabled"] or "NO_TRIM=1" in command or is_piped(command):
        return None
    run, lines = runnable(command), commands(command)
    if FOLLOW.search(COMPOSE_FILE.sub("logs", run)):
        return None
    for profile in config.profiles:
        if not profile.fits(lines, run):
            continue
        if profile.kind == "logs":
            # It keeps faults and the tail only, so the logs must be all there is in the output.
            printing = [line for line in lines.splitlines() if not NEUTRAL.match(line)]
            return profile if len(printing) == 1 else None
        if VERBOSE.search(run) or (not re.search(r"^go\b|^golangci", lines, re.M) and BUNDLED_V.search(run)):
            return None
        return profile
    return None


def filter_text(profile: Profile, text: str) -> tuple[str, int]:
    """Return the trimmed text and the number of lines dropped."""
    lines = text.splitlines()
    if profile.kind == "caret":
        kept = _caret(lines)
    elif profile.kind == "logs":
        kept = _logs(lines)
    else:
        kept = _drop(profile, lines)
    return "\n".join(kept), len(lines) - len(kept)


def save_full(text: str, scratchpad: str | None = None) -> str:
    """Save the untrimmed output, readable by this user only, and remove old files.

    The session's scratchpad comes first: Claude can read it without a permission prompt."""
    import tempfile  # only when there is something to save

    now = time.time()
    try:
        if scratchpad and os.path.isdir(scratchpad):
            folder = Path(scratchpad) / "frugly"
            folder.mkdir(mode=0o700, exist_ok=True)
        else:
            folder = cache_dir("outputs")
        for old in folder.glob("output-*.txt"):
            if now - old.stat().st_mtime > KEEP_DAYS * 86400:
                old.unlink()
        fd, path = tempfile.mkstemp(prefix="output-", suffix=".txt", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path
    except OSError:
        return ""


def trim(command: str, text: str, config: Config, scratchpad: str | None = None) -> str | None:
    """The trimmed output with its footer, or None when there is nothing to change."""
    profile = profile_for(command, config)
    if profile is None or not text:
        return None
    kept, dropped = filter_text(profile, text)
    if not dropped:
        return None
    if not kept.strip() and re.match(r"(?:\?\s+\S+\s+\[no test files\]\s*)+\Z", text):
        return None  # nothing was tested: that is the result
    where = "run again with NO_TRIM=1 to see all"
    if config["trim"]["save_full_output"]:
        path = save_full(text, scratchpad)
        if path:
            where = f"full output: {path}"
        elif profile.kind == "logs":
            return None  # logs drop lines nobody has checked: never without a copy
    result = f"{kept}\n" if kept else ""
    # Only a successful call gets here. Say so: the hidden lines may be all there was.
    result += f"{MARK} exit status 0, {dropped} routine line(s) of {profile.name} hidden; {where}]"
    if len(result) >= len(text):
        return None
    name = "an own profile" if profile.own else profile.name  # a project's own name can say what it is
    findings.add(config, "trim", f"{name}: {dropped} lines hidden, {len(text)} to {len(result)} characters")
    return result


def limit(command: str, text: str, config: Config, scratchpad: str | None = None) -> str | None:
    """Cut the middle out of a long file read or search. None when nothing is cut.

    Off by default: the agent asked for this text, and reading it again costs a model call."""
    cap = config["limit"]["max_chars"]
    if not cap or len(text) <= cap or "NO_TRIM=1" in command:
        return None
    if not READS.search(commands(command)) or RANGE.search(command):
        return None
    head = text.rfind("\n", 0, cap * 2 // 3) + 1
    tail = text.find("\n", len(text) - cap // 3) + 1
    if not head or not tail:
        return None  # one very long line: no clean place to cut
    path = save_full(text, scratchpad)
    if not path:
        return None  # never cut without a copy
    first = text.count("\n", 0, head) + 1
    last = text.count("\n", 0, tail)
    findings.add(config, "trim", f"long read: {last - first + 1} lines hidden, of {len(text)} characters")
    return (f"{text[:head]}[frugly limit: output lines {first}-{last} hidden; full output: {path}. "
            f"Read the range you need there.]\n{text[tail:]}")


def hook(event: dict, config: Config) -> dict | None:
    if event.get("tool_name") != "Bash" or event.get("hook_event_name") != "PostToolUse":
        return None
    command = (event.get("tool_input") or {}).get("command")
    response = event.get("tool_response")
    if not isinstance(command, str) or not isinstance(response, dict):
        return None
    stdout = response.get("stdout")
    # Images, interrupted and background runs, and output Claude Code already moved to a file.
    if not isinstance(stdout, str) or any(
        response.get(k) for k in ("isImage", "interrupted", "backgroundTaskId", "persistedOutputPath")
    ):
        return None
    # Both say that a trim may have hidden something that was needed.
    if "NO_TRIM=1" in command:
        findings.add(config, "trim", "the full output was asked for, with NO_TRIM=1")
    elif SAVED.search(command):
        findings.add(config, "trim", "a saved full output was opened in the shell")
    pad = event.get("scratchpad_dir")
    trimmed = trim(command, stdout, config, pad) or limit(command, stdout, config, pad)
    from . import gate
    advice = gate.stage(event, config, command, stdout) or {}
    result = {k: v for k, v in advice.items() if k == "systemMessage"}  # the one field outside of the inner part
    inner = {k: v for k, v in advice.items() if k not in result}
    if trimmed is not None:
        inner["updatedToolOutput"] = dict(response, stdout=trimmed)
    if inner:
        result["hookSpecificOutput"] = {"hookEventName": "PostToolUse", **inner}
    return result or None
