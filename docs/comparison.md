# Comparison

What Claude Code does by itself, what frugly adds, and when another tool fits better. Checked on 23 December 2026
in the documentation of each tool. They all change quickly, so look there too.

## Claude Code by itself, and with frugly

Newer versions of Claude Code do some of this work themselves. This table says where frugly still makes a difference.

| In a session | Claude Code by itself | With frugly | Difference |
|---|---|---|---|
| The context fills up while a test fails | It compacts at its limit. Its documentation names no wait for a failing check | Compaction waits until the check passes, but never until the context is full | **New** |
| Tests pass and print a lot | The agent gets all of it, up to about 30,000 characters. Longer output goes to a file | The agent gets one line. The full output is in a file | **New**, but small when your agent already shortens output with `tail` |
| When it compacts | Near 400k tokens on current models with a 1M window. `/autocompact` changes it | At 300k tokens. `frugly compact-window` changes it | **Small** |
| You come back after a break | From 200k tokens it compacts by itself after about an hour, if the computer stayed awake and the session has the one-hour prompt cache | From 150k tokens it holds your message once and suggests `/compact` | **Small** in Claude Code, **new** in Codex |
| After a compaction | The agent gets a summary, `CLAUDE.md` and a fresh Git status | The agent gets the branch, the last commits, the changed files and your changed plan files | **About the same** |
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
| Pick it when | Your sessions get long, and you debug in them | Your agent runs many commands with long output | Your agent has to find its way in a large codebase |
| What it works on | The conversation: when it is compacted, and what stays in it | The output of commands | How the agent finds code |
| Shortens command output | Passing checks in Go, Node, Python and Rust, and container logs | **More than 100 commands** | Not its purpose |
| Lets compaction wait for a failing check | **Yes** | Not documented | Not documented |
| Answers questions about the code | No | No | **Yes, from a graph of the code** |
| Rules for several assistants from one source | **Yes** | Not documented | Not documented |
| Assistants | Claude Code, and Codex in part | **18** | **More than 20** |
| Windows | Not tested | **Yes** | **Yes** |
| Usage data | None | Off until you turn it on | None in the open-source tool |
| License | Apache 2.0 | Apache 2.0, and BUSL 1.1 for some parts | Apache 2.0 and MIT |
| How far it is | A beta, by one developer | Widely used | Widely used, with a company and a hosted product |

- **RTK shortens much more output than frugly.** If that is your problem, use RTK. The two were not tested together.
- **Graphify answers questions that frugly does not.** We tried it in four private repositories, in 143
  runs. It did not lower the tokens there, and it did best on questions that need ten or more look-ups. Your codebase
  can give another result. The numbers are in [Not built yet](todo.md#search-limit-then-a-code-graph).

Is something wrong or out of date here? [Report it](https://github.com/TonmoyTalukder/frugly/issues).
