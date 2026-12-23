# TODO

Ideas that are written down but not built. Nothing here is a promise.

## Back to the aim: smaller sessions

[Real use](measurements.md#in-real-use) showed that most of the cost is where frugly does nothing. In this order, and each one
stays only if a test shows that it saves:

1. [x] **Subagents that are used again after their cache is gone.** [Built](subagents.md#before-an-old-one-is-used-again). Still
       open: the rows with `reuse` in the findings files show how often the main agent sends again. If that is nearly
       always, take it out.
2. [x] **The starting size of subagents.** [Built](subagents.md#make-one-start-smaller). Still open: does the work of a subagent stay as
       good with fewer tools? And the same for the main thread.
3. [ ] **More than one look-up in a step.** Test a rule for it: 86% of the subagent calls used one tool only.
4. [ ] **The idle rule before the cache is lost,** not after it.
5. [ ] **Sonnet or Opus for subagents.** Give the same reviews and tasks to both, with known answers, and compare.
6. [ ] **Cost in `frugly measure`,** with the price of each kind of token, because calls and tokens alone mislead.

Until then: no new part that does not make sessions smaller. Take out what still saves nothing: the trim, and the search
option.

## Help in a long search: find out where it pays

**Status:** [the option is built](search.md#help-in-a-long-search), and off by default. In
[our test](measurements.md#search-and-the-code-graph) with short questions it saved nothing.

1. [ ] Test it in long working sessions, where one step costs five to ten times as much as in the test. The rows with
       `search` in the findings files show the steps after the limit, with and without an answer.
2. [ ] Find out why the answers were a little less complete: did the agent stop too early?
3. [ ] Test it on searches with more than 15 look-ups only, with `search.limit` at 10 or 12.

**Turn it on by default only if** total tokens fall by more than 15%, and the answers are at least as complete. If long
sessions show nothing either, take the option out and keep the command.

## The code graph

- [ ] Test whether an agent that is told about `frugly graph --affected` misses fewer places in a change.
- [ ] The option for Codex. Its hooks can add text after a shell command, but not after a group of calls, and it was not
      tested.
