# Configuration

`.frugly.json` is in the root of the repository. Every key is optional. `frugly doctor`
reports an unknown key, a wrong type or a bad pattern; until you fix it, the hooks use the defaults.

| Key | Default | Meaning |
|---|---|---|
| `launcher` | `""` | Path of a copy inside the repository, such as `tools/frugly/bin/frugly`. Hooks and rules then use it, so nobody has to install the command |
| `hooks` | `true` | Put the hooks in the project settings. `init --no-hooks` sets `false`, for when a plugin supplies them |
| `presets` | found by `init`, else all | `go`, `node`, `python`, `rust`, `make`, `java`, `dotnet`, `ruby`, `php`, `docker` |
| `checks` | `[]` | More patterns for test, build and lint commands. A failure of one postpones compaction. See [below](#how-a-check-is-found) |
| `failures` | `[]` | More patterns for output lines that only a failing check prints. `^` matches at the start of each line. They find a failure when a pipe hides the exit status |
| `compact.window` | `300000` | `init` writes it to `autoCompactWindow` when that is not set |
| `compact.ceiling` | `700000` | Compaction is never postponed from this size on. The limit is lower on a smaller model: 92% of its window |
| `compact.hold_calls` | `40` | A hold ends after this many model calls |
| `compact.debug_calls` | `60` | An older failure no longer postpones compaction |
| `idle.enabled` | `true` | The idle rule |
| `idle.seconds` | `0` | Prompt cache lifetime. `0` reads it from the session: 1 hour or 5 minutes in Claude Code, and 30 minutes for Codex, which does not report it |
| `idle.min_context` | `150000` | No message below this context size |
| `idle.resend_seconds` | `900` | The same session can send again within this time |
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

```bash
frugly init --skills                          # change-workflow, ask-first, project-notes
frugly init --skills all                      # and the five optional ones
frugly init --skills database-changes         # add one later
frugly init --skills change-workflow          # only this one
```

They go to `.claude/skills/`, and with `--platform claude,agents` also to `.agents/skills/`. When the
generator source folder exists, or with `--rules`, they go there once and `generate` writes both. A
skill that exists already is never replaced.

The task table in `change-workflow` has these columns:

| Column | Holds |
|---|---|
| Task | One kind of change, in the words of the project |
| Skills | Project skills to load, in backticks |
| Look at first | The best existing example: paths from the root, in backticks |
| Also update | What has to change with it |
| Prove it with | The narrowest check, then the wider one |

`doctor` warns when the table is empty, and when it names a skill or a path that does not exist. It
does not check a path with a placeholder such as `<name>`, and it does not run the commands.

`uninstall` removes the setup skill and each starter skill that you did not change.

### Skills by others

`frugly suggest` prints the optional starter skills, then a short list of skills and plugins by other
people: when each one fits, what
it adds, its licence, its source and the install command. The setup skill reads the same list.

- They are not part of frugly. Nothing is copied, installed, checked or updated by it.
- A plugin can add hooks that run in every session. Read its source before you install it.
- The full text of a skill loads only when it is used, but its description is sent in every session. Install
  only what the project needs, and one of a group.
- In the task table, a skill from a plugin is written `plugin:skill`, such as
  `frontend-design:frontend-design`. `doctor` warns when `.claude/settings.json` does not turn that plugin
  on, because a teammate then may not have it. `claude plugin install <name> --scope project` turns it on.
  Each teammate still has to install it once.
- [superpowers](https://github.com/obra/superpowers) is a complete way of working, with its own rule for how
  a task starts. Use it or `change-workflow`, not both. `doctor` and `init --skills` say so when both are on.

Not on the list, because it is no plugin: [PlanetScale's skills](https://github.com/planetscale/database-skills)
for MySQL and other databases (MIT). Copy the one you need by hand.

Not on the list either: [REA](https://github.com/morluto/rea) (Reverse Engineer Anything). It is a tool server, not
only a skill. Some of its functions run the program they analyze or attach to it. If you need it, follow its
own setup guide, and check that you may analyze the software: its licence or terms can forbid it.

## Generator source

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
