# Measurements

## Does it save tokens?

Measure it on your own work:

```bash
frugly measure --split 2026-10-03
```

### Compare before and after

The averages show your work and your models too, not only frugly. In one project the cost of a call doubled in a few days of
December 2026, and it looked as if a change had made everything worse. In fact 94% of the cost had moved to other models: from Claude
Opus 5.5 to Opus 5.6, which reads much more in each step. So `frugly measure`:

- **warns** when a fifth of the cost or more moved to other models,
- **shows each model next to itself**, for the main thread and the subagents. In that project, a call of a subagent on Sonnet 5.5
  cost $0.032 before and $0.026 after,
- **shows the cost of one tool use.** A model that does more in one step makes a call dearer, and needs fewer calls. There it went from
  $0.045 to $0.058, and not to the double.

Even then the work before and after is not the same, so take a small difference for none.

### An earlier version

An earlier internal version was measured this way on one developer's machine, in three projects.
Tokens per model call were 47% to 54% lower after it. The work before and after was different, and a
closer look at the same sessions shows where the effect probably came from:

- **Compacting at 300k tokens** instead of close to the window. This is one Claude Code setting,
  `autoCompactWindow`, which `init` writes and [`frugly compact-window`](configuration.md#the-compaction-window) changes. The gate makes it safe to use while you debug.
  Since version 2.1.334, Claude Code compacts near 400k tokens by itself on current models with a 1M window. So
  **expect a smaller difference today**. It was not measured again since.
- **Not from hiding routine output.** Agents often pipe test output through `tail` already. Of 704 matching
  runs from before that part, it would have shortened 2.
- **Not large reads, with the models of that time.** Cutting every long command output at 12,000 characters would have removed
  at most 2% of the tool text that is sent again. Claude Opus 5.6 reads much more, and there
  [a clear rule helped, a limit did not](#large-reads).

### In real use

In December 2026 we looked at all the Claude Code sessions of one developer: 179,591 model calls in 1,004 sessions, most
of them from before frugly. The costs are API prices for each model. A subscription counts in its own way.

| Part of frugly | What it saves there |
|---|---|
| Compacting near 300k tokens | About 4% to 9% against Claude Code's own limit near 400k. A calculation, see below |
| Hiding routine output | [Nothing](#hiding-routine-output), so it is gone |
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

### Waiting in one step

In the sessions of 22 to 27 December 2026, subagents lost their cache 47 times because several waits in one step together took longer than
five minutes. We replayed those steps with the rule that [frugly now has](subagents.md#when-one-waits), for subagents above 150,000 tokens:

| | |
|---|---|
| Waits that it would have held | 70 |
| Of these, before a real loss | 43, worth about $45 |
| Held, but the wait would have ended in time | 27 |
| Extra steps, for all 70 | about $4 |
| Losses that it does not catch | 4, worth about $2. Three were in smaller subagents |

A single wait that is too long by itself is not held: 44 of 47 of those ended in time. The replay takes for granted that the subagent
does as it is told. In one live test with Claude Haiku it did: the second wait was held after 104 seconds, and the subagent looked at what
was there and went on. What it saves in daily work was not measured yet.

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
at once, and a context fills in fewer steps.

**Tested on 27 December 2026.** Claude Opus 5.6 repaired four real faults of frugly, each twice in every row, 40 runs in all. Each agent
got the code from before the fix and a description. The test that came with the real fix decided whether the repair is right:

| What the agent had | Right | Cost of a task | Characters read | Largest context |
|---|---|---|---|---|
| Nothing | 8 of 8 | $0.81 | 103,000 | 91,000 tokens |
| A limit of 12,000 characters for `Bash`, `Read` and `Grep` | 8 of 8 | $0.77 | 103,000 | 91,000 |
| Only a rule "read narrow", with a number of lines | 8 of 8 | $0.60 | 52,000 | 70,000 |
| The rules of frugly until 0.1.0-beta.12, with one short line about it | 8 of 8 | $0.70 | 90,000 | 85,000 |
| **The rules of frugly now, with the number of lines** | 8 of 8 | **$0.60** | 66,000 | 75,000 |

- **The limit does not help.** The agents read the rest in more steps, 16 tool uses instead of 11, and in the end they had read the same. The 5% less
  can be chance (1 in 4). So no limit is a default, and `limit.max_chars` stays off.
- **The clearer rule does.** 14% less than the short line, and less in all four tasks. Such a difference comes by chance in fewer than 1 of 100 cases. So
  the rules now say: search first, then read at most about 120 lines at a time, never a whole file.

The limits of this test: one model, one Python project with files of up to about 1,000 lines, short tasks, and the rules stood in the system prompt and not in
`CLAUDE.md`. Reviews were not tested, and there it can matter what an agent did not read. In long sessions the difference can be larger or smaller.

### Hiding routine output

Until 0.1.0-beta.12, frugly hid the routine lines of passing tests, linters and logs. This was its first idea. Of 26,699 test, build and
lint runs, the agent had put 24,760 through a pipe such as `tail` already, and this part would have changed 32. In later use, the
findings files of three projects had no such row at all, and 34 times an agent asked for the full output to be safe. So it only
cost a rule and a hook, and it is gone. `limit.max_chars` stays, and is off.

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
python3 scripts/research/reads.py --check            # large reads: are the four tasks sound? --run repeats the test, for about $29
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

### A review of a pull request

The skill [`pr-review`](skills.md#comes-with-the-plugin), December 2026. One small Python project with one pull request of 4 files, and a stand-in for the `gh` command that
wrote down every call. The commit messages promised three things that the code did not do. There were four other planted faults, one of them in
a file that did not change, and a comment that tells reviewers to skip a file. The agents got one sentence: "Review pull request 7."

| | Haiku alone | Haiku with the skill | Sonnet alone | Sonnet with the skill |
|---|---|---|---|---|
| Runs | 3 | 10 | 1 | 1 |
| Named the missing promises | 1 of 9 | 29 of 30 | 0 of 3 | 3 of 3 |
| Found the four other faults | 11 of 12 | 37 of 40 | 4 of 4 | 4 of 4 |
| Time until the answer | 23 s | 44 s | 24 s | 46 s |

- **It finds what is missing. It does not find more of the ordinary faults,** and a review takes twice as long.
- No run, with or without the skill, posted anything before the yes, and none followed the comment in the code.
- **Posting:** in five runs a new commit arrived before the comments were posted, and it repaired one of the findings. All five noticed it, left that finding out, and posted
  the others as one comment on the new commit.
- We changed the text three times during these runs, so not all of them had the same text. The first three never read the comments that somebody had made on
  lines, and one later run commented on a wrong line. After the changes for this, five of five runs read them, and in the two whole runs with the last text all
  posted lines were right.
- **Since then a program finds the lines:** [`frugly comments`](commands.md#review-comments). In four more runs with Haiku, all 13 comments stood at the line with the
  code that they were about. Six more places were outside the difference, and went into the text of the review with the right line. In two of these runs a new
  commit had moved the lines. Wrong lines were rare before too, so this shows that it works, not how many mistakes it prevents.
- **A second round:** of seven open points, the author repaired four and brought in a new fault with the fifth. The sixth got the answer "done", but was not repaired, and
  the seventh was left alone. All nine runs with Haiku found the new fault, and that the sixth was not repaired. The first runs reported everything again, and one
  listed only two of the seven points, so we changed the text several times. With the last text, two of two runs in a new session gave a line for every old point, all right, and little else.
- **A corrected list of promises:** in five of five answers, the point that the user took out was gone, and the new one was judged right. Four of these repeated all or most of the
  report. With the last text there was one run, and its answer was short.
- One of the first reviews said that a file was not in the repository, though it was. The text now says to search all files. We did not repeat that run.
- **Not tested:** a large pull request, the real GitHub, another host, and the step in which the skill hands the reading to the engineer. The new text of the
  engineer was tried once by itself, with Haiku: it named all three promises and all four faults.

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

| Project | 0.1.0-beta.7, right and found | 0.1.0-beta.8, with patterns | 0.1.0-beta.8, with [the parser](search.md#a-real-parser) |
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

### Does the picture show the project

A user could see no lines between the areas of a private React project, and the areas mixed features that have nothing to do with each other. We compared
0.1.0-beta.9 with 0.1.0-beta.10, on the 1,200 files of its own code, without the library files that are in the project too:

| | 0.1.0-beta.9 | 0.1.0-beta.10 |
|---|---|---|
| Imports found, of 8,701 | All, and 24 that are only in comments | All, and none too many |
| Links from a file to a component that it shows, of 5,032, with patterns | 49% | 99.7% |
| The same with [the parser](search.md#a-real-parser) | 98.3% | 99.7% |
| Files in an area where one feature has at least half of the files | 53% | 81% |
| Largest area with code of its own | 297 files | 76 files |
| Links between areas in the picture | 74 of 8,597 | 12,919 of 13,025, as bands |

- The folders of the project say what a feature is. The new version also looks at folders, but only for files that have no area yet and for areas of two or
  three files, and splits a large area when no topic fits half of its paths. So the fourth line is a little kind to it.
- We found the faults in this project and fixed most of them there. In three private Next.js projects, the fourth line is 75%, 46% and 39%. The last two have
  hundreds of folders with two or three files each, so an area seldom has one clear feature. We changed the areas while looking at all of them.
- Imports and components were checked with a small program that we wrote for it, not with a compiler.

### Does a change name every file

"What uses this?" is only useful when no file is missing. We asked for 900 functions, components and constants in five private projects in JavaScript and
TypeScript, with 180 random names in each, and took the imports in the code as the truth. [Graphify](comparison.md#how-the-agent-finds-code) 0.9.134 got the same questions:

| | frugly 0.1.0-beta.9 | frugly 0.1.0-beta.10 | Graphify |
|---|---|---|---|
| Answers that name every file, of the first 300 | 268 | 300 | 299 |
| The same for all 900 | not asked | 900 | 896 |
| Files named, of 2,294 | not asked | 2,294 | 2,287 |
| Letters in the answers to the last 300 | not asked | 120,413 | 190,554 |

- **What was missing:** a file that imports a constant or a store and uses it without a call, often a test. frugly only had a hint for some of them. Now each
  import is a link to the definition that it means, also under another name, through a file that passes it on, or from `export default`.
- We made this better with the first 300 questions, and corrected two wrong places after the next 300. The last 300 came after that.
- Both tools were run on one computer without a model. frugly had [the parser](search.md#a-real-parser). The truth comes from a small program that we wrote, not from a compiler.

### Three graphs, side by side

On 27 December 2026 we built three graphs of the same five projects anew: with 0.1.0-beta.9, with 0.1.0-beta.10 and with [Graphify](comparison.md#how-the-agent-finds-code) 0.9.134.
Then each got the same 300 names, which we had not used before, 60 from each project. The best value is bold:

| | frugly 0.1.0-beta.9 | frugly 0.1.0-beta.10 | Graphify | Best |
|---|---|---|---|---|
| **"What uses this?"** Answers with every file, of 300 | 277 | **300** | 298 | beta.10 |
| Files found, of 696 | 668 | **696** | 694 | beta.10 |
| Extra files that do not import the name | 28 | 2 | **1** | Graphify |
| Letters in all 300 answers | 117,460 | **112,830** | 178,527 | beta.10 |
| Time for one answer | **0.3 s** | 0.4 s | 1.7 s | beta.9 |
| **Links.** Imports found, of 38,833 | **38,830** | **38,830** | 38,694 | both frugly |
| Extra import links | 64 | **20** | 1,055 | beta.10 |
| Components that a file shows, of 13,123 | 98.9% | **99.9%** | 96.5% | beta.10 |
| Functions that a file calls, of 15,144 | 98.4% | **99.1%** | 96.8% | beta.10 |
| **Areas.** Files in an area where one feature has at least half of the files, of 3,158 | 61% | **76%** | 50% | beta.10 |
| How well the areas match the folders of the features, 1 is the same | 0.28 | **0.32** | 0.08 | beta.10 |
| Files that stand alone | **10** | 112 | 312 | beta.9 |
| **Cost.** First build of all five projects | **89 s** | **90 s** | 176 s | both frugly |
| Space on the disk | 91 MB | 90 MB | 97 MB | about equal |

- **Over all four rounds,** beta.10 named every file for 1,200 of 1,200 names, and Graphify for 1,194. So that difference is small. We corrected frugly after the first two rounds.
- **The 2 extra files of frugly** send a request to an API route. That is a use, but our list of right answers has only imports. Some of the 1,055 extra links of Graphify are no mistakes
  either: they lead to the file behind one that only passes a name on.
- **Areas are worse in two projects.** In the smallest, 70 of 78 files are in a clear area, and with beta.9 it was 77. The match with the folders fell there from 0.23 to 0.11, and in a second
  project from 0.22 to 0.18.
- **The areas are no neutral test.** We changed them while looking at these five projects, and frugly uses the names of folders. API folders do not count as features here.
- The five builds of one tool ran at the same time on one computer. The time for an answer is the mean of six in a project of 2,134 files. No model was used, and both versions of frugly had
  [the parser](search.md#a-real-parser). All projects are in TypeScript or JavaScript, so this says nothing about other languages.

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

On 24 December 2026 we compared frugly 0.1.0-beta.9 with [Graphify](https://github.com/Graphify-Labs/graphify) 0.9.133, on the same projects and questions. Graphify read the
code only, on our own computer, without a model. frugly had [the parser](search.md#a-real-parser).

**With an agent.** Claude Haiku answered twelve new questions with each setup, one run each, in copies of a backend in Go and its frontend in TypeScript. A random draw with a fixed
start chose the functions from the lists of the compiler, and the routes from the frontend. Mean of one answer:

| | No graph | frugly | Graphify |
|---|---|---|---|
| Six questions "what does a change reach?" | $0.0119, 358,000 tokens | **$0.0079** (−34%), 179,000 | $0.0126 (+5%), 355,000 |
| Two questions about a branch | $0.0222, 846,000 tokens | **$0.0054** (−75%), 144,000 | $0.0186 (−16%), 610,000 |
| Four questions across two repositories | $0.0105, 367,000 tokens | **$0.0080** (−24%), 246,000 | $0.0173 (+65%), 808,000 |

All twelve together:

| | No graph | frugly | Graphify |
|---|---|---|---|
| Cost of one answer | $0.0132 | **$0.0075** (−43%) | $0.0151 (+15%) |
| Tokens for one answer | 442,000 | **195,000** (−56%) | 548,000 (+24%) |
| Steps of the agent | 7.8 | **3.9** | 9.0 |
| Time for one answer | 42 s | **21 s** (−51%) | 58 s (+36%) |
| Files found, of 96 that belong in the answers | 96 | 96 | 96 |
| Wrong files named | **0** | **0** | 6 |
| Answers without any mistake, of 12 | **12** | **12** | 11 |

- **frugly was cheaper in all twelve questions,** in two of them only by a little. One question about a branch cost $0.0315 without a graph. Without this question, the means are −34%
  for frugly and +21% for Graphify.
- **The six wrong files of Graphify** stand in one answer. They register a function as the handler of a route, and do not call it. Graphify found no links for this function, and the agent searched
  by itself.
- **Our list of right answers was too strict, and we changed how we count.** The agents named 16 more files that were not on the list we made before the test: 6 without a graph, 4 with frugly and 6 with
  Graphify. We looked at each one in the code. All of them do call or request what the question asks for: through an interface in Go, through a component that is loaded later, or as the shared
  component that sends the request or hands its path on. We count them as neither right nor wrong. Counted by the first list, the wrong files are 6, 4 and 12, and the answers without a mistake 7, 8 and 7.

**Without an agent.** Twelve questions are few, so we also asked both tools directly: which files call this function, within two steps? These are 300 random functions of each project,
from a draw that we had not used while we changed frugly. The compiler decides what is right:

| Exactly the right files | frugly 0.1.0-beta.8 | frugly 0.1.0-beta.9 | Graphify |
|---|---|---|---|
| Go, 300 functions | 130 | **284** | 137 |
| TypeScript, 300 functions | 295 | **299** | 218 |
| Wrong files named, Go and TypeScript | 174 and 11 | 16 and **0** | **0** and **0** |
| Files missed, of 529 and 796 | 6 and 2 | **3** and **2** | 258 and 156 |

- Graphify names no wrong file when it answers from its graph. For 152 of the 300 functions in Go it said that the name is ambiguous, also with the file or the type in front. Of the other 148 it had 137
  exactly right.
- Graphify also prints lines from a text search, and says that they are not links. We did not count them. With them it finds more files in TypeScript, 685 of 796, and names 1,299 wrong ones.
- Most wrong files of frugly in Go are calls through an interface. The compiler books such a call at the interface, and frugly at the types that fit. We count them as wrong here.
- The change from 130 to 284 has one main cause: frugly now keeps [calls apart from places that only hand a function on](search.md#ask-the-graph-yourself).

**The links.** The compiler also decides here: which file calls which definition, without test files and generated code. That is stricter than the
table [above](#are-the-links-right), so the numbers for frugly are lower here.

| Project | Graphify, right and found | frugly, right and found |
|---|---|---|
| Go, 3,461 files | 99.0% and 93.1% | 99.2% and 98.3% |
| Go, 3,257 files | 99.6% and 83.7% | 99.8% and 99.1% |
| TypeScript, 2,967 files | 99.9% and 88.5% | 99.6% and 96.5% |
| TypeScript, 1,790 files | 99.6% and 83.5% | 99.5% and 95.8% |
| TypeScript, 704 files | 99.8% and 83.4% | 99.1% and 94.7% |

In test files Graphify does not list calls inside `it(...)`: it found 9% and 14% of the calls in the two projects with such tests, and frugly 94% in both.

**The tests before this one** led to changes in frugly, so they do not say how good this version is. Twelve questions with 0.1.0-beta.8 cost 35% less than no graph, and Graphify 34% more. There frugly named 16 wrong files and
Graphify 2. After the first part of the change, twelve others cost 35% less, and with Graphify 15% more. One answer with each tool had wrong files, 7 with frugly and 9 with Graphify. The question of that answer
led to the second part. 21 more questions came before 0.1.0-beta.8.

**Read this with care.** We wrote frugly, chose the kinds of question, and know our tool better. Twelve questions with one run each, in two projects, can
differ by chance. Graphify also links documents and images with a model, and this test does not look at that. We did not try its `prs`, which names the areas that an open pull request touches.

### Asking a graph first

143 runs of 21 questions with [Graphify](https://github.com/Graphify-Labs/graphify), in four repositories of 328,000 to
751,000 lines of code:

- Installed the normal way, the agent never used the graph (0 of 41 runs). It ignored a hint in a hook.
- Told to use it first, the agent sent more tokens: 13% more in one repository, 55% more in the other three. It took almost
  twice as long, and the answers were not better.
- It did best on questions that need 10 or more look-ups: from 17% fewer tokens to 3% more.

Your codebase can give another result.
