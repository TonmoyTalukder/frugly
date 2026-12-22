# TODO

Ideas that are written down but not built. Nothing here is a promise.

## Search limit, then a code graph

**Status:** not started. Do it after the compaction gate has held back a real automatic compaction.

**Idea:** count code searches and file reads in a row. When the count passes a limit, point the
agent to a cheaper way to find the answer. A code graph, such as
[Graphify](https://github.com/Graphify-Labs/graphify), is used only then, never by default.

### What is known

Measured in December 2026 on one developer's sessions and four private repositories of 328,000 to
751,000 lines of code.

How often a limit would act, in 403 past sessions:

| Limit | Sessions where it acts | Text read after the limit, of all tool text sent again |
|---|---|---|
| 5 in a row | 280 | 5.5% |
| 8 in a row | 199 | 2.9% |
| 12 in a row | 118 | 1.4% |

The last column is the most that can be saved. The real saving is lower.

The graph, in 143 runs of 21 questions with known answers:

- Installed the normal way, the agent never used it (0 of 41 runs). A hint in a hook was ignored.
- Told to use it first, the agent sent more tokens: 13% more in one repository, 55% more in the
  other three. It took almost twice as long, and the answers were not better.
- It did best on questions that need 10 or more look-ups: from 17% fewer tokens to 3% more. That is
  why it belongs behind a limit, if anywhere.
- Not tested: a switch to the graph in the middle of a search, a graph server that stays in memory,
  and a hook that blocks a search.

### Steps

1. [ ] Count searches and reads in a row in a `PreToolUse` hook, for each session. An edit, another
       command or a new user message sets the count to zero. Subagents do not count.
2. [ ] Add `search.limit` to the configuration. `0` is off, and off is the default. Start tests at 8.
3. [ ] At the limit, give one hint: hand the rest of the search to a subagent that returns only the
       conclusion. This needs no graph and no new dependency.
4. [ ] Test the hint on questions with known answers, with and without it. Compare tokens with the
       subagent's own included, time and correct answers.
5. [ ] Only if step 4 helps: when a graph already exists in the repository, name its query command
       in the hint. Do not install or build a graph from here.
6. [ ] Test that as in step 4, against the subagent hint.

### Keep it only if

- the agent follows the hint in most runs without being blocked;
- total tokens fall by more than the difference between two equal runs, which was about 15%;
- answers are at least as correct, and the hook adds less than 0.1 seconds to a search.

If step 4 fails, delete this entry and write the result in the changelog.
