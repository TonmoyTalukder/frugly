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
6. [x] **Cost in `frugly measure`,** with the price of each kind of token, because calls and tokens alone mislead. It also
       [compares each model with itself](measurements.md#compare-before-and-after).
7. [ ] **[Engineers](engineers.md) in real work.** Compare the ones with `model: sonnet` on Sonnet and Opus, try the files in Codex, and take out
       a role that nobody uses.
8. [x] **Large reads.** [Tested](measurements.md#large-reads): a limit of 12,000 characters saves nothing, a clearer rule saves 14%. The rule is in, the
       limit stays off. Still open: the same for reviews, and with Sonnet.
9. [x] **Waits of a subagent that lose its cache.** [Built](subagents.md#when-one-waits). Still open: the `wait` rows in the findings files,
       and `frugly measure`, show whether it helps in use.

Until then: no new part that does not make sessions smaller. What still saves nothing is taken out, as
[the trim was](measurements.md#hiding-routine-output).

## The map and the graph: find out where each one pays

**Status:** [built](search.md#map-or-graph), and on. frugly gives the row of the map with the message, and chooses between the map
and the graph by itself. The graph of 0.1.0-beta.7
[saved nothing](measurements.md#help-in-a-long-search) in our test with short questions. The new one [did in a small test](measurements.md#what-does-a-change-reach).

1. [ ] Test the switch in long working sessions, where one step costs five to ten times as much as in the test. The rows with
       `search` in the findings files show each change, and the tokens behind it.
2. [ ] Test the map with a project and questions that its author did not see.
3. [ ] Find out why the answers with the graph were a little less complete: did the agent stop too early?
4. [ ] Is 500 files the right size? In our sessions, what a search cost depended more on the map than on the size.
5. [ ] Give the row with the message in Codex too.

**Take the graph out of the choice if** it goes back to the map in nearly every project, and keep the command.

## The knowledge graph

- [ ] Functions inside an object, such as the actions of a Zustand store (`{ clear: () => ... }`), are not definitions yet. The graph takes their calls
      for calls of the whole store, so `--affected` names too many files there.
- [ ] In Go, a type counts for an interface when it has methods with the same names. The parameters are not compared, so a call of a small interface, such as
      one with only `Start`, can lead to a type that does not fit.
- [ ] In Go, the graph does not know the type of a variable that runs over a list or a map, such as `for _, order := range orders`. Its calls are shown without a link.
- [ ] Does [`first`](search.md#map-or-graph) save more than `auto` in real sessions? If it does, it could become the default.
- [ ] Repeat the [test next to Graphify](measurements.md#next-to-graphify) with more runs, in projects that are not ours.
- [ ] Test the [routes](search.md#frontend-and-backend) with real projects in more than Go and Next.js, and link calls over GraphQL and gRPC.
- [ ] Test the fifteen new languages with real projects, and add a parser for Dart when there is one from a known source.
- [ ] The option for Codex. Its hooks can add text after a shell command, but not after a group of calls, and it was not
      tested.
