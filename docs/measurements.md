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
