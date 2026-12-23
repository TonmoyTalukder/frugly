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
- **Not large reads.** Cutting every long command output at 12,000 characters would remove at most 2%
  of the tool text that is sent again. The option `limit.max_chars` exists, but it is off.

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

## Search and the code graph

Two tests, both in December 2026 with questions about private repositories that have known answers.

### Help in a long search

This is the option [`search.enabled`](search.md#help-in-a-long-search), off and on. 20 questions in four repositories with 200 to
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

- **It saves nothing that is larger than chance,** and with it the answers held slightly fewer facts. So it is off by default.
- The agent did use it: it made fewer look-ups. But it needed as many steps, and the steps are what costs.
- The searches were short: 10 look-ups on average with Sonnet, in a new session. In a long session every step costs more.
  That was not measured.

How we got there:

1. **First version, only a list of places:** no saving (18 questions, Claude Sonnet: 1% lower cost, 8% more tokens).
2. **With the code of the places:** 13% lower cost on the same 18 questions.
3. **A better order of the places:** on the recorded searches, the exact place was right in 38% of the cases, and before in 13%.
4. **New questions,** which had no part in the first three steps: the table above. The 13% did not come back.

### Asking a graph first

143 runs of 21 questions with [Graphify](https://github.com/Graphify-Labs/graphify), in four repositories of 328,000 to
751,000 lines of code:

- Installed the normal way, the agent never used the graph (0 of 41 runs). It ignored a hint in a hook.
- Told to use it first, the agent sent more tokens: 13% more in one repository, 55% more in the other three. It took almost
  twice as long, and the answers were not better.
- It did best on questions that need 10 or more look-ups: from 17% fewer tokens to 3% more.

Your codebase can give another result.
