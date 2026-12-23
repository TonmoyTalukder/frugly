# Engineers

Twenty subagents, one for each role in a software team, in any language and framework. Each has one job, starts small, and
returns a short report. They are optional. What each one does, with its full text:
<https://tonmoytalukder.github.io/frugly/engineers.html>.

## Add them

```bash
frugly suggest                                         # the list, and when each one fits
frugly init --agents                                   # software-architect, test-engineer, debugger, pr-reviewer
frugly init --agents backend-engineer,ui-ux-engineer   # the ones that fit your project
frugly init --agents all                               # all twenty
```

They go to `.claude/agents/`, and with `--platform claude,agents` also to `.codex/agents/`. When the
[generator source](configuration.md#generator-source) exists, or with `--rules`, they go there once and `frugly generate` writes both. A file that
exists already is never replaced. `frugly uninstall` removes the ones that you did not change.

| Plan | Build | Check and care |
|---|---|---|
| `product-analyst` | `backend-engineer` | `test-engineer` |
| `software-architect` | `frontend-engineer` | `debugger` |
| `ui-ux-engineer` | `mobile-engineer` | `pr-reviewer` |
| | `database-engineer` | `security-reviewer` |
| | `data-engineer` | `performance-engineer` |
| | `ai-engineer` | `reliability-engineer` |
| | `systems-engineer` | `maintenance-engineer` |
| | `devops-engineer` | `release-engineer` |
| | | `technical-writer` |

## Who picks them

The assistant does, when a task needs one. You can also ask: "let the security-reviewer look at this".

- **Nothing loads before it is needed.** A session sees one line for each engineer that is installed, about 40 tokens. The full text
  loads only in the subagent that starts. So install the ones that you use, and not all twenty by habit.
- **A rule in `CLAUDE.md`** says when an engineer is worth it, and what goes into the brief: the goal, the known paths, what must
  not change, and the command that proves it. A small change stays with the main agent, because a subagent starts from zero.

## Several at the same time

The same engineer can run several times beside itself. The danger is that each one reads the same text again. The rule tells the
main agent how to prevent that:

1. **Split by files,** so that no two read or change the same ones.
2. **Start those of one kind together.** They have the same text at the start, and take that from the prompt cache.
3. **Give what all of them need as facts,** with path and lines, in each brief. Then none has to search for it.
4. **More work on the same files within five minutes** goes to the engineer who read them. After that its cache is gone, and
   frugly [asks once](subagents.md#before-an-old-one-is-used-again).

## Why they are cheap

- **Few tools.** Each file has a `tools` line, so a subagent does not load every tool and the list of all skills.
- **Narrow reading.** They take the row of [the map](search.md#the-map) first, then search, then read only that range.
- **A short report.** At most 15 to 60 lines, without files and logs, because the main thread pays for it in every later step.
- **They stop.** When the brief leaves a choice open that is hard to undo, they return the question and do not guess.

Four can only read: `product-analyst`, `software-architect`, `pr-reviewer` and `security-reviewer`. They have no tool that edits. In
Claude Code they still have the shell, with the instruction to read only. In Codex they run in its read-only sandbox.

None of them commits, pushes, publishes or deploys.

## The model

`software-architect`, `debugger`, `pr-reviewer`, `security-reviewer` and `reliability-engineer` use the model of your session, because a wrong
judgement costs more there. The others have `model: sonnet`, at half the price of Opus. We have not compared their work on both. To
change it, edit the `model` line in the file: `inherit` is the model of your session. If your session runs on Haiku, do that for all of them, because
`sonnet` costs more.

## Change one

The files are yours. Add what your project needs, and keep them short. Two things are worth adding:

- **A browser tool** for `ui-ux-engineer`, so that it can look at the screen, such as `mcp__playwright` in its `tools` line.
- **Your own rules** that only this role needs. What everybody needs belongs in `CLAUDE.md`.

## What we measured

The [numbers](measurements.md#the-engineers) in short: less than half of the tokens of the built-in subagent, with results that were as good. These were
small jobs with Claude Haiku. Only `pr-reviewer` and `backend-engineer` were tested in work. The files for Codex are checked for their form, and
were not tried in Codex.
