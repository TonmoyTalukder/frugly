"""Decide when Claude Code may compact the conversation on its own, and the idle rule.

Automatic compaction is postponed in two cases:

  * debugging: the latest test, build or lint run in this session failed. A run whose result
    cannot be read, such as an unknown tool behind a pipe, does not change what is known;
  * almost done: Claude ran `frugly hold "<step>"`.

A subagent always compacts at once.

It must never be postponed so long that a request no longer fits. Three rules ensure that:

  1. never at or above the ceiling, nor above 92% of the model's context window;
  2. the size counts the latest answer and the output that came after it; an unknown
     window counts as 200k until the session has held more than that;
  3. never twice for the same model call. When a request fails because the context is full,
     Claude Code asks to compact again with no new call in between, and that request passes.

Every failure to read or write state lets compaction run.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import time
from collections.abc import Callable
from pathlib import Path

from . import builtin, findings, transcript
from .config import Config, cache_dir
from .shell import commands, hides_status, runnable

SMALL_WINDOW = 200_000
LARGE_WINDOW = 1_000_000
WINDOW_SHARE = 0.92

HOLD = re.compile(r"\bfrugly[\"']?\s+(?:hold|release)\b")
HOLD_SET = "frugly: hold set"
HOLD_RELEASED = "frugly: hold released"
EXIT = re.compile(r"^Exit code (\d+)\s*")
NOTHING = "(Bash completed with no output)"
# Notes that Claude Code adds to the output, and the echo of the script that npm prints first.
NOTES = re.compile(
    r"^(?:Shell cwd was reset to |Session cwd remains |\[This command modified |> ).*\n?", re.M)
COLOUR = re.compile(r"\x1b\[[0-9;]*m")
CHARS_PER_TOKEN = 3  # low on purpose, so an estimate is rather too large
AUTOMATED = ("<cross-session-message", "<task-notification", "<scheduled-task",
             "[Cross-session", "<system-reminder")

SUMMARY_INSTRUCTIONS = """\
Keep: the user's goals and exact requirements; the task and its branch; decisions with their \
reasons; files created or changed and what changed in each; the current plan step and the next \
action; the last failing command and its error output, word for word; open questions.
Drop: contents of files already read (keep paths and key facts), passing test output, \
abandoned attempts."""


# --- per-session state ----------------------------------------------------------------

def _state_file(session: str, folder: Path | None = None) -> Path:
    name = re.sub(r"[^A-Za-z0-9_-]", "_", session or "unknown")[:100]
    return (folder or cache_dir("sessions")) / f"{name}.json"


def load_state(session: str, folder: Path | None = None) -> dict:
    try:
        state = json.loads(_state_file(session, folder).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(session: str, state: dict, folder: Path | None = None) -> bool:
    try:
        path = _state_file(session, folder)
        spare = path.with_name(f"{path.name}.{os.getpid()}")
        spare.write_text(json.dumps(state), encoding="utf-8")
        os.replace(spare, path)  # another hook can read it at the same moment
    except OSError:
        return False
    for old in path.parent.glob("*.json*"):
        try:
            if time.time() - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:  # another hook was faster
            pass
    return True


@contextlib.contextmanager
def locked(file: Callable[[], Path]):
    """One process at a time for a file that is read, changed and written again. Hooks of one session can run at the
    same moment, and without this the last one would undo what the others wrote. A hook must not hang or fail here:
    after two seconds, or where this lock does not exist, it goes on without."""
    lock = None
    with contextlib.suppress(ImportError, OSError):
        import fcntl
        lock = open(f"{file()}.lock", "a")
        os.utime(lock.fileno())  # `save_state` deletes what nobody used for a week
        for _ in range(200):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.01)
    try:
        yield
    finally:
        if lock:
            lock.close()  # this ends the lock, and so does the end of the process


def lock_state(session: str, folder: Path | None = None):
    """For a hook that reads the state, decides, and saves all of it."""
    return locked(lambda: _state_file(session, folder))


def update_state(session: str, folder: Path | None = None, drop: tuple[str, ...] = (), **new) -> bool:
    """Change these keys only, in the state as it is now. Another hook can have changed the others."""
    with lock_state(session, folder):
        state = {key: value for key, value in load_state(session, folder).items() if key not in drop}
        return save_state(session, {**state, **new}, folder)


def window_in(event: dict) -> int | None:
    """The model's context window, when this Claude Code version sends it to hooks."""
    size = (event.get("context_window") or {}).get("context_window_size")
    return size if isinstance(size, int) and size > 0 else None


def remember_window(event: dict, folder: Path | None = None) -> None:
    """Tool hooks receive the window; PreCompact may not. Keep it for the gate."""
    size, session = window_in(event), str(event.get("session_id") or "")
    if size and session and not event.get("agent_id"):  # a subagent can use another model
        if load_state(session, folder).get("window") != size:
            update_state(session, folder, window=size)


# --- the gate ---------------------------------------------------------------------------

def verdict(command: str, body: str, error: bool, config: Config, hidden: bool = False) -> bool | None:
    """Whether a check failed. None when the result does not tell: then the last known result stays.

    `hidden` says that nobody recorded the exit status."""
    if "moved to the background" in body or "running in background" in body:
        return None  # not a result yet
    code = EXIT.match(body)
    if error and not code:
        return None  # refused, or stopped before it ran
    output = NOTES.sub("", COLOUR.sub("", body[code.end():] if code else body))
    hidden = hidden or hides_status(command, config.is_check)
    if code and code.group(1) != "0":
        # `check | grep FAIL` without a match has status 1 and prints nothing.
        return None if hidden and not output.strip() else True
    if not hidden:
        return False  # the status is that of the check: its output cannot say otherwise
    if any(p.search(output) for p in config.failures):
        return True
    if not output.strip() or output.strip() == NOTHING:
        return False
    if any(p.search(output) for p in config.passes) or config.knows_format(command):
        return False
    if any(p.search(output) for p in config.likely_failures):
        return True
    return False if any(p.search(output) for p in config.likely_passes) else None


def analyse(entries: list[dict], config: Config) -> dict:
    """Walk the main thread once: context size, the latest checked result, the hold."""
    commands: dict[str, str] = {}
    is_check: dict[str, bool] = {}
    added = 0  # characters since the latest model call
    failure: tuple[str, str] | None = None
    calls: set[str] = set()
    context = largest = 0
    last_call = ""
    failed, checked_at = False, 0
    hold, hold_at = None, 0
    for entry in entries:
        msg = entry.get("message")
        if not isinstance(msg, dict):
            continue
        usage = transcript.usage_of(entry)
        if usage:
            last_call = msg.get("id") or entry.get("uuid") or ""
            calls.add(last_call)
            context = transcript.context_size(usage)
            largest = max(largest, context)
            context += usage.get("output_tokens") or 0
            added = 0
        content = msg.get("content")
        if entry.get("type") == "user" and isinstance(content, str):
            added += len(content)
        for part in content if isinstance(content, list) else ():
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use" and part.get("name") == "Bash":
                command = (part.get("input") or {}).get("command")
                commands[part.get("id", "")] = command if isinstance(command, str) else ""
            elif part.get("type") == "tool_result":
                command = commands.get(part.get("tool_use_id", ""), "")
                body = transcript.text_of(part.get("content"))
                added += len(body)
                if "frugly" in command and HOLD.search(runnable(command)):
                    # A hold counts only when the command RAN and confirmed it.
                    if HOLD_RELEASED in body:
                        hold = None
                    elif HOLD_SET in body and not part.get("is_error"):
                        reason = re.search(r"hold set \((.*?)\)\.", body, re.S)
                        hold, hold_at = (reason.group(1) if reason else "almost done"), len(calls)
                if command not in is_check:
                    is_check[command] = config.is_check(command)
                if not is_check[command]:
                    continue
                result = verdict(command, body, bool(part.get("is_error")), config,
                                 bool(part.get("status_unknown")))
                if result is not None:
                    failed, checked_at = result, len(calls)
                    failure = (command, body) if result else None
    limits = config["compact"]
    return {
        "context": context + added // CHARS_PER_TOKEN,
        "largest": largest,
        "last_call": last_call,
        "debugging": failed and len(calls) - checked_at <= limits["debug_calls"],
        "failure": failure if len(calls) - checked_at <= limits["debug_calls"] else None,
        "hold": hold if hold and len(calls) - hold_at <= limits["hold_calls"] else None,
    }


def ceiling(config: Config, window: int | None, largest: int) -> int:
    """The context size from which compaction is never postponed."""
    if window is None or window < largest:
        window = LARGE_WINDOW if largest > SMALL_WINDOW else SMALL_WINDOW
    return min(config["compact"]["ceiling"], int(window * WINDOW_SHARE))


def _evidence(failure: tuple[str, str] | None, config: Config) -> str:
    """How the gate knows of the failure, in words that are safe to share."""
    if not failure:
        return "a check failed"
    command, body = failure
    code = EXIT.match(body)
    seen = "exit status" if code and code.group(1) != "0" else "output"
    return f"a check failed, seen in its {seen}, {'known' if config.knows_format(command) else 'other'} tool"


def gate(event: dict, config: Config, folder: Path | None = None, now: float | None = None) -> str | None:
    """The reason to postpone this compaction, or None to let it run."""
    if event.get("trigger") != "auto":
        return None  # the user's own /compact always runs
    if transcript.is_codex(event.get("transcript_path")):
        return None  # Codex ends the whole turn when a hook stops the compaction
    if event.get("agent_id"):
        # The event names the transcript of the main thread, so its size and its checks say nothing about the
        # subagent. Waiting on them could fill the subagent's context.
        findings.add(config, "gate", "compaction ran in a subagent: it never waits there")
        return None
    try:
        state = analyse(transcript.read(event["transcript_path"]), config)
    except (OSError, KeyError, TypeError):
        return None
    now = time.time() if now is None else now
    session = str(event.get("session_id") or "")
    memory = load_state(session, folder)
    limit = ceiling(config, window_in(event) or memory.get("window"), state["largest"])
    since = memory.get("waiting_since")
    why = ""  # why it runs, for the findings file
    if state["debugging"]:
        reason = "the latest test, build or lint run in this session failed"
    elif state["hold"]:
        reason = f"hold: {state['hold']}"
    else:
        reason, why = "", "no check is failing"
    if reason:
        if state["context"] >= limit:
            why = "it reached the limit"
        elif not state["last_call"]:
            why = "there was no model call yet"
        elif memory.get("blocked_call") == state["last_call"]:
            why = "it was asked twice for one model call"
        elif not update_state(session, folder, blocked_call=state["last_call"], waiting_since=since or now):
            why = "the state could not be saved"  # without the record, rule 3 cannot hold
    size = findings.size(state["context"])
    if why:
        waited = ""
        if since:
            waited = f" after it waited {max(0, int((now - since) // 60))} min"
            update_state(session, folder, drop=("waiting_since",))
        findings.add(config, "gate", f"compaction ran at {size}{waited}: {why}")
        return None
    cause = _evidence(state["failure"], config) if state["debugging"] else "a hold"
    findings.add(config, "gate", f"compaction postponed at {size}: {cause}")
    return f"frugly: compaction postponed; {reason}. It runs by {limit // 1000}k tokens at the latest."


# --- the end of a stage ------------------------------------------------------------------

COMMIT = re.compile(r"^git\b(?:\s+-[cC]\s+\S+)*\s+commit\b", re.M)
STAGE_AGAIN = 50_000  # tokens that the context grows before the advice comes again


def stage(event: dict, config: Config, command: str, output: str, folder: Path | None = None) -> dict | None:
    """After a commit or a passing check in a large session: advice for the user, as the fields of a hook's answer.

    The agent passes it on when the rules in CLAUDE.md announce it. Without them, one agent in four took the note for
    text that somebody had slipped in. Then the user gets the message without the agent, and only after a commit.

    A new session starts smaller than a compacted one, and compacting pays only above about 200k tokens. Whether the
    stage is over, and whether the next one is a new task, only the agent and the user know."""
    least = config["compact"]["stage"]
    if not least or event.get("agent_id"):
        return None
    done = "commit" if COMMIT.search(commands(command)) and "--dry-run" not in command else \
        "check" if config.is_check(command) and verdict(command, output, False, config) is False else ""
    if not done:
        return None
    path = event.get("transcript_path")
    context = transcript.latest_context(path)
    if context < least:
        return None
    session = str(event.get("session_id") or "")
    memory = load_state(session, folder)
    told, at = memory.get("stage") or ("", 0)
    if at <= context < at + STAGE_AGAIN and (told == done or told == "commit"):
        return None
    try:
        state = analyse(transcript.read(path), config)
    except (OSError, TypeError):
        return None
    if state["hold"] or (done == "commit" and state["debugging"]):
        return None
    announced = _announced(config.root)
    if not (announced or done == "commit") or not update_state(session, folder, stage=[done, context]):
        return None
    findings.add(config, "stage", f"advice at {findings.size(context)}, after a {done}")
    news = (f"frugly: this session holds {context // 1000}k tokens, and "
            f"{'the work is committed' if done == 'commit' else 'the check passes'}.")
    if not announced:
        return {"systemMessage": f"{news} If this stage is done: run /compact before more of the same task, or start a "
                                 "new session for a new task."}
    return {"additionalContext":
            f"{news} The user installed frugly to keep sessions small, and wants to know this when a stage is done. "
            "What helps them, as the last line of your final answer: before more of the same task, run /compact; for a "
            "new task, start a new session."}


def _announced(root: Path) -> bool:
    from .rules import STAGE_RULE
    try:
        return any(STAGE_RULE in (root / name).read_text(encoding="utf-8", errors="replace")
                   for name in ("CLAUDE.md", ".claude/CLAUDE.md") if (root / name).is_file())
    except OSError:
        return False


# --- the idle rule ------------------------------------------------------------------------

def _left_to_claude_code(entries: list[dict], last: dict, context: int, lifetime: int | None, config: Config,
                         window: int | None) -> bool:
    """Whether Claude Code compacts this session with the next message, and the gate lets it."""
    if not builtin.compacts_idle(last, context, lifetime, config.root):
        return False
    state = analyse(entries, config)
    waits = state["debugging"] or state["hold"]
    return not waits or state["context"] >= ceiling(config, window, state["largest"])


def idle(event: dict, config: Config, now: float | None = None,
         folder: Path | None = None, awake: float | None = None) -> dict | None:
    """After the prompt cache expired on a large context, hold one prompt and suggest /compact. Not when
    Claude Code compacts the session by itself."""
    rule = config["idle"]
    if not rule["enabled"]:
        return None
    now = time.time() if now is None else now
    awake = builtin.clock() if awake is None else awake
    session = str(event.get("session_id") or "")
    state = load_state(session, folder)
    mark = state.get("clocks")  # at the message before this one
    if session:
        update_state(session, folder, clocks=[now, awake])
    prompt = str(event.get("prompt") or "")
    if prompt.lstrip().startswith("/") or any(m in prompt for m in AUTOMATED):
        return None
    when, context, compacted, lifetime, last = None, 0, False, None, {}
    try:
        entries = transcript.read(event["transcript_path"])
        for entry in entries:
            if entry.get("isCompactSummary") or entry.get("subtype") == "compact_boundary":
                compacted = True
                continue
            usage = transcript.usage_of(entry)
            if usage:
                when = transcript.timestamp(entry.get("timestamp")) or when
                context, compacted, last = transcript.context_size(usage), False, entry
                lifetime = transcript.cache_seconds(usage) or lifetime
        if transcript.is_unattended(event["transcript_path"]):
            return None
        if not lifetime and transcript.is_codex(event["transcript_path"]):
            from .codex import CACHE_SECONDS as lifetime
    except (OSError, KeyError, TypeError):
        return None
    seconds = rule["seconds"] or lifetime or 3600
    if when is None or compacted or context < rule["min_context"] or now - when <= seconds:
        return None
    if now - state.get("idle_held", 0) <= rule["resend_seconds"]:
        findings.add(config, "idle", f"sent again without /compact, at {findings.size(context)}")
        return None  # sent again: the user chose to continue
    if builtin.stayed_awake(mark, now, awake) and _left_to_claude_code(
            entries, last, context, lifetime, config, window_in(event) or state.get("window")):
        findings.add(config, "idle", f"left to Claude Code, at {findings.size(context)}")
        return None
    if not update_state(session, folder, idle_held=now):
        return None
    minutes = int((now - when) // 60)
    findings.add(config, "idle", f"a message was held at {findings.size(context)}, after {minutes} min")
    span = f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
    return {
        "decision": "block",
        "reason": (
            f"frugly: this session was idle for {span}, so its prompt cache has probably "
            f"expired. Continuing writes all {context // 1000}k tokens of context to the cache "
            f"again. Run /compact first, then send your message. To continue without compacting, "
            f"send it again within {rule['resend_seconds'] // 60} minutes."
        ),
    }
