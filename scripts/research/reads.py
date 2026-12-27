#!/usr/bin/env python3
"""Does it save when an agent reads less at once? Four real faults of frugly, with the test that came with each fix.

    python3 scripts/research/reads.py --check             # the tests fail before each fix and pass after it; free
    python3 scripts/research/reads.py --run RESULTS       # agents repair them; 40 runs cost about $29 with Opus 5.6
    python3 scripts/research/reads.py --show RESULTS      # what the runs in that folder cost

Each agent works on a copy of the repository from just before the fix, without its history. It gets the description
below, never the test. `--arms`, `--tasks`, `--runs`, `--model` and `--most` (dollars) make a smaller test."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from frugly import rules  # noqa: E402

LIMIT = 12_000  # characters
SHORT = "- **Read narrow.** Search for the place, then read that range, not the whole file.\n"  # until 0.1.0-beta.12
END = (" Fix it in this folder and add a test. Run the tests (python3 -m unittest discover -s tests, or a part of them "
       "with -k). Work only in this folder: other copies of the project are not part of the task. Do not commit.")
TASKS = {  # the commit of the fix: its test files, its tests, and what the agent is told
    "adc4995": (["tests/test_gate.py"], ["NeverTooLong.test_a_subagent_never_waits"], """\
frugly can postpone an automatic compaction (the PreCompact hook, `frugly gate`). When a subagent compacts, the event \
has the key agent_id, but its transcript_path is the transcript of the main thread. So the gate judges the subagent by \
the size and the failing checks of the main thread, and can hold it back until its context is full. An automatic \
compaction of a subagent must always run at once, and it must leave no trace in the state that frugly keeps for the \
main thread. The main thread behaves as before."""),
    "d3cd8ff": (["tests/test_graph.py"], ["Store.test_a_reader_leaves_a_half_made_graph_alone",
                                          "Store.test_a_locked_graph_is_not_a_new_one"], """\
Sometimes there is no code graph at all after the background build. A look-up (graph.existing) that comes while \
another process has just created the graph file takes the file for one of an old version and drops its tables. \
graph.existing must never create or change the file: it returns None unless there is a complete graph of this version. \
Also, a file that another process has locked is not a new file: graph.Graph(root, path, wait=0) must then raise \
sqlite3.OperationalError instead of creating the tables again, and graph.existing returns None."""),
    "5c350a9": (["tests/test_gate.py", "tests/test_install.py"], [
        "Copies.test_a_copy_of_an_old_message_changes_nothing", "test_a_hook_ignores_only_what_it_cannot_use",
        "test_a_day_is_a_day_here"], """\
Three faults. (1) Claude Code also writes lines of the type api-request-blob into its transcripts. They hold a copy of \
an old message under the key message. frugly takes them for new messages, which changes what the gate finds \
(gate.analyse) and what other readers of a transcript find. Such copies must be skipped everywhere. (2) When \
.frugly.json has one mistake, a hook (config.load_for_hook) drops the whole file and works with the defaults. It must \
ignore only the key or the value that it cannot use, also inside a section and also a single bad entry of a list such \
as checks or presets, and keep everything else. A command (config.load) still stops with ConfigError. (3) `frugly \
measure` counts the active days in UTC. It must count them in the local time zone."""),
    "3963dbf": (["tests/test_review.py"], ["Root."], """\
frugly's hooks find the wrong project when a Git repository or a submodule lies inside the project. Claude Code sets \
CLAUDE_PROJECT_DIR to the folder in which the session started. (1) config.load_for_hook(cwd): when cwd is in a \
repository or submodule inside the project of the session, and that inner one has no .frugly.json of its own, the \
settings and the root of the session's project count. If the inner one has its own .frugly.json, that one counts. A \
session that starts in the inner repository is about that repository only. A Git worktree inside the project (its .git \
file points to .git/worktrees/...) is its own checkout, so it is the root. A repository somewhere else, outside of the \
session's project, is its own root with its own settings or the defaults. (2) The shell guard of the search hook \
(install.SEARCH_GUARD) decides before Python starts whether frugly is needed. It looks only at $CLAUDE_PROJECT_DIR \
itself. It must also start frugly when the session began in a folder below the one with .frugly.json, and must still \
not start it when the search is off there or when there is no .frugly.json up to /."""),
}


def _rules(short: bool) -> str:
    """The rules that `frugly init` writes, with the line about reading as it is now or as it was."""
    text = rules.budget_rules(hooks=False, findings=False)
    lines, inside = [], False
    for line in text.splitlines(keepends=True):
        if not line.startswith(" "):
            inside = line.startswith("- **Read narrow.**")
            if inside and short:
                lines.append(SHORT)
        if not (inside and short):
            lines.append(line)
    return "".join(lines)


def _alone() -> str:
    text = _rules(short=False)
    return "Read narrow." + text[text.index("- **Read narrow.**"):].split("\n- ")[0].partition("**Read narrow.**")[2]


ARMS = {"none": None, "limit": None, "rule": _alone, "short": lambda: _rules(True), "now": lambda: _rules(False)}


def _export(commit: str, folder: Path) -> None:
    folder.mkdir(parents=True)
    data = subprocess.run(["git", "-C", str(REPO), "archive", commit], capture_output=True, check=True).stdout
    subprocess.run(["tar", "x", "-C", str(folder)], input=data, check=True)


def _passes(folder: Path, commit: str) -> bool:
    files, tests, _ = TASKS[commit]
    for name in [*files, "tests/helpers.py"]:
        (folder / name).write_bytes(subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:{name}"],
                                                   capture_output=True, check=True).stdout)
    run = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests",
                          *[part for test in tests for part in ("-k", test)]],
                         cwd=folder, capture_output=True, text=True, timeout=120, check=False)
    return run.returncode == 0 and "Ran 0 tests" not in run.stderr


def check(tasks: list[str]) -> bool:
    good = True
    with tempfile.TemporaryDirectory() as place:
        for commit in tasks:
            found = []
            for name, at in (("before", f"{commit}^"), ("after", commit)):
                _export(at, Path(place, commit, name))
                found.append(_passes(Path(place, commit, name), commit))
            good &= found == [False, True]
            print(f"{commit}: before the fix {'passes' if found[0] else 'fails'}, "
                  f"after it {'passes' if found[1] else 'fails'}")
    return good


def shorten() -> None:
    """The hook of the arm `limit`: it cuts what Bash, Read and Grep print."""
    event = json.load(sys.stdin)
    new = event.get("tool_response")
    holder, key = (new, "stdout") if event.get("tool_name") == "Bash" else (new, "content")
    if event.get("tool_name") == "Read" and isinstance(new, dict):
        holder = new.get("file")
    if not isinstance(holder, dict) or not isinstance(holder.get(key), str) or len(holder[key]) <= LIMIT:
        return
    text = holder[key]
    kept = text[:text.rfind("\n", 0, LIMIT) + 1] or text[:LIMIT]
    holder[key] = (f"{kept}\n[only the first {kept.count(chr(10))} of {text.count(chr(10)) + 1} lines are shown. "
                   "Read a part, or search with a narrower pattern.]")
    if "numLines" in holder:
        holder["numLines"] = holder[key].count("\n") + 1
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": new}}))


def _read(session: str) -> int:
    """How many characters the tools gave the agent."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    chars = 0
    for path in home.glob(f"projects/*/{session}.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            content = (entry.get("message") or {}).get("content") if entry.get("type") == "user" else None
            for part in content if isinstance(content, list) else ():
                if part.get("type") == "tool_result":
                    text = part.get("content") or ""
                    chars += len(text) if isinstance(text, str) else sum(len(p.get("text", "")) for p in text)
    return chars


def run(out: Path, args: argparse.Namespace) -> None:
    out.mkdir(parents=True, exist_ok=True)
    lock, spent = threading.Lock(), [0.0]
    # The agent must not learn where the real repository is: a shell passes its last folder on.
    env = {k: v for k, v in os.environ.items() if k not in ("PWD", "OLDPWD")}

    def one(job: tuple[int, str, str]) -> None:
        turn, commit, arm = job
        result = out / f"{commit}-{arm}-{turn}.json"
        if result.exists() or spent[0] >= args.most:
            return
        with tempfile.TemporaryDirectory() as place:
            folder = Path(place, "project")
            _export(f"{commit}^", folder)
            (folder / ".claude").mkdir(exist_ok=True)
            hook = {"type": "command", "command": f"'{sys.executable}' '{Path(__file__).resolve()}' --hook"}
            (folder / ".claude/settings.json").write_text(json.dumps(
                {"hooks": {"PostToolUse": [{"matcher": "Bash|Read|Grep", "hooks": [hook]}]}} if arm == "limit" else {}))
            subprocess.run("git init -q . && git add -A && git -c user.name=t -c user.email=t@t.test commit -qm base",
                           shell=True, cwd=folder, check=True)
            command = ["claude", "-p", "--model", args.model, "--effort", "high", "--setting-sources", "project",
                       "--strict-mcp-config", "--max-budget-usd", "3", "--output-format", "json",
                       "--allowedTools", "Bash", "Edit", "Write", "Read", "Glob", "Grep",
                       "--disallowedTools", "Agent", "WebFetch", "WebSearch", "Skill"]
            if ARMS[arm]:
                command += ["--append-system-prompt", ARMS[arm]()]
            done = subprocess.run(command, input=TASKS[commit][2] + END, capture_output=True, text=True, cwd=folder,
                                  env=env, check=False)
            try:
                answer = json.loads(done.stdout)
            except ValueError:
                print(f"{result.stem}: no answer. {done.stderr[:200]}", flush=True)
                return
            with lock:
                spent[0] += answer.get("total_cost_usd") or 0
            row = {"task": commit, "arm": arm, "cost": answer.get("total_cost_usd"), "right": _passes(folder, commit),
                   "read": _read(answer.get("session_id", "")), "error": bool(answer.get("is_error"))}
        result.write_text(json.dumps(row), encoding="utf-8")
        print(f"{result.stem}: {row}, {spent[0]:.2f} dollars so far", flush=True)

    jobs = []
    for turn in range(1, args.runs + 1):
        for i, commit in enumerate(args.tasks):
            first = (i + turn) % len(args.arms)  # no arm always goes first
            jobs += [(turn, commit, arm) for arm in args.arms[first:] + args.arms[:first]]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, jobs))


def show(out: Path) -> None:
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out.glob("*.json"))]
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm and not r["error"]]
        if mine:
            print(f"{arm:6} {len(mine):3} runs, {sum(r['right'] for r in mine):3} right, "
                  f"{statistics.mean(r['cost'] for r in mine):.2f} dollars and "
                  f"{statistics.mean(r['read'] for r in mine):,.0f} characters read for a task")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--check", action="store_true")
    what.add_argument("--run", type=Path, metavar="RESULTS")
    what.add_argument("--show", type=Path, metavar="RESULTS")
    what.add_argument("--hook", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS))
    parser.add_argument("--tasks", nargs="+", choices=TASKS, default=list(TASKS))
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--most", type=float, default=30.0, help="start no new run after this many dollars")
    args = parser.parse_args()
    if args.hook:
        shorten()
    elif args.check:
        return 0 if check(args.tasks) else 1
    elif args.run:
        run(args.run, args)
        show(args.run)
    else:
        show(args.show)
    return 0


if __name__ == "__main__":
    sys.exit(main())
