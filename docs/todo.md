# TODO

Ideas that are written down but not built. Nothing here is a promise.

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
