"""The rules an agent needs on every task, for CLAUDE.md, AGENTS.md and GEMINI.md."""
from __future__ import annotations

from .files import FileError

START = "<!-- frugly:start -->"
END = "<!-- frugly:end -->"

STAGE_RULE = "**The end of a stage.**"  # the gate looks for it before it tells the agent

BUDGET_RULES = """\
## Token budget

Every model call sends the whole conversation again, so what stays in it is paid for many times.

- **One session, one task.** When the user starts an unrelated task, suggest a new or cleared
  session first. A follow-up on the same task stays here.
- **The end of a stage.** After a commit or a passing check, frugly can say how large the session
  is. When your work on the request is done, tell the user in one line: `/compact` before more of
  the same task, a new session for a new one.
- **Search wide in a subagent.** Use one when an answer needs many files and only the
  conclusion matters.
- **Read narrow.** Search for the place, then read that range, not the whole file.
- **Trimmed output.** A line that starts with `[frugly trim:` names the file that holds the
  full output. Search that file before you run the command again.
- **Almost done.** When one or two steps are left, run `frugly hold "<step>"` so automatic
  compaction waits. Run `frugly release` when the task ends.
- **frugly was in the way?** When it hid a line you needed, or postponed a compaction for no reason,
  run `frugly note "<what happened>"`. No names, code or secrets: people share these notes.
- **Before a long step,** write the plan step, the last failure and the next action to the plan.

When the conversation is compacted, keep the task and its branch, the plan step and its status,
decisions with their reasons, files changed, the last failing command and its output word for
word, open questions and the next action. Drop file contents already read,
passing test output and abandoned attempts.
"""

ENTRY_RULE = """\
## Finding code and editing

Before the first edit of a task, load the `change-workflow` skill. Its table is the map of this project:
for each kind of task, it names the files to open, the project skills and the checks. A line that starts
with `frugly: the map` gives you the row already: open its files at once, without a search. For a
question without such a line, look at the map before you search. Load only the skills it names.

"""

TEAM_RULE = """\
- **The right engineer.** The subagents of this project are engineers with one job each. Give one a
  task that needs many steps and little of this conversation, a review by fresh eyes, or a part that
  can run beside another. Do a small change yourself: a subagent starts from zero, and that costs.
  The brief: the goal, the paths you know, what must not change, and the command that proves it.
  Trust its report and check it with that command. Do not read or do the work again.
- **Several engineers at once.** Split the work by files, so that no two read or change the same ones,
  and start those of one kind in the same step: they share the start of their text in the cache.
  Put what all of them need into each brief, as facts with path and lines, so that none has to search
  for it. More work on the same files within five minutes goes to the engineer who read them.
"""

# For an assistant that gets less help from the hooks, or none: it has to know the commands itself.
GRAPH_RULE = """\
- **Ask the graph.** `frugly` is a command on this computer, and it works in a sandbox too. Before a
  text search for a name, run `frugly graph NAME`: where it is defined and everything that uses it, with
  path and line. Before you change shared code: `frugly graph --affected NAME`. For a question:
  `frugly graph "some words"`. Before a pull request: `frugly graph --diff`. Do not search again for
  what it answered. If the command is missing here, search as usual.
"""

NOTE_RULE = """\
- **frugly was wrong, or missed something?** Then run `frugly note "<what happened>"`. It adds a row to
  `.frugly/findings.md`. No names, code or secrets: people share these notes.
"""

# These need the hooks, which only Claude Code runs for every command.
_NEED_HOOKS = (f"- {STAGE_RULE}", "- **Trimmed output.**", "- **Almost done.**", "- **frugly was in the way?**")


def _without(rules: str, starts: str | tuple[str, ...]) -> str:
    kept, skip = [], False
    for line in rules.splitlines(keepends=True):
        if not line.startswith(" "):
            skip = line.startswith(starts)
        if not skip:
            kept.append(line)
    return "".join(kept)


def budget_rules(launcher: str = "frugly", entry: bool = False, hooks: bool = True,
                 findings: bool = True, team: bool = False, graph: bool = False) -> str:
    """The rules, with the command as it starts in this repository. `entry` adds the rule that starts an edit
    with the entry skill, `team` the one for our engineers, and `graph` the one that names the commands of the graph.
    `hooks` is false for an assistant without the trim and the gate."""
    rules = BUDGET_RULES if hooks else _without(BUDGET_RULES, _NEED_HOOKS)
    if not hooks:
        last = "- **Before a long step,**"
        rules = rules.replace(last, (NOTE_RULE if findings else "") + last)
    if graph and not hooks:
        rules = rules.replace("- **Search wide", f"{GRAPH_RULE}- **Search wide")
    if not findings:
        rules = _without(rules, _NEED_HOOKS[-1])
    if team:
        rules = rules.replace("- **Read narrow.**", f"{TEAM_RULE}- **Read narrow.**")
    rules = (ENTRY_RULE if entry else "") + rules
    return rules.replace("`frugly ", f"`{launcher} ").replace("`frugly`", f"`{launcher}`")


def _blocks(lines: list[str], where: str) -> list[tuple[int, int]]:
    """The first and last line of each block. A marker counts only when it has a line of its own.

    A marker without its partner is an error: the text after it can be the user's."""
    found, start = [], None
    for i, line in enumerate(lines):
        mark = line.strip().lstrip("\ufeff")
        if mark == START and start is None:
            start = i
        elif mark == END and start is not None:
            found.append((start, i))
            start = None
        elif mark in (START, END):
            break
    else:
        if start is None:
            return found
        i = start
    raise FileError(f"{where}, line {i + 1}: the marker {lines[i].strip()} has no partner, so it is not "
                    f"clear which text belongs to frugly. Nothing was changed. Delete that line, and "
                    f"any old frugly rules beside it, then run this again.")


def has_block(text: str) -> bool:
    return any(line.strip().lstrip("\ufeff") == START for line in text.splitlines())


def add_block(text: str, block: str, where: str = "the file") -> str:
    """Put the rules in, or replace the block that is there. Other text is not changed."""
    block = f"{START}\n{block}{END}\n"
    lines = text.splitlines(keepends=True)
    found = _blocks(lines, where)
    if found:
        for start, end in reversed(found[1:]):  # a second copy, such as from a merge
            del lines[start:end + 1]
        start, end = found[0]
        lines[start:end + 1] = [block]
        return "".join(lines)
    if not text:
        return block
    return text + ("" if text.endswith("\n") else "\n") + "\n" + block


def remove_block(text: str, where: str = "the file") -> str:
    lines = text.splitlines(keepends=True)
    for start, end in reversed(_blocks(lines, where)):
        del lines[start:end + 1]
        if start and not lines[start - 1].strip():
            del lines[start - 1]  # the blank line add_block put there
    return "".join(lines)
