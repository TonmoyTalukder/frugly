# Search and the code graph

`frugly graph` reads your code into a graph and answers questions about it. As an option, frugly also asks it by itself
when a search of the agent gets long.

## Ask the graph

Run these in your project. They work in your own terminal, and with every assistant that can run a command.

| Command | What you get |
|---|---|
| `frugly graph` | The map: areas, where to start in each, the most used files, circles of imports |
| `frugly graph Orders.create` | Where it is defined, what uses it, what it calls |
| `frugly graph "how are refunds rounded"` | The files and definitions that fit these words |
| `frugly graph --affected Orders.create` | What uses it, and what uses that: the places to check after a change |
| `frugly graph --path post_order round_cents` | How one definition reaches another |
| `frugly graph --remove` | Deletes the graph of this project |

```text
$ frugly graph show_money
show_money (func)  shop/money.py:1-2
  used by 2 places: shop/orders.py:6 (Orders.create_order), tests/test_money.py:5 (test_show)
  calls: format_cents shop/money.py:5-6
```

The first command builds the graph. When a name has several definitions, only the uses in files that import the right one
are listed, and the others are counted as `unclear`.

The agent does not use it by itself. Ask for it: *"Use `frugly graph` to find what a change of `Orders.create` reaches."*

## What the graph is

- **One file for each project,** in `~/.cache/frugly/graphs`. It holds names, paths and line numbers, and no source text.
  All sessions and agents share it.
- **It stays up to date.** A file is read again when it changed, and each answer checks its files first, so it never
  names a line that has moved.
- **The first time takes seconds.** 200 files took about 1 second, and 3,400 files about 12. Later, only changes are read.
- **It reads** Python, Go, JavaScript, TypeScript, Vue, Svelte, Rust, Ruby, PHP, Java, Kotlin, C#, Scala, Swift, Dart, C, C++,
  SQL, Protobuf, GraphQL, Prisma, shell scripts, and the headings and code names in Markdown. Files that Git ignores stay
  out, and so do generated files.
- **It uses patterns and indentation, not a full parser.** So it needs nothing but Python, and also reads code that does
  not compile. The price: it can miss a definition with an unusual form, and it does not know types.
- **It goes away.** A graph that nobody used for 30 days is deleted.

The ideas of areas, central files, and links with a level of certainty come from
[Graphify](https://github.com/Graphify-Labs/graphify). The code is our own. Graphify does more: it also reads PDFs, images
and videos, and draws the graph. See the [comparison](comparison.md#how-the-agent-finds-code).

## Help in a long search

This option is off by default, and for Claude Code only. Read [what we measured](#does-it-help) first.

```bash
frugly set search.enabled on
```

1. **It counts.** Every search and every file that the agent reads counts. An edit, a test or a message from you sets
   the count to zero.
2. **In the background it builds the graph,** with the lowest priority, and updates it while you work.
3. **At the limit it asks the graph.** It scores each definition: was it listed by a search but not opened, was its name
   searched for or just read, does it fit the task, is its file linked to the last ones? This needs no extra call to the
   model.
4. **The agent gets the exact place:** up to four definitions that it has not read yet, with their code, next to the result
   that it was waiting for. A file that your permissions keep from the agent is only named.

```text
frugly: 6 look-ups in a row. Likely to matter, and not read yet, from the code graph:
- shop/money.py:12-19 split_total
- shop/api/orders.py:55-90 OrderApi.post
For another name: frugly graph <name>

shop/money.py 12-19:
12	def split_total(total, parts):
13	    share = total // parts
...
```

When the graph has no answer, or the search goes on for three times the limit, the agent gets another advice: give the rest
to a subagent, which returns only the conclusion. A subagent counts for itself.

### The limit moves with your project

The limit starts at 5. In one search out of four, frugly has an answer but does not show it, and only watches how the search
goes on. So it can compare. After 40 searches it moves the limit when the difference is larger than chance:

- The answers saved work: the limit goes down by 1, to 3 at the lowest.
- They did not: it goes up by 2, to 20 at the highest.

It compares the steps and the text after the limit. It cannot see whether the final answer was better. `frugly graph`
shows the limit of your project.

### Does it help?

**In our test, no.** It saved nothing that is larger than chance, and the answers held slightly fewer facts. We asked 20 new questions about four private repositories
with 200 to 5,300 files, with the option off and on, in December 2026, and checked each answer against a list of facts:

| | Cost with it on | Facts in the answer, off and on |
|---|---|---|
| Claude Sonnet | 4% lower, ± 3% | 93% and 90% |
| Claude Haiku | 3% lower, ± 5% | 90% and 88% |

So it stays off. In a long working session each step costs more than in these short tests, so it could save more there. We
have not measured that. If you try it, look at the rows with `search` in your [findings file](beta.md), and tell us.
[All the numbers](measurements.md#search-and-the-code-graph).

### Change it

```bash
frugly set search.limit 8       # start later
frugly set search.adapt off     # keep the limit, and always show the answer
frugly set search.graph off     # only the advice to use a subagent
frugly set search.enabled off   # no counting and no advice
```
