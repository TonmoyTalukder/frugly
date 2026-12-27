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

The map works in Claude Code and in [Codex](integration.md#codex). In Codex you have to trust the hooks first, with `/hooks`.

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
frugly set search.mode graph    # always the graph, after the limit
frugly set search.mode first    # the graph before any search
frugly set search.mode off      # no counting and no help: only the commands answer
frugly set search.mode auto     # the default: frugly decides
frugly set search.files 1000    # call a project large from 1,000 files on
```

**`first` does not wait for a long search.** At the first message, frugly tells the agent to ask the graph before it searches. When the agent
searches for a name all the same, the answer of the graph stands next to the result. We did not measure whether this saves more than `auto`,
so `auto` stays the default.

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
| `frugly graph` | The map: areas, where to start in each, the files that many areas share, the most used files, circles of imports |
| `frugly graph Orders.create` | Where it is defined, what calls it, what it calls, the `NOTE:` and `WHY:` comments in it, and the documents about it |
| `frugly graph --view` | [The picture](#the-picture), in your browser |
| `frugly graph --parser` | Fetches [a real parser](#a-real-parser), once for all your projects |
| `frugly graph "how are refunds rounded"` | The files and definitions that fit these words |
| `frugly graph --affected Orders.create` | What uses it, and what uses that: the places to check after a change |
| `frugly graph --diff` | The same for [all changes of your branch](#what-a-branch-reaches), with the tests |
| `frugly graph GET /orders/7` | Who answers this path, and who requests it, [also in another repository](#frontend-and-backend) |
| `frugly graph --path post_order round_cents` | How one definition reaches another |
| `frugly graph --add docs/spec.pdf` | Reads [a PDF, Word file, image or video](documents.md), so that the answers cover it too |
| `frugly graph --wiki`, `--flow NAME` | [Pages and drawings](#pages-and-drawings) for people |
| `frugly graph --remove` | Deletes the graph of this project |

```text
$ frugly graph show_money
show_money (func)  shop/money.py:1-2
  called by 2: shop/orders.py:6 (Orders.create_order), tests/test_money.py:5 (test_show)
  text search: finds no other place
  calls: format_cents shop/money.py:5-6
```

The first command builds the graph. `called by` is certain: the code itself says which definition is meant. `likely called by`
means that only the name points there. Places that hold the name, but where frugly does not know what is meant, are listed after that.

**Each answer checks itself.** A graph can miss a call, and an agent that trusts it would not notice. So frugly also looks for the name as text, and says
what it finds beside the links: `finds no other place`, or the calls and places that it could not link, for you to look at. In our
[test](measurements.md#does-the-self-check-work) it said 988 times that there is no other place, and was wrong twice.

**Several definitions with the same name?** The one that is used most comes first, and the others are named. Ask for one of them with its file:
`frugly graph shop/orders.py:create`. `--affected` follows only that one. A call that stands in no function, such as `const save = handler(orders)`, is
listed with its line. Places where the name is no call are listed, and not followed.

**Used without a call?** A constant, or a component that is only named, has no call to follow. In JavaScript, TypeScript and Python, `--affected` also lists every
file that [imports the name](measurements.md#does-a-change-name-every-file), under any name it has there. Tests that put their own version in its place are named too.

**A call, or only handed on?** `r.Post("/orders", h.Create)` gives `Create` to a router, but does not call it. Each step names the calls first. Such places, and
requests over HTTP in the same repository, come after them under their own heading, with what calls them:

```text
step 2: 1 in the code, 0 in tests
  http/orders.go: Handler.CreateTwice 13-15
step 2, not by calls alone (handed on, only named, or requested over HTTP): 1 in the code, 0 in tests
  route/orders.go: Register 5-7
```

A place in the second list can still break when you change the parameters of the function. A call through an interface counts as a call.

You can also ask your agent for it: *"Use `frugly graph` to find what a change of `Orders.create` reaches."*

## What a branch reaches

`frugly graph --diff` compares your branch, and what you did not commit yet, with the main branch. It follows each function that changed:

```text
$ frugly graph --diff
compared with origin/main (4c1f0a2b9d), with what is not committed: 2 files, 2 definitions outside of tests, 0 of them new
changed:
  shop/money.py: round_cents 4-6, quiet 9-10
removed, but the name is still there:
  old_way (was in shop/money.py): shop/orders.py:9 (other)
what they reach, and what to check:
  step 1: 1 in the code, 0 in tests
    shop/orders.py: total 4-5
  step 2: 1 in the code, 1 in tests
    shop/api.py: show 4-5
    tests: tests/test_orders.py
tests that reach them: tests/test_orders.py
no test found within 2 steps of these (one can reach them another way, such as over HTTP): quiet shop/money.py:9-10
```

`--depth 3` follows one step more. The engineer [`pr-reviewer`](engineers.md) runs this command at the start of a review.

## Frontend and backend

A request such as `fetch("/api/orders/7")` and the function that answers it have no name in common. frugly reads both sides, and links them.
When they are in one repository, this works by itself. For two repositories, name the other one once:

```bash
cd frontend
frugly graph --with ../backend
```

It then lists the requests that have no route in the backend. Look at those first: they are often real mistakes, such as a `PUT` where the backend
has a `PATCH`. After that, `--affected` and `--diff` go on into the other repository. To get this from the side of the backend too, run
`frugly graph --with ../frontend` there.

- **Routes** in Go (net/http, chi, gin, echo), Next.js, SvelteKit, Express, Fastify, NestJS, FastAPI, Flask, Django, Spring, ASP.NET, Rails,
  Laravel, axum and actix. **Requests** with `fetch`, axios and similar clients, `requests`, `httpx`, Dart and Retrofit.
- We tested it on two pairs of real projects, with Go, Next.js and React. The others were tested with small examples only.
- A path that stands somewhere as text, such as `<Select url="/api/shops">`, is named too, because something else sends that request.
- A path that is put together at run time, GraphQL, gRPC and message queues are not linked.
- frugly only reads the other repository. Its place is written to `.frugly/repositories`, which Git ignores.

## Pages and drawings

These are for people. No model writes in them, so they say only what the code says.

- `frugly graph --wiki` writes a Markdown page for each area: where to start, what is used most, what it uses, the routes it answers, the
  comments with a reason, documents, tests and all files. `index.md` leads to them. The next `--wiki` writes them again. It never
  changes a page that it did not write.
- `frugly graph --flow Orders.create` draws what a function calls, and what that calls, as text for [Mermaid](https://mermaid.js.org/). GitHub,
  GitLab and many editors draw it. `--flow "GET /orders/{id}"` starts at the function that answers a path.

Both name the files and functions of your project, so share them only with people who may see the code.

## Other assistants

An assistant that can run commands can use `frugly graph`. For one that uses [MCP](https://modelcontextprotocol.io/) instead, frugly is a server:

```json
{"mcpServers": {"frugly": {"command": "frugly", "args": ["mcp", "--project", "/path/to/project"]}}}
```

Where this belongs differs: many assistants have a file such as `.mcp.json` for it. It offers five tools: find code, what a change reaches, what a branch
reaches, the way between two names, and the map. They only read your code, and nothing leaves your computer except the answers to your assistant.

Claude Code and Codex do not need it. They can run the command, and the tools would take room in every session.

## The picture

`frugly graph --view` opens your project as a picture. Each dot is a file, and files that belong together stand together in one color.
Every area has a color of its own, up to 151 of them. Gray is only for files that many areas share, or that belong to none.

![The picture of frugly's own graph: files in three areas and the lines between them, with the list of areas on the side](../site/assets/graph.png)

- **In a large project,** a band between two areas says that they use each other: the wider, the more links. Come closer to see the single lines.
- **Click an area** in the list to see the areas that it is linked to. The other areas fade.
- **Files that many areas share** stand in the middle: a button that every page shows, or the list of all routes. They belong to no single area.
- **Click a file** to see what it defines, what it uses and what uses it. Click a function to follow its calls.
- **Search** for a name or a file. **The boxes at the top** hide a kind of link, the tests or the documents. The number beside a kind says
  how many links it has. With few links, each one gets its own line, and the files without one fade. When a choice leaves no link, the page says why.
- A ring is a test, and a square is a document. In a large project both are off at first.
- With more than 3,000 files, those with the fewest links are left out.
- Minified files are not read, and neither are libraries in a folder called `vendors`: `vendors/@scope/…`, or one with a minified file beside the
  readable one. Your own code in such a folder is read.

It is one page in `~/.cache/frugly/graphs`, or in `.frugly` when a sandbox does not allow that. It loads nothing from the network. It shows the names and paths of your project, so share it only
with people who may see the code. `frugly graph --view my-graph.html` writes it to a file of your choice.

## A real parser

Without it, frugly reads code with patterns, and needs nothing but Python. With [tree-sitter](https://tree-sitter.github.io/), a real parser, it knows more: which
type a variable has, and so which of ten functions called `save` is meant.

```bash
frugly graph --parser        # fetch it, once for all your projects
frugly graph --parser off    # remove it again
```

- **This is the only command of the graph that downloads something.** It fetches 16 ready-made files, about 4 MB, from PyPI into `~/.cache/frugly/parsers`. frugly knows
  the checksum of each one, and refuses a file that was changed. Nothing about your project is sent.
- **It reads** Python, JavaScript, TypeScript, Vue, Svelte, Astro, Go, Rust, Java, C, C++, C#, Ruby, PHP, Kotlin, Scala, Swift and shell scripts.
- **For fifteen more,** it fetches the parser only when the project where you run the command has such files: Lua, Elixir, Haskell, Julia, OCaml, Perl, Zig,
  Groovy, Objective-C, Solidity, Terraform, PowerShell, F#, GDScript and Fortran. `frugly doctor` says when one is missing. Dart, R, SQL,
  Protocol Buffers, GraphQL and Prisma are read with patterns.
- **Only Go and TypeScript were compared with a compiler.** Perl, Lua, Objective-C and Terraform were tried on real files, where we looked at a
  sample of the links. All others were tested with small examples.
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
  SQL, Protobuf, GraphQL, Prisma, R, shell scripts, the [fifteen more](#a-real-parser) that a parser knows, and the headings and code names in Markdown. Files
  that Git ignores stay out, and so do generated files.
- **It uses patterns, or [a real parser](#a-real-parser) when you fetched one.** Both also read code that does not compile. Patterns can miss a
  definition with an unusual form, and do not know types.
- **It goes away.** A graph that nobody used for 30 days is deleted.

The ideas of areas, central files, and links with a level of certainty come from
[Graphify](https://github.com/Graphify-Labs/graphify), and so does the picture. The code is our own. Graphify does more: it lets a model read documents, images and
videos and links their ideas in one go. frugly reads such files only [when you name them](documents.md#ideas-in-a-document). See the [comparison](comparison.md#how-the-agent-finds-code).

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

**Next to Graphify,** twelve new questions cost 43% less with frugly 0.1.0-beta.9 than without a graph. Four were about a frontend and its backend, and two about a branch. The
answers had every file, and no wrong one. [Both graphs in the same test](comparison.md#the-two-graphs-with-an-agent).

In a long working session each step costs more than in these short tests, so it could save more there. We have not measured
that, nor the switch between the two. This is why frugly compares in your own project, and goes back to the map when the
graph clearly costs more there. The rows with `search` in your [findings file](beta.md) show what it decided.
[All the numbers](measurements.md#search-and-the-knowledge-graph).

## Change the limit

```bash
frugly set search.limit 8       # help later
frugly set search.adapt off     # keep the limit, and always show the answer
```
