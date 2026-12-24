# How the agent finds code

An agent without help searches for a name, opens what comes up, and repeats that. Each result stays in the conversation and is
sent again with every step. frugly gives it two shorter ways to the exact place, and chooses between them by itself:

- **The map:** one skill with a table. For each kind of task, it names the files to open. It costs almost nothing, and
  is enough for a small project.
- **The knowledge graph:** every definition in the code, with what calls it, extends it or describes it. frugly builds it in the
  background when the map is not enough: in a large project, or when searches get long.

## The map

The map is the table in one skill, `change-workflow`. Everything about a kind of task is in one row:

```text
your message  ->  the row that fits  ->  the exact files  ->  the skills and the checks for this task
```

| Task | Skills | Look at first | Also update | Prove it with |
|---|---|---|---|---|
| Change how money is rounded | `-` | `shop/money.py:split_total` | `docs/refunds.md` | `pytest tests/test_money.py` |

- **The row comes with your message.** frugly compares your words with the map, and gives the agent the row that fits, so
  nothing depends on the agent remembering it. When no row fits, it adds nothing.
- **The agent opens the file without a search.** `path:Name` also says which part to read.
- **Before an edit it loads the skill,** for the order of work: read, settle what cannot be undone, change, prove.
- **Only the skills of that row are loaded,** and not every rule of the project.
- **It cannot go wrong in silence.** `frugly doctor` warns when a file or a name in the table does not exist any more.

Add it once. The second command runs in Claude Code: it reads your project, shows you a draft, and saves it when you agree.

```bash
frugly init --skills
```

```text
/frugly-setup
```

Does your project have such a table in a skill of its own? Its first column must be called `Task`. Then name that skill:
`frugly set search.map my-workflow`.

The map works in Claude Code and in Codex. In Codex the agent looks at it by itself, because `AGENTS.md` says so. The row with
your message, and all that follows here, is for Claude Code only.

## Map or graph

frugly decides this for each project. `frugly doctor` shows the choice and the reason.

| What it looks at | What it chooses |
|---|---|
| **The size of the code** | Below 500 files with code, the map. From 500 on, the graph too: the agent still opens the map first |
| **There is no map** | The graph |
| **What searches cost here** | If 40 searches with the map took 10,000 tokens or more each after the fifth look-up, on average, it changes to the graph |
| **Whether the graph saves anything here** | One answer in four is held back, to compare. If searches with answers clearly cost more than those without, it goes back to the map. After that, it needs twice as many tokens to change again |

With the map alone, no graph is built. You can also decide it yourself:

```bash
frugly set search.mode map      # only the map
frugly set search.mode graph    # always the graph
frugly set search.mode off      # no counting and no help
frugly set search.mode auto     # the default: frugly decides
frugly set search.files 1000    # call a project large from 1,000 files on
```

## Help in a long search

1. **It counts.** Every search and every file that the agent reads counts. An edit, a test or a message from you sets
   the count to zero.
2. **At the fifth in a row it helps,** next to the result that the agent was waiting for. This needs no extra call to the model.
   - **With the map:** frugly looks again, with the names that the agent searched for, and gives it a row that it did not get yet.
   - **With the graph:** it gets the exact place, up to four definitions that it has not read yet, with their code. frugly scores
     each definition: was it listed by a search but not opened, was its name searched for or just read, does it fit
     the task, is its file linked to the last ones? A file that your permissions keep from the agent is only named.
3. **After three times as many,** it advises to give the rest to a subagent, which returns only the conclusion. A subagent
   counts for itself.

This is an answer from the graph:

```text
frugly: 6 look-ups in a row. Likely to matter, and not read yet, from the knowledge graph:
- shop/money.py:12-19 split_total
- shop/api/orders.py:55-90 OrderApi.post
For another name: frugly graph <name>

shop/money.py 12-19:
12	def split_total(total, parts):
13	    share = total // parts
...
```

It works only in a project with a `.frugly.json`. The graph is built with the lowest priority, and updated while you work.

### The limit moves with your project

The limit starts at 5. In one search out of four, frugly has an answer but does not show it, and only watches how the search
goes on. So it can compare. It looks at the numbers after each 40 searches, and moves the limit when the difference is clearly larger than chance:

- The answers saved work: the limit goes down by 1, to 3 at the lowest.
- They did not: it goes up by 2, to 20 at the highest.

After 400 searches without a clear difference, it starts again. In a [simulation](measurements.md#repeat-the-calculations) it then moved in 2 of
100 cases without a real difference, and found a saving of 40% in 91 of 100. A small saving, such as 15%, it mostly does not see.

It compares the steps and the text after the limit. It cannot see whether the final answer was better. `frugly graph`
shows the limit of your project.

## Ask the graph yourself

Run these in your project. They work in your own terminal, and with every assistant that can run a command.

| Command | What you get |
|---|---|
| `frugly graph` | The map: areas, where to start in each, the most used files, circles of imports |
| `frugly graph Orders.create` | Where it is defined, what calls it, what it calls, the `NOTE:` and `WHY:` comments in it, and the documents about it |
| `frugly graph --view` | [The picture](#the-picture), in your browser |
| `frugly graph --parser` | Fetches [a real parser](#a-real-parser), once for all your projects |
| `frugly graph "how are refunds rounded"` | The files and definitions that fit these words |
| `frugly graph --affected Orders.create` | What uses it, and what uses that: the places to check after a change |
| `frugly graph --path post_order round_cents` | How one definition reaches another |
| `frugly graph --add docs/spec.pdf` | Reads [a PDF, Word file, image or video](documents.md), so that the answers cover it too |
| `frugly graph --remove` | Deletes the graph of this project |

```text
$ frugly graph show_money
show_money (func)  shop/money.py:1-2
  called by 2: shop/orders.py:6 (Orders.create_order), tests/test_money.py:5 (test_show)
  calls: format_cents shop/money.py:5-6
```

The first command builds the graph. `called by` is certain: the code itself says which definition is meant. `likely called by`
means that only the name points there. Places that hold the name, but where frugly does not know what is meant, are listed after that.

**Several definitions with the same name?** The one that is used most comes first, and the others are named. Ask for one of them with its file:
`frugly graph shop/orders.py:create`. `--affected` follows only that one. Places where the name is no call are listed, and not followed.

You can also ask your agent for it: *"Use `frugly graph` to find what a change of `Orders.create` reaches."*

## The picture

`frugly graph --view` opens your project as a picture. Each dot is a file, and files that belong together stand together in one color.

![The picture of frugly's own graph: files in four areas, with the list of areas on the side](../site/assets/graph.png)

- **Click a file** to see what it defines, what it uses and what uses it. Click a function to follow its calls.
- **Search** for a name or a file. **The boxes at the top** hide a kind of link, the tests or the documents.
- A ring is a test, and a square is a document. In a large project both are off at first.
- With more than 3,000 files, those with the fewest links are left out.

It is one page in `~/.cache/frugly/graphs`. It loads nothing from the network. It shows the names and paths of your project, so share it only
with people who may see the code. `frugly graph --view my-graph.html` writes it to a file of your choice.

## A real parser

Without it, frugly reads code with patterns, and needs nothing but Python. With [tree-sitter](https://tree-sitter.github.io/), a real parser, it knows more: which
type a variable has, and so which of ten functions called `save` is meant.

```bash
frugly graph --parser        # fetch it, once for all your projects
frugly graph --parser off    # remove it again
```

- **This is the only command of frugly that downloads something.** It fetches 16 ready-made files, about 4 MB, from PyPI into `~/.cache/frugly/parsers`. frugly knows
  the checksum of each one, and refuses a file that was changed. Nothing about your project is sent.
- **It reads** Python, JavaScript, TypeScript, Vue, Svelte, Astro, Go, Rust, Java, C, C++, C#, Ruby, PHP, Kotlin, Scala, Swift and shell scripts. Patterns go on
  reading the others.
- **It fits one version of Python.** After an update of Python, run the command again. Until then, patterns read the code.

**How much better is it?** We asked the compilers of Go and TypeScript which function each call means, and compared. In frugly 0.1.0-beta.7,
67% to 89% of the links were right, and it found 53% to 82% of the calls. With the parser, about 99% are right and 97% or more of the calls are found.
[The numbers](measurements.md#are-the-links-right).

## What the graph is

- **A knowledge graph:** it holds definitions, files, sections of documents, and named links between them: calls, imports, extends, implements,
  shows (a component), and describes.
- **One file for each project,** in `~/.cache/frugly/graphs`. It holds names, paths and line numbers, and no source text.
  All sessions and agents share it.
- **It stays up to date.** A file is read again when it changed, and each answer checks its files first, so it never
  names a line that has moved.
- **The first time takes seconds.** 120 files took about 1 second, and 3,500 files about 30. Later, only changes are read. In the background it
  runs with the lowest priority.
- **It reads** Python, Go, JavaScript, TypeScript, Vue, Svelte, Rust, Ruby, PHP, Java, Kotlin, C#, Scala, Swift, Dart, C, C++,
  SQL, Protobuf, GraphQL, Prisma, shell scripts, and the headings and code names in Markdown. Files that Git ignores stay
  out, and so do generated files.
- **It uses patterns, or [a real parser](#a-real-parser) when you fetched one.** Both also read code that does not compile. Patterns can miss a
  definition with an unusual form, and do not know types.
- **It goes away.** A graph that nobody used for 30 days is deleted.

The ideas of areas, central files, and links with a level of certainty come from
[Graphify](https://github.com/Graphify-Labs/graphify), and so does the picture. The code is our own. Graphify does more: it lets a model read documents, images and
videos and links their ideas. frugly reads such files only [when you add them](documents.md), and links a section to the code whose names stand in it. See the [comparison](comparison.md#how-the-agent-finds-code).

## Does it help?

**The map: yes, in a small test.** We asked Claude Haiku four questions about this repository, twice each. When a row fitted, the
agent opened the right file first in 6 of 6 runs. Without the map it always searched the project first. The cost was
17% lower, and the tokens 3%. In real sessions, long searches at the start of the work were rarer with a map too.
[The numbers, and what they do not show](measurements.md#the-map).

**The graph of 0.1.0-beta.7 in a long search: not in our test.** It saved nothing that is larger than chance, and the answers held slightly fewer
facts. We asked 20 new questions about four private repositories with 200 to 5,300 files, without a map, with the graph off and
on, in December 2026, and checked each answer against a list of facts:

| | Cost with it on | Facts in the answer, off and on |
|---|---|---|
| Claude Sonnet | 4% lower, ± 3% | 93% and 90% |
| Claude Haiku | 3% lower, ± 5% | 90% and 88% |

**The new graph, for "what does a change reach": yes, in a small test.** With the parser, Claude Haiku needed 57% fewer tokens than without a graph, over six
questions. The gain was in Go code where many functions share a name. Two of the answers missed files at first, and we fixed the causes. For simple questions
there was no gain. [The numbers, and what they do not show](measurements.md#what-does-a-change-reach).

In a long working session each step costs more than in these short tests, so it could save more there. We have not measured
that, nor the switch between the two. This is why frugly compares in your own project, and goes back to the map when the
graph clearly costs more there. The rows with `search` in your [findings file](beta.md) show what it decided.
[All the numbers](measurements.md#search-and-the-knowledge-graph).

## Change the limit

```bash
frugly set search.limit 8       # help later
frugly set search.adapt off     # keep the limit, and always show the answer
```
