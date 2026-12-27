# Commands

Everything in frugly is set up and changed from the terminal. Run the commands in the folder of your project.
`frugly --help` lists them, and `frugly <command> --help` shows the options.

**Is the command not found?** With a plugin, it works in your own terminal after one step: see
[Claude Code](installation.md#the-command-in-your-own-terminal) or [Codex](installation.md#codex-plugin).

## The usual setup

```bash
frugly init --dry-run        # only show the changes
frugly init                  # set up the project, with the engineers that it needs
frugly init --skills         # add the map; then /frugly-setup in Claude Code fills it in
frugly doctor                # check the setup, and whether the map or the graph is used
frugly set                   # show every setting
frugly compact-window 250k   # optional: compact earlier
frugly auto-update on        # optional: plugin only
```

Then start a new session of your assistant.

## Set up and check

| Command | What it does |
|---|---|
| `frugly init` | Sets up the project: hooks, rules, [engineers](engineers.md) and `.frugly.json`. Run it again after an update of frugly |
| `frugly doctor` | Checks the setup, and says what to run when something is wrong |
| `frugly uninstall` | Takes the hooks and the rules out again. It lists what stays, such as the source of the generator |
| `frugly link` | Adds the command of a Claude Code or Codex plugin to your own terminal. `init` does this too |
| `frugly --version` | Shows the version |

Options of `init`:

| Option | What it does |
|---|---|
| `--dry-run` | Only shows the changes. `uninstall` has it too |
| `--platform claude,agents,gemini` | Which assistants to set up. `agents` is Codex and others that read `AGENTS.md`; `all` is every one |
| `--no-hooks`, `--hooks` | Keeps the hooks out of the project settings, or puts them in. The choice is remembered |
| `--skills` | Adds the [starter skills](skills.md). `--skills all` or `--skills NAME,NAME` adds the optional ones too |
| `--agents NAMES` | Changes which [engineers](engineers.md) (subagents) the project gets. Without it, `init` adds the ones that fit. `all`, `off`, names, or `auto,-NAME` to leave one out |
| `--rules` | Creates the folder `agent-system`, the source for [generated rules](configuration.md#generator-source) |
| `--subagent-model MODEL` | Sets the model for the subagents of Claude Code |
| `--no-link` | Does not add the plugin's command to your own terminal |

`frugly doctor --strict` fails on a warning too. Use it in CI.

## Change the settings

| Command | What it does |
|---|---|
| `frugly set` | Shows every setting. A `*` marks what you changed |
| `frugly set <name>` | Shows one setting |
| `frugly set <name> <value>` | Changes it, for everyone in the project |
| `frugly set <name> default` | Goes back to the default |
| `frugly compact-window` | Shows when Claude Code compacts, and which file says so |
| `frugly compact-window 250k` | Changes that for the project. The default is 300k, and the smallest is 100k |
| `frugly compact-window 250k --local` | Changes it only for you |
| `frugly compact-window default` | Goes back to 300k. With `--local`, it takes your own value out |
| `frugly auto-update` | Shows whether Claude Code updates the plugin by itself |
| `frugly auto-update on` | Turns that on. `off` ends it |

[Configuration](configuration.md#from-the-terminal) has examples, and explains every setting.

## While you work

Mostly the agent runs these. The rules in `CLAUDE.md` tell it when.

| Command | What it does |
|---|---|
| `frugly hold "last step"` | Automatic compaction waits, because the task is almost done |
| `frugly release` | Ends that |
| `frugly note "what happened"` | Adds a note to the [findings file](beta.md) |
| `frugly findings` | Shows where the findings file is, and what is in it |

## Find code

| Command | What it does |
|---|---|
| `frugly graph` | Shows the map of the project: its areas, the most used files, circles of imports |
| `frugly graph Orders.create` | Shows where a name is defined, what calls it and what it calls. Several names, or words in quotes, work too |
| `frugly graph --affected Orders.create` | Shows what uses it, and what uses that. `--depth 3` follows one step more |
| `frugly graph --path FROM TO` | Shows how one definition reaches another |
| `frugly graph --diff` | Shows what [the changes of your branch](search.md#what-a-branch-reaches) reach, and which tests cover them. `--diff release` compares with another branch |
| `frugly graph --with ../backend` | Links the requests of this repository to [the routes of another one](search.md#frontend-and-backend). Without a name, it shows how they fit. `--without ../backend` forgets it |
| `frugly graph GET /orders/7` | Shows who answers a path, and who requests it |
| `frugly graph --flow Orders.create` | Draws what it calls, as text for [Mermaid](search.md#pages-and-drawings) |
| `frugly graph --wiki` | Writes [a page for each area](search.md#pages-and-drawings) of the project to `.frugly/wiki`, or to a folder that you name |
| `frugly graph --add docs/spec.pdf` | Reads [PDF and Word files, images and videos](documents.md), or a folder of them. Without a name, those that changed |
| `frugly graph --add docs/flow.png --text "..."` | Adds one file in your own words |
| `frugly graph --ideas docs/spec.pdf` | Prints a task for a subagent, which reads the file and [links its ideas](documents.md#ideas-in-a-document) to the code |
| `frugly graph --drop docs/spec.pdf` | Forgets what `--add` read from it. Without a name, from all of them |
| `frugly graph --view` | Opens the graph as [a picture](search.md#the-picture) in your browser. With a file name, it writes the page there |
| `frugly graph --parser` | Fetches [a real parser](search.md#a-real-parser) from PyPI, once for all your projects. `--parser off` removes it |
| `frugly graph --remove` | Deletes the graph. The next use builds it again |
| `frugly mcp` | Offers the graph to [other assistants](search.md#other-assistants), which start this command themselves |

[How the agent finds code](search.md) explains the map and the graph, and how frugly chooses between them by itself.

## Review comments

| Command | What it does |
|---|---|
| `frugly comments review.json origin/main` | Finds the line of each review comment, and writes the review for GitHub to `review.ready.json`. It sends nothing. A third name is the newest commit of the change, else it is `HEAD` |

The skill [`pr-review`](skills.md#comes-with-the-plugin) uses it. The agent copies the code that a comment is about, and frugly finds the line number:

```json
{"event": "COMMENT", "body": "Two things.", "comments": [
  {"path": "shop/prices.py", "code": "return 0 if total(order) > 50 else 4.90", "body": "An order of exactly 50 pays."}]}
```

- `event` is `COMMENT`, `REQUEST_CHANGES` or `APPROVE`. `code` can be several lines.
- The code stands there more than once? Then quote the line before it too, or add about where it is, such as `"line": 40`.
- A place outside the difference goes into the text of the review, because GitHub would refuse all of the review.
- With one comment that it cannot place, it writes nothing, and says which one and why.

## Rules, skills and numbers

| Command | What it does |
|---|---|
| `frugly generate` | Writes the rules, skills and agents from `agent-system`. `--check` only reports a difference, for CI. `--force` replaces files that you wrote by hand, and keeps a backup |
| `frugly skill NAME` | Prints a [skill](skills.md), also one that the project did not add. The engineers use it |
| `frugly show CLAUDE.md` | Prints the rules that `init` writes into that file. `frugly show debugger` prints an [engineer](engineers.md), and `frugly show ask-first` a [skill](skills.md). For a project with [its own generator](integration.md#your-project-generates-these-files) |
| `frugly suggest` | Lists the optional skills and the engineers, and skills by others, with when each one fits |
| `frugly measure` | Token use of this project, from the transcripts on your machine. `--split YYYY-MM-DD` compares before and after a date. Cost at API prices, calls and context, with rows of their own for the main thread and the subagents, and a table that [compares each model with itself](measurements.md#compare-before-and-after) |
| `frugly agents` | What the [subagents](subagents.md) of this project cost, what they start with, and what you can change |
| `frugly agents --slim NAME` | Lets this subagent load only the tools that it used, so it starts smaller. `--tools 'Read, Bash'` names them yourself, `--dry-run` only shows it |

`measure` takes `--project FOLDER` for another project, `--all-projects` for all of them, and `--json`.

`frugly hook` is for the assistants: the hooks start it. You never need it yourself.
