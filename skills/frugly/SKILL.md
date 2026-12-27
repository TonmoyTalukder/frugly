---
name: frugly
description: "Use when the user says to use frugly, also for a question about code: where a name is defined, what uses it, what a change reaches. Also when setting up, checking or changing frugly in a repository, when its hooks hold a wait or postpone compaction, or when measuring token use."
---
# frugly

The plugin puts the `frugly` command on the PATH of this session. In the user's own terminal it works after
`frugly init` or `frugly link`. When the command is not found, as in Codex, start it from the plugin: `bin/frugly` is
two folders above the folder of this file. Run it once with `link`, and after that `frugly` works. In a sandbox `link`
cannot write, so start it with its full path there: `python3 <that path> graph NAME`.

**For a question about code,** run `frugly graph NAME` or `frugly graph --affected NAME` before a text search. The answer
has path and line, and it says what a text search finds beside it, so do not search again for the same name.

| Need | Command |
|---|---|
| Set up a repository | `frugly init --dry-run`, show the user the changes, then `frugly init` |
| Make the command work in the user's own terminal | `frugly link` |
| Let Claude Code update the plugin by itself | Ask the user first, then `frugly auto-update on` |
| Add starter skills | `frugly init --skills`, then the user runs `/frugly-setup` |
| See optional skills, and skills by others | `frugly suggest`; the user installs them |
| Change when Claude Code compacts | `frugly compact-window 250k`; with `--local` only for this user |
| See or change any other setting | `frugly set`, `frugly set <name> <value>`, `frugly set <name> default` |
| Find where a name is defined, what calls it, what a change reaches | `frugly graph <name>`, `frugly graph --affected <name>`; without a name, the map of the project |
| Review a pull request | The skill `pr-review` of this plugin |
| See what the branch reaches, and which tests cover it | `frugly graph --diff` |
| Follow a request from the frontend to the backend | `frugly graph GET /orders/7`. For another repository, once: `frugly graph --with ../backend` |
| Link the ideas of a document or picture to the code | `frugly graph --ideas <file>`, and give the task that it prints to a subagent. Only when the user asks for it |
| Write pages or a call diagram for people | `frugly graph --wiki`, `frugly graph --flow <name>` |
| Show the user a picture of the project | `frugly graph --view`. Exact links need the parser, which is a download from PyPI: `frugly graph --parser`, only when the user agrees |
| Use a PDF, Word file, image or video that the user names | `frugly graph --add <file>`, then `frugly graph "<words>"`. Only when the user asks for it. If a program is missing, look at the file once and add `--text "<what it shows, with its names and numbers>"` |
| Choose how code is found: by itself, the map, the graph | `frugly set search.mode auto`, or `map`, `graph`, `first` (the graph before any search), `off` |
| Check the setup | `frugly doctor` |
| Postpone compaction near the end of a task | `frugly hold "<step>"`, then `frugly release` |
| Render rules, skills and agents from one source | `frugly generate` |
| Write down what went wrong with frugly | `frugly note "<what happened>"`: no names, code or secrets |
| Show the findings file | `frugly findings`; the user reads it before sharing it |
| Compare token use before and after a date | `frugly measure --split YYYY-MM-DD`. When it warns that the models changed, compare each model with itself |
| Change the engineers (subagents for a role) | `init` adds the ones that fit; `frugly suggest` lists all; `frugly set engineers auto,<name>,-<name>` |
| See what the subagents cost | `frugly agents` |
| Make a subagent start smaller | `frugly agents --slim <name> --dry-run`; show the user which tools it would lose, and write it only on their word |
| Remove it | `frugly uninstall --dry-run`, then `frugly uninstall` |

- `init` changes `CLAUDE.md` and `.claude/settings.json`, and for Codex `AGENTS.md` and `.codex/hooks.json`.
  Run it only when the user asks for it. When it says that automatic updates are off, ask the user whether to turn
  them on. With this plugin on, add `--no-hooks`.
- A line that starts with `[frugly limit:` names a file with the full output. Search that file
  before you run the command again.
- A wait of a subagent can come back with "not run": its cache would be lost. Look at what is there, then wait again in a new step.
- After several look-ups in a row, a hook names the fitting rows of the map, the table in the `change-workflow` skill, or
  adds places from the graph with their lines. `frugly doctor` says which of the two is used here, and why. These lines are the lines of the files as they are now, so do not open them again.
- A message to a subagent can come back with "not sent yet": its cache is gone. Start a new one with a short brief, or send
  the same message again when the work needs what the old one knows.
- Compaction is postponed while the latest test, build or lint run failed. A passing run ends that.
- The settings are in `.frugly.json`. Change them with `frugly set`, and only when the user asks for it. It applies to
  everyone in the project. `docs/commands.md` and `docs/configuration.md` in the repository of frugly
  explain every command and setting.
