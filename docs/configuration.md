# Configuration

The settings of a project are in `.frugly.json`, in its root. Change them [from the terminal](#from-the-terminal), or
edit the file. Every key is optional. `frugly doctor` reports an unknown key, a wrong type or a bad pattern. Until you
fix it, the hooks ignore that value and use the rest of the file. A file that is not valid JSON gives the defaults.

## From the terminal

Run these in the project, after `frugly init`. They need version 0.1.0-beta.5 or later: `frugly --version` shows yours.

| To do this | Run |
|---|---|
| See every setting, and which ones you changed | `frugly set` |
| Change one | `frugly set <name> <value>` |
| Go back to the default | `frugly set <name> default` |
| Change [when Claude Code compacts](#the-compaction-window) | `frugly compact-window 250k` |
| Let Claude Code [update its plugin](installation.md#automatic-updates) | `frugly auto-update on` or `off` |

[Commands](commands.md) lists every command of frugly. Some examples of `frugly set`:

| To do this | Run |
|---|---|
| Stop hiding routine output | `frugly set trim.enabled off` |
| Shorten long command output too | `frugly set limit.max_chars 20000` |
| Stop the message after a long pause | `frugly set idle.enabled off` |
| Show that message for a smaller context too | `frugly set idle.min_context 100k` |
| Never let compaction wait above 500k tokens | `frugly set compact.ceiling 500k` |
| Choose [how the agent finds code](search.md#map-or-graph): `auto`, `map`, `graph`, `first` or `off` | `frugly set search.mode map` |
| Stop the message before an [old subagent](subagents.md#before-an-old-one-is-used-again) is used again | `frugly set subagents.warn off` |
| Leave out an [engineer](engineers.md), or add one | `frugly set engineers auto,-product-analyst,ai-engineer` |
| Stop the [findings file](beta.md) | `frugly set findings off` |
| Choose the toolchains | `frugly set presets go,node` |
| Add your own checks; this replaces the list | `frugly set checks '\bmake verify\b' '\bflake8\b'` |

- A value is `on` or `off`, a number such as `200000` or `200k`, or a text. Put a text with spaces in quotes.
- A wrong name or value changes nothing, and the command says what is wrong.
- The command shows the old and the new value. It keeps no backup of `.frugly.json`.
- The hooks use the new value at once. When a setting is also in the hooks or in the rules block, the command updates
  those files too.
- `.frugly.json` is committed, so a change counts for everyone in the project.
- `trim.profiles` and `generate.skill_line_caps` are structures: edit them in the file.

## The compaction window

Claude Code summarizes the conversation when the context reaches this size. frugly sets it to 300,000 tokens.
It starts a little earlier, so that the summary fits too: at about 267,000 with this window.

```bash
frugly compact-window 250k
```

| To do this | Run |
|---|---|
| See the window, and which file sets it | `frugly compact-window` |
| Change it for the project | `frugly compact-window 250k` |
| Change it only for you | `frugly compact-window 250k --local` |
| Go back to 300,000 | `frugly compact-window default` |
| Take your own value out again | `frugly compact-window default --local` |

- **Smaller** means fewer tokens in each call, and more summaries, which can lose details. **Larger** means the opposite.
- **Smaller is not always cheaper.** A compacted session does not start at zero: in our sessions it held 80,000 to 120,000
  tokens again. In a [calculation](measurements.md#the-compaction-window) 250k cost about the same as 300k, 200k was
  sometimes cheaper and sometimes not, and 150k cost much more.
- The smallest window is 100,000 tokens. On a model with a smaller context than your window, Claude Code compacts earlier.
- New sessions use the new value.
- The project's value is in `.claude/settings.json`, and yours in `.claude/settings.local.json`. Do not commit the
  second one.
- The command `/autocompact` of Claude Code saves its size in your personal settings. The project's value wins over
  that, so use `frugly compact-window` in a project with frugly.
- The variable `CLAUDE_CODE_AUTO_COMPACT_WINDOW` wins over all of them.
- From `compact.ceiling` on, compaction never waits for a failing check. With a window above 700,000, raise that too.
- Codex has a setting of its own for this, which frugly does not change.

## The end of a stage

A part of the work is done, and the session is large. What now?

| What comes next | Do this |
|---|---|
| A new task | Start a new session. It starts smaller than a compacted one |
| More of the same task, above 200,000 tokens | Run `/compact`, when the tests pass |
| More of the same task, below 150,000 tokens | Just go on. Compacting would cost more than it saves |

You do not have to watch the size. After a commit or a passing check above 200,000 tokens, frugly tells the agent, and the agent closes
its answer with this advice. It comes again only when the session has grown by 50,000 tokens. It costs no extra model call.

- **It needs the rules block in `CLAUDE.md`,** which `frugly init` writes. After an update, run `init` once more. Without that block, frugly shows
  you the message itself, after a commit only. We did not test where each app shows it.
- **Expect little.** Compacting at this point saves [about 1%](measurements.md#compacting-after-each-stage). A new session for a new task saves more.
- `frugly set compact.stage 250k` moves the size, and `frugly set compact.stage 0` turns the advice off.
- It is for Claude Code only.

## Every setting

| Key | Default | Meaning |
|---|---|---|
| `launcher` | `""` | Path of a copy inside the repository, such as `tools/frugly/bin/frugly`. Hooks and rules then use it, so nobody has to install the command |
| `hooks` | `true` | Put the hooks in the project settings. `init --no-hooks` sets `false`, for when a plugin supplies them |
| `presets` | found by `init`, else all | `go`, `node`, `python`, `rust`, `make`, `java`, `dotnet`, `ruby`, `php`, `docker` |
| `checks` | `[]` | More patterns for test, build and lint commands. A failure of one postpones compaction. See [below](#how-a-check-is-found) |
| `failures` | `[]` | More patterns for output lines that only a failing check prints. `^` matches at the start of each line. They find a failure when a pipe hides the exit status |
| `compact.window` | `300000` | The context size at which Claude Code compacts, 100000 or more. Change it with [`frugly compact-window`](#the-compaction-window), which writes it to Claude Code's settings too. `init` writes it when nothing is set there |
| `compact.ceiling` | `700000` | Compaction is never postponed from this size on. The limit is lower on a smaller model: 92% of its window |
| `compact.hold_calls` | `40` | A hold ends after this many model calls |
| `compact.debug_calls` | `60` | An older failure no longer postpones compaction |
| `compact.stage` | `200000` | From this context size on, frugly gives [advice at the end of a stage](#the-end-of-a-stage). `0` turns it off |
| `idle.enabled` | `true` | The idle rule |
| `idle.seconds` | `0` | Prompt cache lifetime. `0` reads it from the session: 1 hour or 5 minutes in Claude Code, and 30 minutes for Codex, which does not report it |
| `idle.min_context` | `150000` | No message below this context size |
| `idle.resend_seconds` | `900` | The same session can send again within this time |
| `engineers` | `auto` | Which [engineers](engineers.md#which-ones-your-project-gets) `init` adds: `auto` by the project, `all`, `off`, or names with commas. `auto,NAME,-NAME` adds one and leaves one out |
| `subagents.warn` | `true` | Hold a message to a [subagent](subagents.md#before-an-old-one-is-used-again) once when its prompt cache is gone |
| `subagents.min_context` | `150000` | Not for a subagent with a smaller context |
| `search.mode` | `"auto"` | How the agent finds code: `map`, `graph`, `first` (the graph before any search), `off`, or `auto`, which [chooses](search.md#map-or-graph) by the size of the code and what searches cost |
| `search.map` | `"change-workflow"` | The skill with the map: a table with the column `Task`, which names files |
| `search.files` | `500` | From this many files with code on, `auto` starts with the graph |
| `search.limit` | `5` | Look-ups in a row before frugly helps, from 3 to 20 |
| `search.adapt` | `true` | Move the limit to what saves most in this project. For that, one answer in four is not shown |
| `trim.enabled` | `true` | The output trim |
| `trim.save_full_output` | `true` | Keep the full output in the session scratchpad, or for 7 days in `~/.cache/frugly/outputs`. Without it, logs are not trimmed |
| `limit.max_chars` | `0` | Cut the middle out of a longer `cat`, search, listing or `git diff`, and save the full output. `0` is off, else 2000 or more. An explicit `sed -n`, `head` or `tail` range is never cut |
| `trim.profiles` | `[]` | Your own profiles; they come before the presets |
| `recap.plan_paths` | `["docs/plan/", "docs/spec/"]` | Changed files here are listed as active plans |
| `findings` | `true` | Log what the hooks did in `.frugly/findings.md`, for people who want to share it. See [beta feedback](beta.md) |
| `generate.source` | `"agent-system"` | Source folder of the generator |
| `generate.title` | `"Agent Operating Rules"` | Title of `CLAUDE.md` and `AGENTS.md` |
| `generate.gemini` | `false` | Write `GEMINI.md` too. `init --platform gemini --rules` sets it |
| `generate.token_rules` | `true` | Add the built-in token rules. Set `false` when your own rules already say the same |
| `generate.root_line_cap` | `200` | Line limit for each of these files |
| `generate.description_char_cap` | `250` | Limit for a skill description |
| `generate.skill_line_caps` | `{}` | Line limit by skill name |

## How a check is found

A command line is split into its simple commands, without comments, quotes, `cd`, and starters such as
`timeout 60`, `npx`, `uv run` or `docker compose exec api`. The presets match at the start of such a
command, so `cat pytest.ini` is not a test run. Your own `checks` can match anywhere in it.

The result comes from the exit status. When a pipe or a later command hides that, it comes from the output:

1. A line that matches `failures` or a preset's failure is a failure.
2. For a tool that a preset describes, anything else is a pass.
3. For any other tool, general signs decide, such as `2 checks failed` or `all checks passed`.
4. With no sign either way, the result before this one still counts.

A command that never ran, such as one you refused, is no result.

## A profile

```json
{
  "presets": ["go"],
  "checks": ["\\bmake verify\\b"],
  "trim": {
    "profiles": [
      { "name": "make verify", "command": "\\bmake verify\\b", "drop": ["^\\[ok\\]"] }
    ]
  }
}
```

`drop` lists patterns for lines that are always noise. Every other line stays. The other kinds are
`"kind": "caret"`, which drops a source line and the `^` under it, and `"kind": "logs"`, which keeps
fault lines, their stack traces and the last 20 lines.

A command is not trimmed when it has `NO_TRIM=1`, a pipe, a verbose or JSON flag, or a follow flag.

## Starter skills

[Skills](skills.md) has the commands, the task table and the skills by others.

## Generator source

```bash
frugly init --rules     # creates agent-system/
frugly generate         # writes CLAUDE.md, AGENTS.md, skills and agents
frugly generate --check # for CI: fails when a generated file differs
```

`generate` does not replace a file you wrote by hand unless you add `--force`, and then it keeps a backup.
A file that holds only the rules block of `init` counts as its own. It stops at a value in the source that
it cannot read, and names the keys that only Claude Code gets and those that nothing uses.

```text
agent-system/
├── rules/*.md                 rules for every task, joined in filename order
├── skills/<name>.md           one skill: name and description, then the text
├── skills/<name>/<topic>.md   topic files of a large skill, read on demand
└── agents/<name>.md           one agent
```

Skill keys: `name`, `description`, `embeds: [other-skill]`. Agent keys: `name`, `description`,
`skills: [a]`, `model`, `tools: [a]`, `codex_model`, `codex_reasoning_effort`, `codex_sandbox_mode`.

These keys go to Claude Code only, and `generate` says so each time, because some of them limit what an
agent may do:

- Skills: `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`,
  `allowed-tools`, `model`, `effort`, `context`, `agent`, `paths`, `shell`.
- Agents: `disallowedTools`, `permissionMode`, `maxTurns`, `memory`, `background`, `effort`, `isolation`,
  `color`, `initialPrompt`.

Write each value on one line: a text, or a list such as `[a, b]`. Put a text with ` #` in double quotes.
Any other form is an
error. A key that is not listed here is named in a note, and has no effect.
