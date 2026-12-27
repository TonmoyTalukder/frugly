# Comparison

What Claude Code does by itself, what frugly adds, and when another tool fits better. Checked on 23 December 2026
in the documentation of each tool. The [test of both graphs](#the-two-graphs-with-an-agent) is from 24 December, and the one [without an agent](#three-graphs-of-the-same-projects) from 27 December 2026. They all change quickly, so look there too.

## Claude Code by itself, and with frugly

Newer versions of Claude Code do some of this work themselves. This table says where frugly still makes a difference.

| In a session | Claude Code by itself | With frugly | Difference |
|---|---|---|---|
| The context fills up while a test fails | It compacts at its limit. Its documentation names no wait for a failing check | Compaction waits until the check passes, but never until the context is full | **New** |
| Tests pass and print a lot | The agent gets all of it, up to about 30,000 characters. Longer output goes to a file | The agent gets one line. The full output is in a file | **New**, but it saved nothing in our own sessions, where the agent already shortens output with `tail` |
| When it compacts | Near 400k tokens on current models with a 1M window. `/autocompact` changes it | Near 300k tokens. `frugly compact-window` changes it | **Small**: [about 4% to 9% of the cost](measurements.md#the-compaction-window) in a calculation |
| You come back after a break | From 200k tokens it compacts by itself after about an hour, if the computer stayed awake and the session has the one-hour prompt cache | From 150k tokens it holds your message once and suggests `/compact`. It stays quiet when Claude Code compacts by itself | **Small** in Claude Code, **new** in Codex |
| After a compaction | The agent gets a summary, `CLAUDE.md` and a fresh Git status | The agent gets the branch, the last commits, the changed files and your changed plan files | **About the same** |
| A task goes to a subagent | The built-in one starts with 26,000 tokens in our test, because it loads every tool | An [engineer](engineers.md) that fits the project starts with 7,000, and returns a short report | **New** |
| An old subagent gets a new message | It is sent. After five minutes its cache is gone, and the whole context is written again | It is held once, and the main agent chooses: a new subagent, or send it again | **New** |
| The agent looks for code | It searches for names and reads files | [A map and a graph](search.md). One skill names the exact files for each kind of task. In a large project, or when searches get long, frugly also asks a graph of the code by itself | **New**. In long searches the graph saved nothing in our test. For [what a change reaches](measurements.md#next-to-graphify) it did |
| You ask what a change or a branch can break | It searches for each name and reads | [`frugly graph --diff`](search.md#what-a-branch-reaches) lists the places and the tests, also [in the other repository](search.md#frontend-and-backend) | **New** |
| The work is complete at the end | It depends on your prompt and your own skills | [Optional skills](skills.md) for tests, stored data, access, interfaces and design. With the starter skills 36 of 36 test runs had nothing missing, without them 28 of 36 | **New**, at about 4% more tokens for the starter skills |
| One set of rules for two assistants | It reads `AGENTS.md` when the project has no `CLAUDE.md` | It writes both from one source, with size limits, and skills and agents too | **New** when you use skills or agents in both |
| Seeing whether it helped | `/usage` shows what you use now | `frugly measure` compares your sessions before and after a date | **New** |

If you use the newest Claude Code, never debug in long sessions and use one assistant, frugly adds little for you.

Sources: [when Claude Code compacts](https://code.claude.com/docs/en/model-config#default-auto-compact-thresholds),
[idle compaction](https://code.claude.com/docs/en/settings-reference#idlecompaction),
[what survives a compaction](https://code.claude.com/docs/en/context-window#what-survives-compaction),
[output limits](https://code.claude.com/docs/en/tools-reference) and
[`AGENTS.md`](https://code.claude.com/docs/en/memory).

## frugly, RTK and Graphify

All three can save tokens, but they solve different problems.

| | frugly | [RTK](https://github.com/rtk-ai/rtk) | [Graphify](https://github.com/Graphify-Labs/graphify) |
|---|---|---|---|
| Pick it when | You work in long sessions, in a small or a large codebase | Your agent runs many commands with long output | You want an agent to link the ideas in code, documents, images and videos |
| What it works on | The conversation: when it is compacted, and what stays in it | The output of commands | How the agent finds code |
| Shortens command output | Passing checks in Go, Node, Python and Rust, and container logs | **More than 100 commands** | Not its purpose |
| What it can search | Code and Markdown. PDF, Word, images and videos [when you add them](documents.md) | Not its purpose | Code, documents, images and videos, whose ideas a model links |
| Lets compaction wait for a failing check | **Yes** | Not documented | Not documented |
| How the agent finds code | **It opens [a map](#how-the-agent-finds-code) first. When that is not enough, a knowledge graph helps too,** by itself | Normal search, with shorter output | **It asks a knowledge graph** |
| How it reads code | Patterns, or [a real parser](search.md#a-real-parser) after one command, for 33 kinds of files | Not its purpose | A real parser, for about 40 languages |
| Links a frontend to its backend | [**The requests to the routes**](search.md#frontend-and-backend), also of another repository | Not its purpose | Merges the graphs of several repositories |
| Compares its answer with a text search | [**Yes**](search.md#ask-the-graph-yourself), and shows the calls without a link | Not its purpose | **Yes**, in its command `callers` |
| Shows what a branch reaches | [**The functions, files and tests**](search.md#what-a-branch-reaches) | Not its purpose | For open pull requests on GitHub: the areas of the graph that they touch, and the number of places |
| Offers its graph over MCP | [Yes](search.md#other-assistants) | Not its purpose | Yes |
| Pages and call diagrams | [Yes, from the code only](search.md#pages-and-drawings) | Not its purpose | Yes |
| Picture of the graph | [Yes](search.md#the-picture) | Not its purpose | **Yes** |
| Skills for complete work | **Ten, for any language**. [What they changed in tests](measurements.md#what-the-skills-change) | Not its purpose | One, for asking its graph |
| Rules for several assistants from one source | **Yes** | Not documented | Not documented |
| Assistants | Claude Code, and Codex in part | **18** | **More than 20** |
| Windows | Not tested | **Yes** | **Yes** |
| Usage data | None | Off until you turn it on | None in the open-source tool |
| License | Apache 2.0 | Apache 2.0, and BUSL 1.1 for some parts | Apache 2.0 and MIT |
| How far it is | A beta, by one developer | Widely used | Widely used, with a company and a hosted product |

- **RTK shortens much more output than frugly.** If that is your problem, use RTK. The two were not tested together.
- **Graphify answers questions that frugly does not.** We tried it in four private repositories, in 143
  runs. It did not lower the tokens there, and it did best on questions that need ten or more look-ups. Your codebase
  can give another result. [The numbers](measurements.md#asking-a-graph-first).

## How the agent finds code

| | How it works | What it costs |
|---|---|---|
| **Claude Code by itself** | It searches for a name, opens the files that come up, and repeats that | Nothing to build. A long search stays in the conversation |
| **frugly** | The agent loads one skill. Its table is a map: it names the exact files for this kind of task. In a large codebase, or when searches cost many tokens, frugly [changes to its knowledge graph by itself](search.md#map-or-graph): after five look-ups in a row, the agent gets up to four exact places with their lines | The map must be filled in once: `/frugly-setup` drafts it. The graph takes seconds to build, in the background. Counting adds about 0.1 seconds to each step, in Claude Code only |
| **Graphify** | It builds a knowledge graph of the code, and the agent asks the graph before it searches | A graph to build and keep up to date. Strong for questions across many files |

Why frugly does not start with its graph: in our test of Graphify, an agent that had to use the graph first sent 13% more
tokens in one repository and 55% more in the other three, and its answers were not better. On questions that need ten or
more look-ups it was between 17% fewer and 3% more. So the map comes first, and the graph
helps only when a search gets long. In our test with short questions and no map, that help saved nothing with Claude Sonnet and
Claude Haiku. The new graph did in [a small test](measurements.md#what-does-a-change-reach) with one kind of question. So frugly compares in your own project, and goes back to the map when the graph clearly costs more there.
[All the numbers](measurements.md#search-and-the-knowledge-graph).

### Three graphs of the same projects

On 27 December 2026 we built three graphs of five projects in TypeScript and JavaScript, and asked each the same 300 new questions, without an agent:

| | frugly 0.1.0-beta.9 | frugly 0.1.0-beta.10 | Graphify 0.9.134 | Best |
|---|---|---|---|---|
| "What uses this?": answers with every file, of 300 | 277 | **300** | 298 | beta.10 |
| Extra files that do not import the name | 28 | 2 | **1** | Graphify |
| Letters in all answers | 117,460 | **112,830** | 178,527 | beta.10 |
| Time for one answer | **0.3 s** | 0.4 s | 1.7 s | beta.9 |
| Imports found, of 38,833 | **38,830** | **38,830** | 38,694 | both frugly |
| Links to components and functions | 98.9% and 98.4% | **99.9% and 99.1%** | 96.5% and 96.8% | beta.10 |
| Files in an area with one clear feature | 61% | **76%** | 50% | beta.10 |
| First build of all five projects | **89 s** | **90 s** | 176 s | both frugly |

The answers of both tools are almost equally complete. frugly is shorter and faster, and its areas follow the features more often. In two of the projects, though, the areas of beta.9 were better.
[All rows, and how to read them](measurements.md#three-graphs-side-by-side).

### The two graphs with an agent

On 24 December 2026 Claude Haiku answered twelve new questions with frugly 0.1.0-beta.9, with Graphify 0.9.133 and without a graph, one run each:

| | No graph | frugly | Graphify |
|---|---|---|---|
| What does a change reach? (6 questions) | $0.0119 | **$0.0079** (−34%) | $0.0126 (+5%) |
| What does a branch reach? (2) | $0.0222 | **$0.0054** (−75%) | $0.0186 (−16%) |
| A change in the backend: which files of the frontend? (4) | $0.0105 | **$0.0080** (−24%) | $0.0173 (+65%) |
| **All twelve:** cost of one answer | $0.0132 | **$0.0075** (−43%) | $0.0151 (+15%) |
| Tokens for one answer | 442,000 | **195,000** (−56%) | 548,000 (+24%) |
| Time for one answer | 42 s | **21 s** (−51%) | 58 s (+36%) |
| Files found, of 96 that belong in the answers | 96 | 96 | 96 |
| Wrong files named | **0** | **0** | 6 |
| Answers without any mistake, of 12 | **12** | **12** | 11 |
| Without an agent: exactly right in Go, of 300 functions | – | **284** | 137 |
| Without an agent: exactly right in TypeScript, of 300 | – | **299** | 218 |
| Calls that the graph knows, in five projects | – | **95–99%** | 83–93% |
| Links that are right, in five projects | – | 99.1–99.8% | 99.0–99.9% |

**frugly was cheaper and faster, and named no wrong file.** Without an agent, Graphify named no wrong file either. But it often said that a name is ambiguous, and missed more files. Our first list of right
answers was too strict: it also counted files as wrong that do make the call. We wrote one of the two tools, and twelve questions are few.
[The whole test, and why you should read it with care](measurements.md#next-to-graphify).

Is something wrong or out of date here? [Report it](https://github.com/TonmoyTalukder/frugly/issues).
