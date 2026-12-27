# Subagents

A subagent has a context of its own, and it sends that again with each step, like the main thread. In a project that works
mostly with subagents they were [65% of the cost](measurements.md#in-real-use). frugly helps with four things: how large
they start, when an old one is used again, when one waits, and which model they run on. This is for Claude Code only.

## See what they cost

```bash
frugly agents
```

It reads the transcripts on your machine and shows, for each kind of subagent and each model: how often it ran, how many
tokens it started with, and its share of the cost of the project. Below that it says what you can change. The costs are
API prices of December 2026. A subscription counts in its own way.

Do you want ready ones? frugly has [twenty engineers](engineers.md) that start small.

## Make one start smaller

A subagent without a `tools` line in its file loads every tool, and the list of all your skills, before it does anything.
The same small subagent, started three times:

| `tools` line | Starts with |
|---|---|
| None | 34,100 tokens |
| `Bash, Glob, Grep, Read, Edit, Write, Skill` | 15,700 |
| `Bash, Glob, Grep, Read, Edit, Write` | 4,800 |

In real work, with a longer brief and a large `CLAUDE.md`, those without the line started with about 60,000 tokens and those
with it with about 19,000. frugly can write the line:

```bash
frugly agents --slim backend-engineer --dry-run   # only show it
frugly agents --slim backend-engineer
```

- It allows the basic tools, and those that this subagent used in at least one of ten runs in this project. It names the tools
  that it leaves out.
- **The subagent can use nothing else after that.** So look at the list first. To give your own:
  `frugly agents --slim NAME --tools 'Read, Grep, Bash, mcp__github'`.
- `Skill` brings the list of all skills with it. When a subagent always needs the same skills, name them in the `skills`
  lines of its file and leave `Skill` out.
- It works for the subagents in `.claude/agents` of the project. A built-in one, such as `general-purpose`, has no file.
  When `frugly generate` writes your files, it changes the source.
- To undo it, delete the line. A copy of the old file is beside it, with `.bak` at its end.

## Before an old one is used again

The prompt cache of a subagent lives for five minutes. A message after that writes its whole context to the cache again, and
the main agent does not see that. So frugly holds such a message once, and tells the main agent to choose:

- **Start a new subagent** with a short brief, when the work needs little of what the old one knows.
- **Send the same message again,** when it needs that. Then it goes through.

It does this only above 150,000 tokens, once for each pause, and not while the subagent still works. In a [calculation](measurements.md#when-a-new-subagent-is-cheaper) with
160 real cases, a new subagent was cheaper when it needed fewer than about 12 look-ups to know enough. So this is a choice, and
not a rule.

```bash
frugly set subagents.min_context 200k   # only for larger ones
frugly set subagents.warn off           # never
```

## When one waits

A subagent often waits for a long test run with `sleep`, and it knows that its cache lives for five minutes. So it keeps each wait
short, but sends several of them in one step. Claude Code runs loops one after the other, so three waits of 170 seconds take
more than eight minutes. The next call then writes the whole context to the cache again.

frugly holds the wait that would go over the limit, and tells the subagent to look at what is there already, and to wait again in
a new step. The work that it waits for goes on. It does this only:

- above 150,000 tokens, with the same settings as [the message before an old one](#before-an-old-one-is-used-again),
- for a command that waits: `sleep`, alone or in a loop. A long test run in the foreground always runs,
- for a call that had to wait for another one of its step. So a subagent cannot get stuck.

## The model

`frugly agents` shows which share of the cost is on Opus, and what the same tokens cost at the price of Sonnet. frugly does not
change the model by itself, because the answers can get worse, and we have not tested how much.

- For one subagent, write `model: sonnet` in its file.
- For all of them in a new project: `frugly init --subagent-model sonnet`.
- The main agent can name another model when it starts a subagent, and that wins. In one project nearly every run on Opus came
  from that, because a rule asked for it. So look at your own rules too.

## Does it help?

| Part | What we know |
|---|---|
| A smaller start | Measured: about 40,000 tokens less for each subagent. In one project that is up to 6% of its cost, by calculation |
| The choice before an old one is used again | A calculation: 0.4% of the cost in a project that works mostly with subagents, 0.1% in all projects, if the new subagent needs ten look-ups. If the main agent always sends again, it costs about 0.2% |
| The hint before a long wait | A calculation with real sessions from 22 to 27 December 2026: it would have stopped 43 of 47 losses. [About $45 saved for $4 of extra steps](measurements.md#waiting-in-one-step). It worked in one live test. What it saves in use was not measured yet |
| The rule "read narrow" | Measured with Claude Opus 5.6 on four real faults: [14% less for a task](measurements.md#large-reads) than with the older, shorter rule |
| Sonnet for Opus | The price is half. Whether the work stays as good was not tested |

`frugly measure --split YYYY-MM-DD` shows the average context of the subagents before and after a change, and [compares each model with itself](measurements.md#compare-before-and-after).
