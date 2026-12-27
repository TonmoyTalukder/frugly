# Engineers

Twenty subagents, one for each role in a software team, in any language and framework. Each has one job, starts small, and
returns a short report. `frugly init` adds the ones that your project needs. What each one does, with its full text:
<https://tonmoytalukder.github.io/frugly/engineers.html>.

## Which ones your project gets

`frugly init` looks at the names of your files and at your lists of packages, such as `go.mod` or `package.json`:

| Your project has | Engineers |
|---|---|
| Any code | `software-architect`, `test-engineer`, `debugger` |
| Git | `pr-reviewer` |
| A server | `backend-engineer`, `security-reviewer`, `performance-engineer`, `reliability-engineer` |
| Screens in a browser | `frontend-engineer`, `ui-ux-engineer`, `product-analyst`, `security-reviewer` |
| A mobile app | `mobile-engineer`, `ui-ux-engineer`, `product-analyst`, `security-reviewer` |
| Migrations, or a package for a database | `database-engineer`, `performance-engineer` |
| Data jobs or notebooks | `data-engineer`, `performance-engineer` |
| A package for AI models | `ai-engineer` |
| A command line tool or a library | `systems-engineer` |
| Containers, CI or infrastructure | `devops-engineer` |
| A changelog, or a workflow for releases | `release-engineer` |
| A folder with documentation | `technical-writer` |
| 200 code files or more | `maintenance-engineer` |

So an API gets no `frontend-engineer`, and a frontend no `backend-engineer`. A full-stack project gets both.

- **Your own subagents win.** With a `go-backend-engineer` of yours, you get no `backend-engineer` beside it, and with a
  `code-reviewer` no `pr-reviewer`. An agent in your own `~/.claude/agents/` counts too, because one of the project with the same name would
  hide it. It only stops `init` from adding ours. It removes none that is there for the others in the project.
- **`init` says what it found,** and `frugly init --dry-run` shows it before anything is written.
- **It can be wrong,** because it does not read your code. Then change it:

```bash
frugly suggest                                     # the whole list; * marks the ones for this project
frugly set engineers auto,ai-engineer              # one more
frugly set engineers auto,-product-analyst         # one less
frugly set engineers debugger,pr-reviewer          # only these
frugly set engineers all                           # all twenty
frugly set engineers off                           # none
frugly set engineers default                       # by the project again
```

`frugly init --agents <the same words>` does this during the setup. The choice is in `.frugly.json`, so everybody in the project has it.

The files go to `.claude/agents/`, and with `--platform claude,agents` also to `.codex/agents/`. When the
[generator source](configuration.md#generator-source) exists, or with `--rules`, they go there once and `frugly generate` writes both.
Each one is then a line in `CLAUDE.md`. When that file would get longer than `generate.root_line_cap`, `init` adds no new engineers and says so.

**Your project generates its subagents?** When a file in `.claude/agents/` or `.codex/agents/` has a banner such as `GENERATED FILE`,
frugly writes nothing into that folder, because your generator would not know the new files. `init` names the engineers that fit, and
`frugly show debugger` prints one for your source. From then on it is yours: an update of frugly does not change it. See
[integration](integration.md#your-project-generates-these-files).

## They use our skills

An engineer knows which [skill](skills.md) belongs to its work: `database-engineer` takes `database-changes`, and `ui-ux-engineer` takes
`design-styles`. When the task fits, it runs `frugly skill database-changes` and follows that.

`pr-reviewer` works the other way round: the skill [`pr-review`](skills.md#comes-with-the-plugin) gets the pull request, starts this engineer to read it, and talks to you
about what to post. The skill comes with the plugin. Your project gets the engineer, and its newer text, from `frugly init`.

**You do not have to add the skill first.** The command prints the version of your project when there is one, and else ours. Nothing is added
to the project, so no other session pays for it. `change-workflow` and `project-notes` hold what only your project knows, so engineers use
them when you have [added](skills.md) them.

In our test `database-engineer` got its skill in 4 of 4 runs. In a small review and a small new route, the engineers decided that they needed none.

## After an update of frugly

An [automatic update](installation.md#automatic-updates) brings the new engineers to your computer, and changes no project. At your first message in
a project, the agent does what you asked, then tells you in one line what is new and asks whether to run `frugly init`. It asks once for each
version, and all worktrees of a repository count as one project. We leave this to you because the files belong to everybody in the project.

`init` then adds new engineers that fit, brings newer text into those that nobody changed, and removes unchanged ones that do not fit any more. **What
you changed stays.** The last line of each file shows frugly which ones those are. When the engineers are from a newer
frugly, an older one leaves them, the rules and the hooks as they are, and asks you to update. It knows this from the engineers, so not in a project without
them. When the setting names an engineer that your frugly does not know, commands stop with an error and change nothing, and the hooks ignore that name.

With [a copy in the repository](installation.md#a-copy-in-the-repository), replace that copy first. `init` and `doctor` say so when it is older.

The question comes in Claude Code only. In Codex, run `frugly init` yourself after an [update](installation.md#update).

## Who picks them

The assistant does, when a task needs one. You can also ask: "let the security-reviewer look at this".

- **Nothing loads before it is needed.** A session sees one line for each engineer that is installed, about 40 tokens. The full text
  loads only in the subagent that starts. That is why a project gets the ones that it needs, and not all twenty.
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

The files are yours: frugly never writes over a change. Add what your project needs, and keep them short. Two things are worth adding:

- **A browser tool** for `ui-ux-engineer`, so that it can look at the screen, such as `mcp__playwright` in its `tools` line.
- **Your own rules** that only this role needs. What everybody needs belongs in `CLAUDE.md`.

## What we measured

The [numbers](measurements.md#the-engineers) in short: 63% fewer tokens than the built-in subagent, with results that were as good. These were
small jobs with Claude Haiku. Only `pr-reviewer`, `backend-engineer` and `database-engineer` were tested in work. `pr-reviewer` also
asks [what the branch reaches](search.md#what-a-branch-reaches) when `frugly graph` is there, and names [what a change promises and does not do](measurements.md#a-promise-that-the-code-does-not-keep). The files for Codex are checked for their form, and
were not tried in Codex.
