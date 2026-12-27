# Changelog

## 0.1.0-beta.13 - 2026-12-27

- **`frugly measure` compares each model with itself.** With `--split`, a move to another model looked like an effect of your change. Now it warns when a fifth of the
  cost or more moved to other models, shows each model before and after in [a table of its own](docs/measurements.md#compare-before-and-after), and adds the cost of one tool use.
- **A subagent does not lose its cache while it waits.** Several `sleep` loops in one step run one after the other, and together they can take longer than the five minutes
  that its prompt cache lives. frugly now [holds the wait that would go over](docs/subagents.md#when-one-waits), and the subagent looks at what is there first. In a replay of
  real sessions this stops 43 of 47 losses. It worked in one live test, and what it saves in use was not measured yet. `subagents.warn` turns it off. In a project with `frugly init`, run it once more to add the hook.
- **A clearer rule for reading saves 14%.** Claude Opus 5.6 repaired four real faults, with the old line and with the new one: [$0.70 and $0.60 for a task](docs/measurements.md#large-reads),
  all repairs right. The rules now say: search first, then read at most about 120 lines at a time, never a whole file. Run `frugly init` once more in a project to get it.
  A limit for long output was tested too. It saved nothing, so it stays off.
- **The trim is gone.** It hid routine lines of passing tests, and it [saved nothing](docs/measurements.md#hiding-routine-output): agents shorten that output themselves.
  An old `trim` in `.frugly.json` does no harm, and `NO_TRIM=1` is no longer needed. `limit.max_chars` stays, and is off as before.

## 0.1.0-beta.12 - 2026-12-27

- `frugly auto-update` shows the commands to update by hand that fit your computer: for Codex, pipx or uv. It only gave a link. With the plugin in Claude Code and
  in Codex, it says that Codex is not updated by itself.

## 0.1.0-beta.11 - 2026-12-27

- **Codex uses frugly now.** Two real questions to Codex, before and after: before, one `frugly graph` failed and the other question was answered without it.
  After, both went to the graph first. To get it, update frugly, run `frugly init` in the project, and enter `/hooks` in Codex.
  - `frugly graph` failed in the sandbox of Codex, because it could not write to `~/.cache`. Now the graph goes into `.frugly` in the project, or stays in
    memory when nothing can be written.
  - `AGENTS.md` names the commands of the graph and `frugly note`. It named neither.
  - The hints of the map and the graph, and the help in a long search, reach Codex. They were kept from it. When your message names frugly, Codex gets the commands.
- **Findings from Codex.** `frugly graph` adds a row by itself, so the file shows whether an assistant asks the graph, also where no hook runs. It says what kind of question it was, never the name.
- **How to trust the hooks in Codex** is now on [the home page](https://tonmoytalukder.github.io/frugly/#codex-hooks), in the README and in the [installation](docs/installation.md#codex-plugin).
- `frugly doctor` says when Codex skips the hooks because nobody trusted them, or when no hook of frugly runs in Codex.
- **A color for every area in the picture.** Only the seven largest had a clear one, and the others looked gray. Now up to 151 areas have a color of their own, and neighbors differ clearly.
- **The boxes of the picture always show something.** In a large project, a kind with few links, such as "inherits", showed no line at all. Now each link gets its line, the files
  without one fade, and each kind says how many links it has. When a choice leaves no link, the page says why.

## 0.1.0-beta.10 - 2026-12-27

- **A PR reviewer.** The new skill [`pr-review`](docs/skills.md#comes-with-the-plugin) reviews a pull request or a branch: what the change promises, the faults with their
  lines, and comments that are posted only after your yes. It is in the plugin, so an update brings it by itself, without `frugly init`. Without the plugin:
  `frugly init --skills pr-review`. The way of working is influenced by [ReviewPilot](https://github.com/UitsHabib/review-pilot).
  - You can correct its list of promises, and it then checks only what changed in the list.
  - A second review checks only what was open and what is new.
  - The report names the files that a person should look at first, and why.
- **The right line for each review comment.** [`frugly comments`](docs/commands.md#review-comments) finds the line from the code that the agent copied, and writes the review
  for GitHub. It sends nothing. The skill `pr-review` uses it before it posts.
- The engineer `pr-reviewer` reads the riskiest code first, gives each finding a level and exact lines, and says "partly" for a promise that is half kept.
  `frugly init` brings the new text into your project when you did not change the file.
- **[The picture](docs/search.md#the-picture) shows how the areas are linked.** In a large project, almost no line between two areas was drawn. Now a band
  joins them, and it is wider when there are more links. A click on an area shows what it is linked to. Small projects have more room and clearer lines.
- **Areas follow the features of the project.** One file that names all routes, or a button that every page shows, pulled unrelated files into one area. Such
  files now stand apart, as "shared by many areas". In JavaScript, TypeScript and Python only imports count, and no longer the same word in two files.
- A page and the route that it sends requests to can now be in one area, and a large area without one topic is split.
- The name of an area is a folder that at least half of its files are in, or what its files are about, such as "leave requests". Before, it could be a folder with
  very few of them. In the picture, all areas have a colour now, and neighbours have different ones.
- **[`--affected` names every file that uses a constant or a component](docs/measurements.md#does-a-change-name-every-file), also without a call.** In JavaScript, TypeScript
  and Python, each import is a link to what it means: under another name, through a file that passes it on, or from `export default`. In a test with 300 names, 300
  answers are complete. Before, there were 268. Tests that put their own version in its place are named.
- A name that comes from a library is no longer taken for one of your own functions, and the same word for another thing in another file is left out.
- Without the parser, a component is found when its tag ends the line, as in `<Button` with the attributes below, and when it is made with `forwardRef` or
  `memo`. In [one project](docs/measurements.md#does-the-picture-show-the-project), 99.7% of the shown components are found. Before, it was 49%.
- With the parser, a page that is loaded with `lazy(() => import(...))` is linked to its file.
- An import in a comment is no link. Minified files, and libraries in a folder called `vendors`, are not read.
- [Three graphs of the same five projects](docs/measurements.md#three-graphs-side-by-side): this version, beta.9 and Graphify, with what got worse too.
- The [home page](https://tonmoytalukder.github.io/frugly/#graph) shows how the graph works as an animation, and the [design article](https://tonmoytalukder.github.io/frugly/architecture.html#graph-design)
  describes how it is built.
- The graph of each project is built again once.

## 0.1.0-beta.9 - 2026-12-24

- `--affected` and `--diff` now keep [calls apart from places that only hand a function on](docs/search.md#ask-the-graph-yourself), such as a file that registers a
  handler for a route. Before, both stood in one list, and an agent took all of them for callers.
- In Go, a type from what a method gives back is known, also through an interface: `job, err := h.jobs.Find(id)`, and then `job.Show()`.
- `--affected` names up to 40 calls that it could not link. Before, it stopped at 8, and an agent searched again by itself.
- [The same test as before, next to Graphify](docs/measurements.md#next-to-graphify), with new questions: no wrong file in twelve answers. Before, there were 16. Without an agent, the files for 284 of 300 functions
  in Go are exactly right. Before, there were 130.
- In Go, more links are right: a bare type name means the same folder and never an imported one, the result of a function from another folder is known,
  and a folder with a dot in its path is read. In TypeScript, a component with the same name as its props is found.
- The graph of each project is built again once, because its file has a new form.

## 0.1.0-beta.8 - 2026-12-24

- The graph is now a [knowledge graph](docs/search.md#what-the-graph-is). It holds named links between definitions, files and documents: calls, imports,
  extends, implements, shows and describes. An answer says what is certain (`called by`) and what is only likely. It also shows comments such as `WHY:` and
  `NOTE:`, and the documents that describe a definition. The [map](docs/search.md#map-or-graph) still comes first.
- `frugly graph --parser` fetches [a real parser](docs/search.md#a-real-parser), tree-sitter, for 31 languages. Fifteen of them are fetched only when your project uses them. Nothing is fetched without this command.
  [The links are right far more often with it](docs/measurements.md#are-the-links-right).
- `frugly graph --view` opens [an interactive picture](docs/search.md#the-picture) of the project, as one page that works without a network.
- `frugly graph path/to/file.ts:name` asks for one definition when several have the same name. `--affected` follows one definition and
  says which others it left out. Before, it mixed them. It names every file, up to 60 for each step. Before, it stopped at 15 functions.
  It also lists calls that stand outside of a function, and in Go it follows an interface when a type and its methods are in different files.
- The [comparison](docs/comparison.md#how-the-agent-finds-code) has a test of both graphs, [frugly and Graphify](docs/measurements.md#next-to-graphify),
  on the same projects and questions. The table there now says that Graphify compares its answers with a text search too.
- Each answer of the graph [checks itself](docs/search.md#ask-the-graph-yourself) with a text search, and shows the calls that it could not link.
  [How often that is right](docs/measurements.md#does-the-self-check-work).
- `frugly graph --diff` shows [what a branch reaches](docs/search.md#what-a-branch-reaches), and which tests cover it. `pr-reviewer` runs it first.
- The graph links [the requests of a frontend to the routes of its backend](docs/search.md#frontend-and-backend). `frugly graph --with ../backend` does it for
  another repository, and lists requests that no route answers. `frugly graph GET /orders/7` shows both sides.
- `frugly graph --ideas docs/spec.pdf` lets a subagent [read a document or a picture](docs/documents.md#ideas-in-a-document) and link its ideas to the code.
- `frugly graph --wiki` writes a page for each area of the project, and `--flow` draws the calls of a function [for Mermaid](docs/search.md#pages-and-drawings).
- `frugly mcp` offers the graph to [other assistants](docs/search.md#other-assistants) that use MCP.
- `frugly set search.mode first` lets the agent [ask the graph before any search](docs/search.md#map-or-graph). `auto` stays the default.
- The search in added documents finds other forms of a word, such as `rounded` and `rounding`.
- `frugly graph` reads your project again once after this update, because the file of the graph has a new form.
- `pr-reviewer` is told to read every commit message in full, with the command for it. Before, the text said only "its commits". With similar
  words, reviewers in two other projects read only the titles, and [missed promises that stood below](docs/measurements.md#the-whole-commit-message).
  `frugly init` updates the file when you did not change it.
- The page about [the design](https://tonmoytalukder.github.io/frugly/architecture.html#graph) explains the graph, what a change reaches, and what the tests showed.

## 0.1.0-beta.7 - 2026-12-23

- `frugly init` is safe in a project that [generates its own files](docs/integration.md#your-project-generates-these-files). When `CLAUDE.md`,
  `AGENTS.md`, `GEMINI.md` or a file in the folder of the subagents has a banner such as `GENERATED FILE` or `DO NOT EDIT`, frugly does
  not write there, and says what to add to the source. Before, the next run of the project's generator removed the rules, or its
  check failed. `frugly uninstall` leaves such files alone too.
- The same for `frugly init --skills` and `frugly agents --slim`: they do not write into a folder or a file that your generator makes.
- `frugly show CLAUDE.md` prints the rules, `frugly show debugger` an engineer and `frugly show ask-first` a skill, for that source.
- A new optional skill, [`grill-me`](docs/skills.md#starter-skills): on request, it tests a plan with hard questions until every decision is made. Add
  it with `frugly init --skills grill-me`. Not measured yet.
- `pr-reviewer` lists what a change promises, and says for each promise whether the code keeps it. Before, it did not notice
  [what was missing](docs/measurements.md#a-promise-that-the-code-does-not-keep). The idea is from
  [ReviewPilot](https://github.com/UitsHabib/review-pilot). `frugly init` updates the file when you did not change it.
- `frugly doctor` does not warn about missing rules in such a project. It warns when the rules there are from another version.
- Fixed: `frugly init` said that the project has no map, although `search.map` named a skill of the project.
- Fixed: an engineer in `.frugly.json` that this version does not know stopped `init`, `doctor` and `suggest` with a traceback, and `frugly set` wrote
  half of a change. Now commands give a clear error and write nothing, the hooks ignore the name, and `doctor` shows it.
- Fixed: [the message after an update](docs/engineers.md#after-an-update-of-frugly) was lost after an error, came again in each worktree, and said that `init` brings an
  engineer when it removes one. In a project with an older copy of frugly inside, it now says to replace that copy first.
- Fixed: a `code-reviewer` of yours did not stop our `pr-reviewer`, and your own agents in `~/.claude/agents/` were not looked at.
- Fixed, with the generator: `init` added engineers that made `CLAUDE.md` too long for `generate`, an engineer from before the source stayed
  after you left it out, and `uninstall` did not name the source and the generated files that it leaves.
- Fixed: an older frugly wrote its older rules over those of a newer one.
- Fixed: in a submodule or another repository inside the project, the hooks used the defaults instead of the settings of the project. And in a
  session that starts in a folder below the settings, the help in long searches did not start. Run `frugly init` once, because
  that hook changed.
- Fixed: two hooks of one session at the same moment could undo what the other one wrote. So a message to an old subagent could be held twice.

## 0.1.0-beta.6 - 2026-12-23

- [Engineers](docs/engineers.md): twenty subagents for the roles of a software team, in any language, from `software-architect` and
  `ui-ux-engineer` to `pr-reviewer`. `frugly init` adds the ones that [fit the project](docs/engineers.md#which-ones-your-project-gets): no frontend engineer for
  an API, no reviewer without Git, and none beside a subagent of yours with the same job. `frugly set engineers` changes the choice, and `off` turns it
  off. The assistant starts one when a task needs it. In small tests they needed 63% fewer tokens than the built-in subagent, with
  results that were as good.
- `frugly skill NAME` prints a skill that the project did not add. [The engineers use it](docs/engineers.md#they-use-our-skills).
- [After an update](docs/engineers.md#after-an-update-of-frugly), the agent tells you once in each project what is new for it, and asks whether to run `frugly init`.
- With engineers in a project, `CLAUDE.md` gets a rule for when to use one, and for several at once without reading the same text again.
- Fixed: [the choice before an old subagent is used again](docs/subagents.md#before-an-old-one-is-used-again) came in only 57 of 141 cases. Claude
  Code keeps copies of old messages in its transcripts, and frugly took the tools in them for running ones.
- Fixed: one unknown key or wrong value in `.frugly.json` turned off all the settings of the project in the hooks. Now they
  ignore that value only, and `frugly doctor` names each one. So a project can use a new setting before everybody has updated.
- Fixed: the limit of look-ups, and the change from the graph to the map, followed chance. Without any real difference it moved in 35 of
  100 cases, and now in 2.
- Fixed: a hook could read the notes of a session while another one was writing them.
- `frugly measure` shows the cost at API prices, and counts days in your time zone.
- [The scripts behind our calculations](docs/measurements.md#repeat-the-calculations) are in the repository. The numbers for old
  subagents were too high and are corrected, and there is a new part about [large reads](docs/measurements.md#large-reads).

## 0.1.0-beta.5 - 2026-12-23

- [PDF, Word, images and videos](docs/documents.md), on request: `frugly graph --add docs/spec.pdf` reads a file once, and then the agent
  gets only the page, chapter or minute that it needs. In a small test an answer from a PDF cost half as much. frugly reads
  only the files that you add, and installs nothing: it uses `pdftotext`, `tesseract`, `ffmpeg` and `whisper` when they are there.
- [The end of a stage](docs/configuration.md#the-end-of-a-stage): after a commit or a passing check above 200,000 tokens, frugly tells you
  what is cheaper: `/compact` for more of the same task, a new session for a new one. `frugly set compact.stage 0` turns it off.
  Run `frugly init` once after the update, so that the rules in `CLAUDE.md` have the new line.
- The comparison with Graphify now says that frugly reads Markdown documents too.

## 0.1.0-beta.4 - 2026-12-23

- The idle rule stays quiet when Claude Code compacts the idle session by itself, in the desktop app and in VS Code. It
  still asks when that is not certain, such as after the computer slept.
- `frugly link` and `frugly init` add the command to your own terminal with the Codex plugin too. Before, they did that
  for the Claude Code plugin only.
- A new optional skill, `architecture-review`, finds code that breaks the structure of a project: skipped layers,
  circles, data with two owners, and a rule that exists twice. Add it with `frugly init --skills architecture-review`.
- `frugly graph` answers questions about your code from a graph: where a name is defined, what uses it, what a change
  reaches, how one definition reaches another, and a map of the project. It reads Python, Go, TypeScript, Java, PHP and
  many others, needs nothing but Python, and later reads only what changed. See [search and the code graph](docs/search.md).
- [The map](docs/search.md#the-map): frugly compares your message with the task table of the `change-workflow` skill, and gives the
  agent the row that fits. So it opens the right files without a search. The table can name a part of a file, as `path:Name`,
  and `doctor` checks it. `frugly set search.map NAME` takes the table of a skill of your own.
- [Map or graph](docs/search.md#map-or-graph): frugly chooses by itself, by the size of the code and by what searches cost in this
  project. In a large project, or when searches get long, it asks the graph and gives the agent the exact lines. It compares, and
  goes back to the map when the graph saves nothing. `frugly set search.mode` changes that.
- [Subagents](docs/subagents.md): before the main agent uses an old one again after its prompt cache is gone, frugly holds the
  message once and lets it choose a new one. Only above 150,000 tokens. `frugly set subagents.warn off` turns it off.
- `frugly agents` shows what each kind of subagent costs and what it starts with. `frugly agents --slim NAME` lets one load only
  the tools that it used: in our test it then started with 5,000 to 16,000 tokens instead of 34,000.
- `frugly measure` shows the calls and the average context of the main thread and of the subagents in rows of their own, and
  the cache writes per call. Before, a change in the use of subagents looked like a change in efficiency.
- Fixed: the gate judged a subagent by the size and the checks of the main thread. A failing test there could hold back the
  compaction of a subagent until its context was full. A subagent now always compacts at once.
- The documentation says [what frugly saves in real use](docs/measurements.md#in-real-use), and what it does not.
- After an update, run `frugly init` once in each project that has the hooks in its settings: there is a new one.
- A new page compares [Claude Code by itself, frugly, RTK and Graphify](docs/comparison.md), and says where frugly adds
  little. It also says how each one finds code.
- The home page has a new design, with the comparison, the common questions, and what the skills changed in tests.

## 0.1.0-beta.3 - 2026-12-23

- `frugly compact-window 200k` changes when Claude Code compacts, for the project or with `--local` only for you.
- `frugly set` shows every setting, and `frugly set <name> <value>` changes one. Before, you had to edit `.frugly.json`.
- A new page lists [every command](docs/commands.md) and its options.
- `doctor` warns about a window below 100,000 tokens, which Claude Code does not take.

## 0.1.0-beta.2 - 2026-12-22

- With the Claude Code plugin, `frugly init` also adds the command to your own terminal, as a link in `~/.local/bin`.
  Before, the command worked only inside Claude Code. `frugly link` does it without `init`, and `init --no-link`
  leaves it out.
- `frugly auto-update on` lets Claude Code update its frugly plugin by itself. It is off until you turn it on, and
  `init` tells you so.
- The README is short now. The details are in `docs/`.

## 0.1.0-beta.1 - 2026-12-22

The first public beta, on GitHub only. Settings and commands can still change before 0.1.0.

New in this beta: a file in each project, `.frugly/findings.md`, logs what the hooks did, without commands, output or
file names. `frugly note` adds a note and `frugly findings` shows where the file is. Share it to help:
[beta feedback](docs/beta.md).

First version as a package. Compared with the internal scripts it replaces:

- The compaction limit follows the model's context window, and one model call is never blocked twice.
  Before, a failing test on a 200k model could block compaction until a request failed.
- The output trim runs after the command. Before, it rewrote the command, so a `cd` was lost and
  permission rules saw a different command.
- Trimmed output is saved in full, and log trimming knows many more kinds of fault.
- Text that only mentions a test command, such as a commit message, no longer counts as a run.
- Descriptions in generated files are quoted, so they are valid YAML.
- The generator does not replace hand-written files, and deletes only its own.
- One configuration file with presets replaces a copy of the scripts in each repository.
- New: `init`, `uninstall`, `doctor`, `measure`, and Claude Code and Codex plugin manifests.
- A repository can hold its own copy of the tool (`launcher`), and `doctor --strict` fails on a warning.
- The gate reads failures from the output too. An agent pipes most test runs through `tail`, and the
  exit status is then that of `tail`. In 446 past sessions this raised the failures it sees from 277 to 2,907.
- New presets: `make`, `java`, `dotnet`, `ruby` and `php`. `node` knows Playwright, Cypress, Turborepo, Nx and Deno.
- `init` keeps Windows line endings and a byte order mark.
- `doctor` finds outdated rules, changed hooks and a personal settings file that overrides the project.
- `init --skills` adds starter skills for any language and framework, with a setup skill that fills in
  the task table from the repository. `doctor` checks the table.
- Five optional starter skills: `spec-and-plan`, `database-changes`, `api-changes`, `access-and-security` and
  `design-styles`. `suggest` lists them with when each one fits.
- `suggest` lists skills and plugins by others that fit some projects. The setup skill suggests at most two.
  The task table can name a skill from a plugin, and `doctor` warns when superpowers and `change-workflow`
  are both on.
- Codex gets the idle rule and the recap, in `.codex/hooks.json` or with the plugin.
- The idle rule reads the lifetime of the prompt cache from the session.
- The gate reads results of tools it does not know, and keeps the earlier result when it cannot tell.
- Naming a tool, such as `cat pytest.ini`, is not a run. A command that was refused is not a result.
- The log trim keeps whole Go, Python, Java and JavaScript traces, and never cuts another command's output.
- A damaged marker, a file that is not UTF-8 or a failed write stops `init`, `uninstall` and `generate`
  before anything changes. Backups are numbered, and `generate --force` makes them too.
- `generate` hands limits such as `disallowedTools` on to Claude Code, and names a key that nothing uses.
- `init` finds toolchains in every folder, and works when `CLAUDE.md` or a skills folder is a link.
- The licence is Apache 2.0.
- `limit.max_chars` can cut long file reads. It is off by default.
