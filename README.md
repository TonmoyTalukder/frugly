# <img src="site/assets/logo.svg" alt="" width="56" height="56" align="absmiddle"> frugly

Keeps coding-agent sessions small. Every model call sends the whole conversation again, so old
text is paid for many times. frugly keeps it small, takes the agent to the right code, and keeps your agent
rules in one place. For Claude Code, and in part for Codex.

> **Beta: version 0.1.0-beta.12.** It is installed from GitHub; there is no PyPI package yet. Settings and commands can
> still change. Each project keeps a file with findings that you can share: see [beta feedback](docs/beta.md).

## What it does

| Part | What it does |
|---|---|
| **Gate** | Lets automatic compaction wait while a check is failing or the agent is almost done, but never until the context is full |
| **Idle rule** | After a long pause on a large context, suggests `/compact` before the next message |
| **Subagents** | Before an old subagent is used again after its cache is gone, lets the main agent choose a new one. When a subagent [waits too long in one step](docs/subagents.md#when-one-waits), it is told before its cache is lost. `frugly agents` shows what subagents cost and [makes them start smaller](docs/subagents.md) |
| **The map** | One skill holds a table: for each kind of task, the exact files, the skills and the checks. frugly gives the agent the row that fits your message, so it [goes there without a search](docs/search.md#the-map) |
| **Knowledge graph** | When the map is not enough, in a large project or a long search, frugly also asks a graph of your code and documents, and gives the agent the exact lines. [It chooses by itself](docs/search.md#map-or-graph). You can ask too: `frugly graph <name>`, [what your branch reaches](docs/search.md#what-a-branch-reaches): `frugly graph --diff`, or [look at it](docs/search.md#the-picture): `frugly graph --view`. It also follows a request [from the frontend to the backend](docs/search.md#frontend-and-backend), and [shows the calls that it could not link](docs/search.md#ask-the-graph-yourself). Other assistants can ask it [over MCP](docs/search.md#other-assistants) |
| **Documents** | On request: reads PDF and Word files, images and videos once, and then gives the agent only the page it needs. A subagent can link [their ideas](docs/documents.md#ideas-in-a-document) to the code. [How to add one](docs/documents.md) |
| **End of a stage** | After a commit or a passing check in a large session, tells you what is cheaper: [`/compact` or a new session](docs/configuration.md#the-end-of-a-stage) |
| **Recap** | After a compaction, gives the agent the branch, commits and changed files again |
| **Generator** | Writes the rules, skills and agents for each assistant from one source |
| **Engineers** | Your project gets [its own team](docs/engineers.md): subagents with one job each, from `software-architect` to `pr-reviewer`. `init` adds the ones that fit the project, and the assistant starts one only when a task needs it. In small tests they used 63% fewer tokens than the built-in subagent |
| **PR reviewer** | Say "review pull request 42": [the skill](docs/skills.md#comes-with-the-plugin) checks what the change promises, finds the faults with their lines, and posts comments only after your yes. It comes with the plugin |
| **Starter skills** | Optional steps for safer changes, for any language and framework |

Codex gets the graph, help in a long search, the idle rule and the recap, but [not the gate and the help for subagents](docs/integration.md#what-each-assistant-gets).

## Install

You need Python 3.10 or later and Git, on Linux or macOS. There are no other dependencies.

**1. Install it**, in one of these ways:

| For | Command |
|---|---|
| You, in every project | `pipx install git+https://github.com/TonmoyTalukder/frugly` |
| The same, with uv | `uv tool install git+https://github.com/TonmoyTalukder/frugly` |
| Claude Code only, as a plugin | `/plugin install frugly --marketplace TonmoyTalukder/frugly` |
| A whole team, with nothing to install | [Put a copy in the repository](docs/installation.md#a-copy-in-the-repository) |

For Codex, there is [a plugin too](docs/installation.md#codex-plugin). **Then enter `/hooks` in Codex and trust the hooks:** it skips them until you do.

The Claude Code plugin's command works inside Claude Code only, until `init` adds it to your own terminal. So with the plugin, ask
Claude Code to do the first setup: *"Set up frugly in this repository. Show me the dry run first."*

**2. Set up a project.** It also adds the [engineers](docs/engineers.md) that fit. The first command only shows the changes:

```bash
frugly init --dry-run
frugly init
frugly doctor
```

**3. Give the agent [the map](docs/search.md#the-map).** This adds the skill with the table. Then `/frugly-setup` in Claude Code
fills it in from your project, and asks you before it saves:

```bash
frugly init --skills
```

**4. Start a new session** of your assistant in the project. The hooks run from then on.

**5. Optional: automatic updates** of the Claude Code plugin, with `frugly auto-update on`.
For pipx, uv and Codex, [update by hand](docs/installation.md#update).

**6. Optional: change the settings** from the terminal. [Commands](docs/commands.md) lists every command:

```bash
frugly set                  # show every setting
frugly compact-window 250k  # when Claude Code compacts; the default is 300k
frugly set findings off     # change any other setting
```

Your own settings and text stay, and `init` keeps a backup of each file it changes. `frugly uninstall` takes the hooks and
the rules out again.

## Does it save tokens?

**A little, and less than we hoped.** In the sessions of one developer, compacting near 300k tokens instead of 400k is worth
about 4% to 9% of the cost, in a calculation. The graph of that time saved nothing there, and neither did hiding routine output, so [that part is gone](docs/measurements.md#hiding-routine-output). In a small test, [the map](docs/measurements.md#the-map) lowered the cost of a question by 17%.
In another one, the new graph lowered the cost of ["what does this change reach?"](docs/measurements.md#what-does-a-change-reach) by 59%, and that of simple questions not at all.
In [a test next to Graphify](docs/measurements.md#next-to-graphify), twelve such questions cost 43% less than without a graph, and no answer had a wrong file. Without an agent, frugly
named every file that uses a name for [1,200 of 1,200 names](docs/measurements.md#three-graphs-side-by-side), and Graphify for 1,194. The gate and
the skills protect the work, and do not save tokens. [What we measured](docs/measurements.md#in-real-use) also says where the cost really was.

An earlier internal version came with 47% to 54% fewer tokens per model call, in three projects of one developer. The
work before and after was different, so take that as a hint. Most of it probably came from compacting earlier, which
the gate makes safe. Newer Claude Code versions compact earlier by themselves, so expect less today:
[the comparison](docs/comparison.md) says what frugly still adds. [Measurements](docs/measurements.md) has the details. Measure your own work with
`frugly measure --split YYYY-MM-DD`. It [compares each model with itself](docs/measurements.md#compare-before-and-after).

## Privacy

Everything stays on your machine. frugly makes no network calls by itself, and sends no usage data.
[Privacy](docs/privacy.md) says what each hook reads and keeps.

## Documentation

Also on the website: <https://tonmoytalukder.github.io/frugly/>.

| Page | What is in it |
|---|---|
| [Installation](docs/installation.md) | Every install method, updating, removing |
| [Integration](docs/integration.md) | Go, Next.js, Java, Python, Laravel and others; monorepos, CI, teams |
| [Commands](docs/commands.md) | Every command and its options |
| [Configuration](docs/configuration.md) | Every setting, the compaction window, how a check is found, the generator |
| [Engineers](docs/engineers.md) | Twenty subagents for a software team, and several of them at once |
| [Subagents](docs/subagents.md) | What they cost, a smaller start, and the choice before an old one is used again |
| [How the agent finds code](docs/search.md) | The map, the knowledge graph, and how frugly changes between them |
| [Comparison](docs/comparison.md) | Claude Code by itself and with frugly; RTK and Graphify, with a test of both graphs |
| [Skills](docs/skills.md) | The starter skills, and skills by others |
| [Troubleshooting](docs/troubleshooting.md) | Common problems, and the known limits |
| [How it is designed](https://tonmoytalukder.github.io/frugly/architecture.html) | The problem, the decisions and what each one costs |

[All pages](docs/README.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Author and license

Made by [Tonmoy Talukder](https://www.tonmoytalukder.com/), [@TonmoyTalukder](https://github.com/TonmoyTalukder) on GitHub.
Licensed under the [Apache License, Version 2.0](LICENSE); see [NOTICE](NOTICE). An independent project, not affiliated
with Anthropic, OpenAI or Google.
