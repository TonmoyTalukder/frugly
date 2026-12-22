# <img src="site/assets/logo.svg" alt="" width="56" height="56" align="absmiddle"> frugly

Keeps coding-agent sessions small. Every model call sends the whole conversation again, so routine
output and stale context are paid for many times. frugly removes them, and keeps your agent
rules in one place.

> **Beta: version 0.1.0-beta.1.** It is installed from GitHub; there is no PyPI package yet. Settings and commands can
> still change. Each project keeps a file with findings that you can share: see [beta feedback](docs/beta.md).

| Part | What it does |
|---|---|
| **Compaction gate** | Automatic compaction waits while a test, build or lint run is failing, also when its output went through `tail` or `grep`, or while the agent is almost done. It never waits until the context is full |
| **Output trim** | Hides passing-test, lint and log noise after a command ran. Saves the full output to a file |
| **Idle rule** | After the prompt cache expired on a large context, suggests `/compact` before the next message |
| **Recap** | After a compaction, gives the agent the branch, commits and changed files again. In Codex, the failing check too |
| **Generator** | Renders one source of rules, skills and agents for Claude Code and Codex, with size limits |
| **Starter skills** | Optional. A task table that sends the agent to the right files, checks and skills, filled in from your repository |
| **Findings** | For the beta: logs what the hooks did in `.frugly/findings.md`, without your code or commands. You decide whether to share it |
| **Measure** | Compares token use before and after a date, from the transcripts on your machine |

It is plain Python 3.10+ with no dependencies, and makes no network calls.

## Install

You need Python 3.10 or later and Git, on Linux or macOS. **1. Install it**, in one of these ways:

| For | Command |
|---|---|
| You, in every project | `pipx install git+https://github.com/TonmoyTalukder/frugly` |
| The same, with uv | `uv tool install git+https://github.com/TonmoyTalukder/frugly` |
| Claude Code only, as a plugin | `/plugin install frugly --marketplace TonmoyTalukder/frugly` |
| A whole team, with nothing to install | [Put a copy in the repository](docs/installation.md#a-copy-in-the-repository) |

**2. Set up a project.** The first command only shows the changes:

```bash
cd your-project
frugly init --dry-run
frugly init
frugly doctor
```

**3. Start a new session** of your assistant in the project. The hooks run from then on.

`init` finds the toolchains in every folder of the project and writes `.frugly.json`, the hooks in
`.claude/settings.json`, and a marked rules block in `CLAUDE.md`. For the beta it also creates
`.frugly/findings.md`, which Git ignores. Your other settings and text stay, and
each changed file gets a backup. `frugly uninstall` takes the hooks and the rules out again.

[Installation](docs/installation.md) has every method, updating and removing.
[Integration](docs/integration.md) shows how to fit it to a Go, Next.js, Java, Python, Laravel or any other
project, a monorepo, CI and a team.

## Documentation

The same pages are on the website: <https://tonmoytalukder.github.io/frugly/>. There you also find
[How frugly is designed](https://tonmoytalukder.github.io/frugly/architecture.html): the problem, the decisions and
what each one costs.

| Page | What is in it |
|---|---|
| [Installation](docs/installation.md) | Every install method, a copy in the repository, updating, removing |
| [Integration](docs/integration.md) | Adding it to a project, by toolchain; monorepos, containers, CI, teams |
| [Configuration](docs/configuration.md) | Every key of `.frugly.json`, trim profiles, starter skills, the generator |
| [Troubleshooting](docs/troubleshooting.md) | Common problems and fixes |
| [Beta feedback](docs/beta.md) | The findings file: what is in it, how to add a note, how to share it |
| [Security](SECURITY.md) | What it can do on your machine, and what limits it |
| [Contributing](CONTRIBUTING.md) | Tests and rules for a change |

## What each assistant gets

| | Rules | Skills and agents | Hooks |
|---|---|---|---|
| Claude Code | `CLAUDE.md` | yes | yes |
| Codex | `AGENTS.md` | yes | idle rule and recap |
| Other tools that read `AGENTS.md` | `AGENTS.md` | no | no |
| Gemini CLI | `GEMINI.md` | no | no |

Choose with `frugly init --platform claude,agents,gemini`. Without `--platform`, `init` keeps to what
is set up already, or starts with Claude Code.

For Codex, `init` writes `.codex/hooks.json`. Codex runs a new or changed hook only after you trust it:
open Codex in the repository and enter `/hooks`. Two parts stay out on purpose:

- **The gate.** When a hook stops a compaction, Codex ends the whole turn. So compaction runs, and the
  recap then names the check that was failing, with the end of its output.
- **The output trim.** A Codex hook can only reject an output, not shorten it.

## Toolchains

Presets: `go`, `node`, `python`, `rust`, `make` (and `just`), `java` (Gradle, Maven), `dotnet`, `ruby`,
`php` and `docker`. Each one tells the gate which commands are checks and what a failure looks like.
`go`, `node`, `python`, `rust` and `docker` trim output too. Add your own commands in
`.frugly.json`; see [configuration](docs/configuration.md).

## One source for rules

```bash
frugly init --rules     # creates agent-system/
frugly generate         # writes CLAUDE.md, AGENTS.md, skills and agents
frugly generate --check # for CI: fails when a generated file differs
```

`generate` does not replace a file you wrote by hand unless you add `--force`, and then it keeps a backup.
A file that holds only the rules block of `init` counts as its own. It stops at a value in the source that
it cannot read, and names the keys that only Claude Code gets and those that nothing uses.

## Starter skills

What each skill does, with an example and its full text:
<https://tonmoytalukder.github.io/frugly/skills.html>.

```bash
frugly init --skills
```

This adds three short skills, for any language and framework:

| Skill | What it does |
|---|---|
| `change-workflow` | The entry point for an edit. Its table says, for each kind of task, where to look, what else to update and how to prove it |
| `ask-first` | Asks about choices that are hard to undo before any code is written |
| `project-notes` | A place for lessons and decisions that the code does not show. It starts empty |

Five more are optional. Add the ones that fit, such as `init --skills api-changes,database-changes`, or
all of them with `--skills all`:

| Skill | For |
|---|---|
| `spec-and-plan` | Designing a system, and work that needs a written spec or plan |
| `database-changes` | Tables, migrations, seed data, and lists that must not run a query per row |
| `api-changes` | Routes, fields, errors and events that other code depends on |
| `access-and-security` | Who may do what, on which records; sign-in, files, exports |
| `design-styles` | Ten visual styles, from skeuomorphism to spatial UI: where each fits, and what goes wrong |

The table starts empty, because a general one would say nothing about your project. Run
`/frugly-setup` in Claude Code. It reads your CI configuration, build files and git history, shows
you a draft, and saves it only when you agree. Claude Code then asks for permission to write in `.claude/`. `frugly doctor` warns when the table names a file or
a skill that no longer exists. See [configuration](docs/configuration.md#starter-skills).

### Skills by others

`/frugly-setup` names the optional skills that fit, and looks at whether a well-known skill or plugin fits the project, such as
`frontend-design` for a project with its own screens. It suggests at
most two, with the reason, the licence and the install command. You install them; frugly never does.
The table then names them only in the rows where they help. `frugly suggest` prints the list, and
[configuration](docs/configuration.md#skills-by-others) explains it.

### What they change

This compares the optional starter skills only, off and on. It is not a test of frugly's token saving, which is
[below](#does-it-save-tokens). The skills make work more complete, at a small extra cost. Six small tasks in Go, Python,
PHP and Java projects, six runs each (Claude Sonnet, December 2026):

| | Skills off | Skills on |
|---|---|---|
| Runs with nothing missing | 28 of 36 | 36 of 36 |
| Tokens per run, on average | 207,000 | 215,000 (+4%) |
| Cost per run | $0.088 | $0.097 (+11%) |
| Time per run | 22 s | 29 s |

The code worked in both groups wherever it could run. What was missing was a regression test in one
task (6 runs) and a README entry in another (2 runs). In three more requests that left a choice open
that is hard to undo, the agent with the skills asked first each time, and the one without them never
did. The projects were small, three of them were made for this test, and the PHP and Java code could
not be run. Codex was not tested.

The optional skills were tested on one small order system, written once in Python and once in JavaScript, and
on pages in all ten styles. For the order system, both sides had the starter skills. Each number is the runs that
got it right:

| Skill | What was checked | Sonnet without | Sonnet with | Haiku without | Haiku with |
|---|---|---|---|---|---|
| `database-changes` | A new unique rule works on old data with duplicates | 0 of 6 | 6 of 6 | 0 of 10 | 5 of 10 |
| `database-changes` | A changed list gets a test that counts its queries | 0 of 8 | 5 of 8 | 0 of 6 | 2 of 4 |
| `api-changes` | A replaced field stays for old clients | 6 of 6 | 6 of 6 | 2 of 6 | 6 of 6 |
| `access-and-security` | Names cannot become formulas in an export | 7 of 8 | 8 of 8 | 0 of 8 | 6 of 6 |
| `design-styles` | A switch that is off can be seen | 15 of 20 | 19 of 20 | | |

In 12 blind comparisons of design documents, the one written with the design section of `spec-and-plan` won each
time. The judges were asked about limits, failure and alternatives, which that section also asks for.

`api-changes` and `access-and-security` made almost no difference for Sonnet: it passed nearly all of those checks
alone. They help a smaller model, such as one that you use for subagents. The optional skills raised the cost of a
Sonnet run by about a fifth. Two rules in `database-changes` were sharpened after these runs showed misses. With the
present text, all 6 runs on old data and all 6 runs on a changed list got it right.

## Does it save tokens?

Measure it on your own work:

```bash
frugly measure --split 2026-10-03
```

An earlier internal version was measured this way on one developer's machine, in three projects.
Tokens per model call were 47% to 54% lower after it. The work before and after was different, and a
closer look at the same sessions shows where the effect probably came from:

- **Compacting at 300k tokens** instead of close to the window. This is one Claude Code setting,
  `autoCompactWindow`, which `init` writes. The gate makes it safe to use while you debug.
- **Not the output trim.** Agents often pipe test output through `tail` already. Of 704 matching
  runs from before the trim, it would have shortened 2.
- **Not large reads.** Cutting every long command output at 12,000 characters would remove at most 2%
  of the tool text that is sent again. The option `limit.max_chars` exists, but it is off.

## Privacy

Everything stays on your machine. frugly makes no network calls, and sends no usage data.

As a Claude Code plugin it runs these hooks, each with `python3` and the files of the plugin:

| Hook | What it reads | What it keeps |
|---|---|---|
| After a Bash command | The command and its output | The full text of an output that it shortened |
| Before automatic compaction | The transcript of the session | The size of the context window, which model call it postponed, and since when |
| When you send a message | The message and the transcript | When it last suggested `/compact` |
| After a compaction | The branch, the last commits and the changed files, from `git` | Nothing |

- Saved output can hold what your command printed, secrets included. Only your user can read the files.
  They are in the scratch folder of the session, or in `~/.cache/frugly`. There, old files are removed after 7 days,
  the next time that frugly saves one. `trim.save_full_output` turns saving off.
- In a project with a `.frugly.json`, each hook also adds a row to `.frugly/findings.md`: numbers and fixed words, with no
  commands, output, file names or branches. Git ignores it. `findings` in `.frugly.json` turns it off;
  [beta feedback](docs/beta.md) shows every kind of row.
- `measure` reads the transcripts on your machine when you run it, and prints totals.
- `init`, `generate` and `uninstall` change files of a project only when someone runs them.

To delete what frugly kept, delete `~/.cache/frugly`, and `.frugly` in each project. [Security](SECURITY.md) lists the risks and their limits.

## Limits

- Claude Code lets a hook replace the output of a successful command only. A failing test run
  reaches the agent whole.
- Behind a pipe the exit status is lost, so the gate reads the output. For a tool it does not know, it
  looks for general signs of a failure or a pass. When it finds neither, the result before that one
  still counts. If your tool has an unusual format, add its pattern to `failures`.
- Codex does not say how long its prompt cache lasts. The idle rule uses 30 minutes, taken from a small
  number of pauses in past sessions. Set `idle.seconds` to change it.
- The Codex hooks were tested with Codex 0.147 and a stand-in for the model, not with a paid session.
- claude.ai and Cowork do not install plugins that have a `bin/` folder.
- Windows is not tested.

Ideas that are not built yet are in [docs/todo.md](docs/todo.md).

## Author

Made by [Tonmoy Talukder](https://www.tonmoytalukder.com/), [@TonmoyTalukder](https://github.com/TonmoyTalukder) on GitHub.

## License

frugly is licensed under the [Apache License, Version 2.0](LICENSE); see [NOTICE](NOTICE). It is an
independent project, not affiliated with Anthropic, OpenAI or Google.
