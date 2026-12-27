# Beta feedback

frugly is a beta. It was built and measured on a small number of projects, so what it does in yours is the most
useful thing to know. For that, it keeps a file in each project that was set up with `frugly init`:

```text
.frugly/findings.md
```

After a week or two, a developer reads that file and shares it. From those files we fix faults and improve
these pages.

## What is in it

`init` creates the file, and the hooks add one row at the end for each event:

| Part | A row is added when | It says |
|---|---|---|
| `trim` | An output was shortened | The tool, how many lines were hidden, the size before and after |
| `trim` | Someone asked for the full output, or opened a saved one in the shell | Only that. The trim may have hidden a line that was needed |
| `gate` | A compaction was postponed | The context size, and whether a check failed or a hold was set. For a check: how the failure was seen, and whether frugly knows the tool |
| `gate` | Automatic compaction ran | The context size, how long it had waited, and why it ran. For a subagent, only that it ran |
| `idle` | A message was held after a long pause, was sent again without `/compact`, or was left to Claude Code, which compacts the session itself | The context size and the length of the pause |
| `search` | A long search ended, the limit moved, or frugly changed between the map and the graph | After how many look-ups help came, whether the map was named, how many places were shown and opened, how many look-ups followed, and the tokens that decided a change |
| `search` | Someone asked the graph: `frugly graph` with or without a name | What kind of question it was, never the name |
| `search` | In Codex, a message named frugly | Only that. Without a row "the graph was asked" after it, Codex did not use it |
| `reuse` | A message to a subagent was held, because its cache was gone, or was sent again | The context size of the subagent and the length of the pause |
| `stage` | The advice at the end of a stage was given | The context size, and whether it came after a commit or a check |
| `recap` | A session was compacted | How many files were not committed |
| `error` | A hook failed | The kind of the error, and the file and line in frugly |
| `note` | A person or an agent ran `frugly note` | The text of the note |

It looks like this:

```text
| 2026-12-22 11:30 | 0.1.0-beta.10 | gate | compaction postponed at 310k tokens: a check failed, seen in its output, known tool |
| 2026-12-22 11:45 | 0.1.0-beta.10 | gate | compaction ran at 338k tokens after it waited 15 min: no check is failing |
| 2026-12-22 14:02 | 0.1.0-beta.10 | note | The trim hid a deprecation warning that I needed |
```

Above the log are the frugly version, the operating system, the Python version, the toolchains, and four
questions for you.

## What is not in it

- The hooks write numbers and fixed words. They never write a command, an output, a file name, a branch, the text of
  a hold or your messages.
- Nothing is sent. frugly makes no network calls; the file leaves your machine only when you share it.
- It is not committed. The folder `.frugly` holds a `.gitignore` that hides it from Git.

The notes and your answers are free text. The rules that `init` writes ask the agent to put no names, code or
secrets in a note, but an agent can make a mistake. So read the file before you share it.

## Add a note

Write down what surprised you when it happens:

```bash
frugly note "The gate waited, but the failing test was one that we ignore"
```

The agent can do it too. Ask it, or let it follow the rule in `CLAUDE.md` or `AGENTS.md`. If your terminal does not
find the command, see [installation](installation.md#the-command-in-your-own-terminal).

## Share it

1. Answer the four questions in the file. Short is fine.
2. Run `frugly findings`. It shows where the file is and how many rows it has.
3. Read the file, and remove names, secrets and customer data.
4. Give it to the person who asked you for it. Or open an
   [issue with the beta findings form](https://github.com/TonmoyTalukder/frugly/issues/new?template=beta-findings.md).
   Issues are public.

A security problem does not belong there. Report it [privately](../SECURITY.md).

## In a team

Each developer has their own file, because Git ignores it. Ask everyone for theirs. In a Git worktree, the rows go to
the main checkout, so they stay when the worktree is removed.

## Turn it off

```bash
frugly set findings off
```

This also takes the rule about notes out of `CLAUDE.md`.

To delete what was logged, delete the folder `.frugly`. Adding rows stops at about 300 KB.

## Reading the files

For the maintainer. These rows point to something to look at:

| Rows | Possible cause | Where to fix it |
|---|---|---|
| `error` | A fault in frugly | The file and line in the row |
| Many "full output was asked for" or "was opened" | A trim pattern hides too much | `drop` in `src/frugly/presets.py` |
| "postponed", then a long wait or "it reached the limit" | A failure that was none, or an old one | The failure patterns, `compact.debug_calls` |
| "seen in its output, other tool" | A tool that no preset describes | A new preset, or an example in [integration](integration.md#any-other-toolchain) |
| "after a compaction by hand, while the gate waited" | The gate was in the way | The questions of the gate |
| "sent again without /compact" often | The idle rule asks too early | `idle.min_context`, `idle.seconds` |
| "places not shown, to compare; 0 of them opened" often | The graph names the wrong places | The order in `places`, in `src/frugly/search.py` |
| Codex was used, but there are no rows from it | Its hooks are not trusted, or are off | `frugly doctor` in that project says which |
| No `trim` rows in a project with many tests | Unknown commands, or output that is piped already | The presets |
| The same question in several files | The documentation is not clear | The page that they name |

One file is one project. Change a default only when several files show the same.
