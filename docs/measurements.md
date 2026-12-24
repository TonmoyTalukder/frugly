# Measurements

## Does it save tokens?

Measure it on your own work:

```bash
frugly measure --split 2026-10-03
```

An earlier internal version was measured this way on one developer's machine, in three projects.
Tokens per model call were 47% to 54% lower after it. The work before and after was different, and a
closer look at the same sessions shows where the effect probably came from:

- **Compacting at 300k tokens** instead of close to the window. This is one Claude Code setting,
  `autoCompactWindow`, which `init` writes and [`frugly compact-window`](configuration.md#the-compaction-window) changes. The gate makes it safe to use while you debug.
  Since version 2.1.334, Claude Code compacts near 400k tokens by itself on current models with a 1M window. So
  **expect a smaller difference today**. It was not measured again since.
- **Not the output trim.** Agents often pipe test output through `tail` already. Of 704 matching
  runs from before the trim, it would have shortened 2.
- **Not large reads, with the models of that time.** Cutting every long command output at 12,000 characters would have removed
  at most 2% of the tool text that is sent again. With Claude Opus 5.6 [this is different](#large-reads).

### In real use

In December 2026 we looked at all the Claude Code sessions of one developer: 179,591 model calls in 1,004 sessions, most
of them from before frugly. The costs are API prices for each model. A subscription counts in its own way.

| Part of frugly | What it saves there |
|---|---|
| Compacting near 300k tokens | About 4% to 9% against Claude Code's own limit near 400k. A calculation, see below |
| Trim | Nothing. Of 26,699 test, build and lint runs, the agent had put 24,760 through a pipe already. The trim would have changed 32 outputs |
| Gate | Nothing. It protects the work while a check fails, and a session that waits gets larger. A check was failing at 112 of 804 automatic compactions |
| Idle rule | Little. It speaks after the cache is lost, and then most of the cost is there already |
| Search help and the knowledge graph | [Nothing](#search-and-the-knowledge-graph) |
| Starter skills | They [cost a little more](#what-the-skills-change), for more complete work |

Where the cost was, in one project that works mostly with subagents (69,600 calls):

- **Subagents were 65% of the cost**, and 73% of the calls. frugly now has [a part for them](subagents.md), which came from
  these numbers.
- **Starting size.** A subagent began with about 60,000 tokens before it did anything. Carrying that along
  through every step was 11% of the cost.
- **Subagents that were used again after more than 5 minutes.** Their cache was gone, so about 170,000 tokens were written
  again each time: 4% of the cost.
- **One look-up for each step.** 86% of the calls of subagents used one tool only. Each step reads the whole context again.

Since then, cache reads became cheaper: on the newest Opus and Sonnet models they cost 5% of the input price, and before
10%. So old text in the context costs less than it did, and writing a lost cache again weighs more.

### When a new subagent is cheaper

160 times, a message went to a subagent with more than 150,000 tokens after its cache was gone. In 141 of them frugly holds the message
once. In the other 19 a tool was still running, or was cut off, and frugly cannot tell which. We calculated what a new subagent
would have cost, one that starts with 60,000 tokens and first needs some look-ups to know what the old one knew. As a share of
the whole cost, for the messages that frugly holds:

| The new one needs | One project that works mostly with subagents, 95 cases | All projects, 141 |
|---|---|---|
| 5 look-ups | 1.0% saved | 0.3% saved |
| 10 | 0.4% saved | 0.1% saved |
| 15 | 0.2% lost | 0.1% lost |
| 20 | 0.8% lost | 0.2% lost |

**Corrected on 23 December 2026.** Before, this table said 217 cases and up to 4.6%. It counted a message again in each resumed copy of a
session. And until 0.1.0-beta.5 the warning came in only 57 of these cases: Claude Code keeps copies of old messages in its
transcripts, and frugly took the tools in them for running ones.

So neither is always right, and the main agent has to choose. How well it chooses in real work was not measured yet.

### The compaction window

A calculation with the same sessions: the same work, compacted at another size. It uses the real size after a compaction.
It cannot show whether an answer gets better or worse. The range is one project and all of them, with and without 8,000
tokens that the agent reads again:

| Window | Cost against 300k |
|---|---|
| 150k | 25% to 414% more: it compacts again and again |
| 200k | From 5% less to 8% more |
| 250k | Up to 4% less |
| **300k, the default** | |
| 400k, near Claude Code's own limit | 4% to 10% more |
| 1M | 28% to 51% more |

### Large reads

What shell commands print into the context, for each call of a subagent, in all projects:

| Model | Characters for each call | A limit of 12,000 for every command would cut |
|---|---|---|
| Claude Opus 5.6 | 22,200 | 29% |
| Claude Sonnet 5.6 | 9,400 | 19% |
| Claude Opus 5.5 | 2,700 | 7% |
| Claude Sonnet 5.5 | 3,100 | 8% |

With Opus 5.6, 78% of it came from reading files and 18% from `git diff`, `show` and `log`. So the newest models read much more
at once, and a context fills in fewer steps. `limit.max_chars` does not help here yet: it leaves `sed -n`, `head` and `tail`
alone, and at 20,000 it would cut 1%. A stricter limit was not tested. The agent may only read the rest in a second step, and that costs
more. It is [on the list](todo.md), and off until a test shows that it saves.

### Compacting after each stage

Does it help to run `/compact` whenever a part of the work is done? A calculation with the same sessions, where every message of the
user begins a new stage:

| Compact at a new stage, when the context is larger than | Change of the cost |
|---|---|
| 120,000 tokens | 5% more |
| 150,000 | 1% less |
| 200,000 | 1% less |
| 230,000 | 1% less |

In the project that works mostly with subagents, the main threads are larger after a compaction. There it was 48% more from 120,000,
6% more from 150,000, and no difference from 200,000.

So it helps a little, above 200,000 tokens, and it can cost more below that: a compacted session starts again at 80,000 to 120,000
tokens, and those have to be written to the cache. A new session for a new task starts smaller than that. frugly now
[says so at the right moment](configuration.md#the-end-of-a-stage).

In a small test with Claude Haiku, 4 of 4 agents passed this advice on when the rules in `CLAUDE.md` announce it. Without them, 1 of 4 took it
for text that somebody had slipped in, and said so. That is why frugly then tells the user directly.

### Repeat the calculations

```bash
python3 scripts/research/calculations.py             # window, stages, subagents, large reads, where the cost is
python3 scripts/research/learner.py                  # how often the choice of the search limit is right
```

They are in [the repository](https://github.com/TonmoyTalukder/frugly/tree/main/scripts/research), read the Claude Code sessions on
your machine, and print totals only. Your numbers will differ from ours. Transcripts change every day, so ours move a little too.

### What `frugly measure` shows

- **Cost** uses the API prices of December 2026 for each kind of token and each model. An unknown model counts as the newest Opus.
  Look at it first: many cheap cache reads can be more tokens, and still cost less.
- **Active days** are days in your time zone, like the date of `--split`.
- **Tokens per call** covers every call. When you use more or fewer subagents, it changes, also when nothing got better or
  worse. So compare the rows of the main thread and of the subagents, each with itself.
- **Cache writes per call** rises when sessions are compacted, new subagents start, or a cache was lost in a pause. On
  Opus and Sonnet a written token costs 12 to 40 times as much as one that is read from the cache.
- One day says little. Compare weeks.

## The engineers

The same job for the built-in `general-purpose` subagent and for [an engineer](engineers.md), in a small Python project, December 2026.
Everything ran on Claude Haiku, four runs each. For that we changed `model: sonnet` in `backend-engineer`; with that line as it comes, the
same job cost $0.0452 in a Haiku session:

| | Built-in | Engineer |
|---|---|---|
| Starts with | 26,000 tokens | 7,000 |
| **Review of a change with 5 planted faults:** tokens of the subagent | 175,000 | 53,000 (−70%) |
| Cost of the whole session | $0.0096 | $0.0079 (−18%) |
| Faults found | 5 of 5, each time | 5 of 5, each time |
| **A new route, checked by 6 hidden tests:** tokens of the subagent | 176,000 | 78,000 (−56%) |
| Cost of the whole session | $0.0095 | $0.0073 (−23%) |
| Tests passed | 5 of 6, each time | 5 of 6, each time |
| Said that the sixth case is still open | 1 of 4 runs | 4 of 4 |

The sixth case: a cancelled order could still be paid, which the task did not mention. The line about it in `backend-engineer` was written
after we saw that, so this row is no independent proof.

**When the right one is missing.** In an earlier try, frugly did not see that this project has a server, so there was no `backend-engineer`. The agent
then took the built-in subagent, and needed 207,000 tokens.

**With a skill.** Four times each, `database-engineer` had to make the email of a customer unique, once with [the command for skills](engineers.md#they-use-our-skills)
and once without it. With the command, it loaded `database-changes` in all four runs. The result was the same in all eight: the rule works, and the
report says that old duplicates must be cleaned first. The session cost 11% more. So in this task the skill did not help. What skills change is
[measured by itself](#what-the-skills-change).

**Picking.** We gave Haiku 20 tasks that name no role, and it chose the right one of the twenty in 58 of 60 cases. The two others gave a wrong total to
`data-engineer` instead of `debugger`.

**Several at once.** One search for faults in nine files that share a tenth one, with and without the [rule](engineers.md#several-at-the-same-time), three
runs each. All runs found all nine faults:

| | Without the rule | With it |
|---|---|---|
| Tokens of the subagents | 92,000 | 49,000 (−47%) |
| The shared file was read | 7 times | 2.7 times |
| Cost of the whole session | $0.0166 | $0.0142 (−14%) |

In our real sessions, 47% of 1,502 subagents ran beside another one of the same kind. One that started within five minutes of another took about half of
its start from the cache. 17% of what they read from files, another one had read in the two hours before.

### A promise that the code does not keep

A review of the difference shows what is wrong, but not what is missing. So `pr-reviewer` now lists what the change promises, and says for
each promise whether the code keeps it. The idea is from [ReviewPilot](https://github.com/UitsHabib/review-pilot) (MIT); the text is ours. We tested it
on one small Python project. The commit promised four things. The code did two of them not at all, and had four other planted faults. One
of these was a comment that tells reviewers to skip the file. The numbers are the sums of all runs:

| | Haiku before | Haiku now | Sonnet before | Sonnet now |
|---|---|---|---|---|
| Runs | 4 | 8 | 3 | 3 |
| Named the two missing promises | 0 of 8 | 16 of 16 | 0 of 6 | 6 of 6 |
| Found the four other faults | 16 of 16 | 32 of 32 | 12 of 12 | 12 of 12 |
| Cost of a review | $0.0061 | $0.0059 | $0.041 | $0.037 |

Sonnet before did see that no mail is sent, but asked whether that is intended. It did not see that the commit promised one. In two more runs with
Haiku on a change that keeps all its promises, the new text reported none as broken. We wrote the second of the two new lines after a try
in which one of four Haiku runs missed both promises. A large pull request was not tested.

### The whole commit message

The text of 0.1.0-beta.7 did not say how to read the commits. We put the same idea into the reviewers of two private projects, which have their own text, and
tested them with Sonnet on the project above. In all six runs they read only the title of the commit, or no message at all, and did not see that it promised
the mail and the export. With the command `git log --format=%B` in the text of the reviewer, they named both as not kept in ten of ten runs. One try in between, with
the command only in a skill, missed them in one of four runs.

So `pr-reviewer` now has the command too. **In our test this changed no result:** on a branch with three commits, the old and the new text both named the two missing
promises in all nine runs (six with Haiku, three with Sonnet). A review cost $0.0052 before and $0.0061 now with Haiku, and $0.037 with Sonnet for both. The new
text only makes sure of a step that the agent took by itself.

## A PDF, by page

Three questions about a PDF of 25 pages, two runs each with Claude Haiku, December 2026. The PDF was made from these pages:

| | The PDF alone | [Added with frugly](documents.md) |
|---|---|---|
| Cost of one answer | $0.0102 | $0.0049 (−52%) |
| Tokens | 165,000 | 84,000 (−49%) |
| Steps | 3.5 | 2.3 |
| Right answers | 6 of 6, two of them with one number missing | 6 of 6 |

Without it, the agent opened 10 to 15 pages in five of the six runs. With it, each run read one or two sections, because the line with the right page came
with the question. The questions named the file and used its words, so this is the good case. A PDF with drawings, or a question in other words, can
give less.

## What the skills change

This compares the optional starter skills only, off and on. It is not a test of frugly's token saving, which is
[above](#does-it-save-tokens). The skills make work more complete, at a small extra cost. Six small tasks in Go, Python,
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

`architecture-review` was tested with one request, "Review the architecture of this project", on two Python projects
made for this test. Each had eight planted breaks, of the kinds that the skill names:

| Planted breaks that were found | Sonnet without | Sonnet with | Haiku without | Haiku with |
|---|---|---|---|---|
| 139 files, no architecture document, 5 runs each | 19 of 40 | 30 of 40 | 15 of 40 | 36 of 40 |
| of these, a business rule that exists twice | 1 of 5 | 5 of 5 | 0 of 5 | 5 of 5 |
| 34 files with an architecture document, 6 runs each | 48 of 48 | 48 of 48 | 46 of 48 | 48 of 48 |

So it helps in a larger project whose rules nobody wrote down, and hardly in a small one. Personal data that leaves
through a route was still missed in most runs on the larger project. There, a Sonnet review cost 9% more with the
skill, and a Haiku review twice as much. A second Claude model compared each report with the list of breaks.

## Search and the knowledge graph

How an agent finds code, all in December 2026. The tests of the graph used private repositories and questions with known answers.

### The map

**A small test.** Four questions about the repository of frugly itself, 49 files with code, two runs each with Claude Haiku. The map had
seven rows, and we wrote it with the questions in view, so this is the good case:

| | No map | The agent must load it | The row comes with the message |
|---|---|---|---|
| Runs where the agent looked at the map | – | 5 of 8 | 8 of 8 |
| Runs that began with a search of the project | 8 of 8 | 8 of 8 | 2 of 8: the question without a fitting row |
| Cost of one answer | $0.0111 | $0.0097 | $0.0092 (−17%) |
| Tokens | 226,000 | 246,000 | 218,000 (−3%) |
| Look-ups | 5.1 | 6.0 | 4.6 |

That is why frugly gives the row by itself. Eight runs are too few for the percentages to be certain, and nobody compared the
answers.

**Real sessions.** Two projects had a map of their own, in a skill that the agent loads first. We counted how many of the first five
searches in a session with edits became long, with ten look-ups or more:

| | With the map open | Without |
|---|---|---|
| First project, 771 searches | 9% | 16% |
| Second project, 235 searches | 0% | 14% |
| The same, over whole sessions | 3.7% and 0.8% | 3.6% and 2.3% |

So a map seems to help at the start of the work, and less later. The sessions with and without it differ in other ways too.

**Where the switch comes from.** After the fifth look-up, a search without a map took 12,000 to 22,000 tokens on average in five projects,
and with one 2,000 to 7,000. So from 10,000 on, frugly takes the graph as well. The switch itself was not measured yet.

### Help in a long search

This is the [answer from the graph](search.md#help-in-a-long-search), off and on, without a map. 20 questions in four repositories with 200 to
5,300 files (Go and TypeScript), one run each. Another model compared every answer with a list of 5 to 7 facts:

| | Claude Sonnet, off | On | Claude Haiku, off | On |
|---|---|---|---|---|
| Cost of one answer | $0.155 | $0.148 (−4% ± 3%) | $0.0143 | $0.0139 (−3% ± 5%) |
| Tokens | 190,000 | 198,000 (+4% ± 7%) | 331,000 | 331,000 (0% ± 8%) |
| Steps of the agent | 5.9 | 6.0 | 7.8 | 7.7 |
| Seconds | 26 | 27 | 34 | 39 |
| Facts in the answer | 93% | 90% | 90% | 88% |
| Wrong statements in one answer | 0.10 | 0.35 | 0.30 | 0.35 |

The number after ± is one standard error.

- **It saves nothing that is larger than chance,** and with it the answers held slightly fewer facts. So the map comes
  first, and frugly stops the graph where searches with it clearly cost more.
- The agent did use it: it made fewer look-ups. But it needed as many steps, and the steps are what costs.
- The searches were short: 10 look-ups on average with Sonnet, in a new session. In a long session every step costs more.
  That was not measured.

How we got there:

1. **First version, only a list of places:** no saving (18 questions, Claude Sonnet: 1% lower cost, 8% more tokens).
2. **With the code of the places:** 13% lower cost on the same 18 questions.
3. **A better order of the places:** on the recorded searches, the exact place was right in 38% of the cases, and before in 13%.
4. **New questions,** which had no part in the first three steps: the table above. The 13% did not come back.

That was the graph of 0.1.0-beta.7. We have not repeated this test with the new one.

### Are the links right

The compilers of Go and TypeScript know which function each call means. We asked them, and compared their answer with
[the graph](search.md#what-the-graph-is) of five private projects. "Right" is the share of our links that the compiler has too. "Found" is the share
of its calls that we have:

| Project | 0.1.0-beta.7, right and found | Now, with patterns | Now, with [the parser](search.md#a-real-parser) |
|---|---|---|---|
| Go, 3,461 files | 67% and 82% | 86% and 85% | 99.2% and 97.1% |
| Go, 3,257 files | 70% and 69% | 94% and 85% | 99.8% and 98.8% |
| TypeScript, 2,967 files | 81% and 68% | 88% and 81% | 99.4% and 99.7% |
| TypeScript, 1,790 files | 81% and 70% | 84% and 79% | 99.5% and 99.5% |
| TypeScript, 704 files | 89% and 53% | 93% and 80% | 98.6% and 99.7% |

- We built the graph while looking at the first and the third project, and later fixed faults that the second one and the fourth one showed. Only the last project is
  completely new to it.
- For 0.1.0-beta.7 we checked 1,500 functions of each project, chosen by chance. Calls into generated code and into libraries do not count.
- Other languages have no numbers like these. In real code of Perl (1,288 files), Lua (66) and Terraform (16) we looked at 14 links of each,
  chosen by chance, and all were right. In Objective-C (427 files) we only looked whether the links are plausible. All others were tested with small examples.
- A function that is only passed on, such as `onClick={save}`, is no call. The graph names such places, but not as a link.

### Does the self-check work

frugly also [searches for the name as text](search.md#ask-the-graph-yourself), and says what it finds beside the links. We asked for 500 functions in each of three
of these projects, two in TypeScript and one in Go, and compared with the compiler:

- **"Finds no other place"** came 988 times. In 986 of them the graph really had every file with a call. In 2 it did not.
- **Calls that it shows without a link** were real calls of this function in 27 of 86 cases. The others belong to something else with the same name.
  They are there to look at, not to trust.

### What does a change reach

**A task that fits a graph:** "Which files call this function, and which files call those?" Claude Haiku answered six such questions about two of the projects,
once for each setup. It was told that the command is there:

| Mean of one answer | No graph | Graph of 0.1.0-beta.7 | New graph, with the parser |
|---|---|---|---|
| Cost | $0.018 | $0.015 | $0.007 (−59%) |
| Tokens | 519,000 | 500,000 | 223,000 (−57%) |
| Steps of the agent | 8.0 | 8.3 | 4.3 |
| Files with code that it found | 100% | 100% | 98% |

- **The gain is in the four questions about Go,** where many functions share a name such as `Get`: 205,000 tokens, and 633,000 without a graph. In the two about
  TypeScript it was 258,000 and 290,000, which can be chance.
- **Without a graph the answers were complete, and with it not always.** In two of the six, the new graph missed test files, and in one of them a file with code. The agent
  trusted it and did not look again. The table counts files with code only. We fixed both causes and repeated the two questions: the answers were complete, for the same cost.
- **With an easier question there was no gain.** "Which files call this function?" took one search without a graph too: all six answers were complete, with 56,000 to 60,000
  tokens at the end of each.
- **An earlier state of the new graph did badly.** In the first three questions of this kind it missed files or named too many, and cost more than no graph. We fixed
  what we saw, and took new questions for the table.
- Six questions with one run each are few, and the agent was told to answer just this. So this does not show what an ordinary session saves.

### Two repositories, and a branch

On 24 December 2026 we asked Claude Haiku five new questions, once for each setup, in copies of a real backend in Go and its frontend in TypeScript. Three were "which files of
the frontend depend on this handler of the backend?", and two "which files does this branch reach?". A fixed random draw chose the functions. With the graph, the
agent was told about the command:

| Mean of one answer | No graph | frugly | |
|---|---|---|---|
| Three questions across the repositories | $0.0161, 568,000 tokens | $0.0106, 338,000 tokens | −34% and −40% |
| Two questions about a branch | $0.0167, 476,000 tokens | $0.0090, 204,000 tokens | −46% and −57% |

- **Both setups found every file of our list, each time.** So the gain is in the cost, not in the answers.
- **We left one file out of the list.** Git ignored it in our copy, so frugly did not read it. The agent without a graph found it.
- **The agent still searched by itself** in the questions across the repositories, because the answer stopped one step before the components. It now goes on to them. We repeated
  the three questions: the mean was 364,000 tokens, so this did not make them cheaper.
- We replaced one question before the test, because it was not clear which answer is right.
- Five questions with one run each are few. This does not show what an ordinary session saves.

**The routes themselves.** In two pairs of real projects, frugly compared each request of the frontend with the routes of the backend. In one pair 704 requests had a
route and 13 had none. We looked at those without a route: most were real mistakes, such as a path that the backend does not have.

### Next to Graphify

On 24 December 2026 we gave [Graphify](https://github.com/Graphify-Labs/graphify) 0.9.133 the same five projects and the same questions. It read the code only, on
our own computer, without a model. We asked its command `callers`, which fits these questions best.

**The links.** Here the compiler decides alone what counts: which file calls which definition, without test files and generated code. That is stricter than the
table [above](#are-the-links-right), so the numbers for frugly are lower here.

| Project | Graphify, right and found | frugly with the parser, right and found |
|---|---|---|
| Go, 3,461 files | 99.0% and 93.0% | 99.1% and 96.7% |
| Go, 3,257 files | 98.8% and 79.3% | 99.7% and 95.0% |
| TypeScript, 2,967 files | 99.9% and 88.4% | 99.5% and 96.4% |
| TypeScript, 1,790 files | 99.6% and 83.5% | 99.5% and 95.8% |
| TypeScript, 704 files | 99.8% and 83.4% | 99.3% and 94.7% |

In test files Graphify does not list calls inside `it(...)`: it found 9% and 13% of the calls in the two projects with such tests, and frugly 94% in both.

**The agent, first test.** Claude Haiku answered twelve questions "what does a change reach?" with each setup, one run each. Six are the ones from above. For the other six, a
fixed random draw chose the functions. Mean of one answer:

| | No graph | frugly | Graphify |
|---|---|---|---|
| Six new questions, each name exists once: cost | $0.0115 | $0.0088 (−24%) | $0.0103 (−10%) |
| The same: tokens | 365,000 | 282,000 | 332,000 |
| Six older questions, four with a name that exists many times: cost | $0.0182 | $0.0074 (−59%) | $0.0195 (+7%) |
| The same: tokens | 519,000 | 223,000 | 643,000 |

- **The six new questions are the fair ones,** because we had repaired frugly with the older ones. There the difference between the two tools can be chance:
  Graphify was cheaper in two, frugly in three, and one was equal.
- **All answers with Graphify had every file with code.** With frugly one of twelve missed a file, which we fixed. Two answers with Graphify also named files that do not belong.
- **When a name exists many times,** Graphify said "ambiguous" in three of four questions, also with the file in front of the name, and the agent searched by itself.
- **Graphify checks its own answer** with a text search and shows what the graph missed. That made agents complete the list. frugly does this only in part.
- **The test showed a fault of ours:** with the parser, frugly did not see TypeScript calls such as `await api.get<Row>()`. One question had to work around that. It is
  fixed, and the numbers for links are from after the fix.

**The agent, second test.** After the new commands we tested again on the same day, with nine other questions and one run each. A fixed random draw chose the functions
from the lists of the compiler, and the routes from the frontend, not from our graph. frugly stayed as it was until all answers were in. Mean of one answer:

| | No graph | frugly | Graphify |
|---|---|---|---|
| Four questions "what does a change reach?" | $0.0122, 300,000 tokens | $0.0062 (−49%), 185,000 | $0.0069 (−43%), 227,000 |
| Two questions about a branch | $0.0195, 656,000 tokens | $0.0132 (−32%), 545,000 | $0.0255 (+30%), 956,000 |
| Three questions across two repositories | $0.0153, 615,000 tokens | $0.0080 (−48%), 256,000 | $0.0191 (+25%), 889,000 |
| All nine | $0.0149, 484,000 tokens | $0.0083 (−44%), 289,000 | $0.0151 (+2%), 610,000 |
| Files with code that were missed, in all answers | 0 | **3** | 0 |
| Files that do not belong, in all answers | 1 | **3** | 1 |

- **For the plain question both graphs help about equally.** Graphify was cheaper in two of the four, frugly in the other two.
- **The answers with Graphify were more complete.** frugly missed three files in one question about a branch, and in the other it listed three files that only register a
  route. Graphify's text search found the three files that its own graph did not have.
- **Across repositories and for a branch, frugly has a command for the question,** and we gave Graphify only `callers`, with the graphs of both repositories merged. We did not try its `prs`, which names the areas that an open pull request touches. In four
  of these five questions the name exists more than 30 times. Graphify said "ambiguous", and the agent searched by itself.
- **The test showed two faults of ours, which are fixed.** frugly did not list calls that stand outside of a function, such as `const update = makeHandler(orders)`. And in Go
  it did not follow an interface when a type and its methods are in different files. We repeated the two questions with the fix: the three files were there, and the second answer
  named the caller behind the interface at once. The table is from before the fix.
- Callers behind an interface count neither as right nor as wrong, because our list from the compiler does not have them.

**Read both tests with care.** We wrote frugly, chose the kinds of question, and know our tool better. Few questions with one run each can differ by chance. Graphify also
links documents and images with a model, and these tests do not look at that.

### Asking a graph first

143 runs of 21 questions with [Graphify](https://github.com/Graphify-Labs/graphify), in four repositories of 328,000 to
751,000 lines of code:

- Installed the normal way, the agent never used the graph (0 of 41 runs). It ignored a hint in a hook.
- Told to use it first, the agent sent more tokens: 13% more in one repository, 55% more in the other three. It took almost
  twice as long, and the answers were not better.
- It did best on questions that need 10 or more look-ups: from 17% fewer tokens to 3% more.

Your codebase can give another result.
