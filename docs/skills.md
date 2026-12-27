# Skills

Skills are optional. The [engineers](engineers.md#they-use-our-skills) can use them without adding them. A skill is a set of steps that an agent loads only when a task needs it.

## Comes with the plugin

**`pr-review` is the PR reviewer.** Say "review pull request 42", or enter `/frugly:pr-review 42` in Claude Code. Without a number it takes your branch.

1. It reads the description, the comments and every commit message, and writes down what the change promises.
2. It gives the reading to the engineer [`pr-reviewer`](engineers.md), or to another subagent when your project has none. A few small files it reads itself.
3. You get the faults with their lines, the worst first, and for each promise: kept, partly or missing. It also names three to five files that you should look
   at first, and why.
4. **You can correct the promises,** such as "3 is not needed, and only the owner may cancel". It then checks only the points that changed.
5. It asks which comments to post, and whether to comment, ask for changes or approve. **Before your yes it posts nothing,** and it never merges.

**A second round is short.** When the author has made changes, say "review it again". It says for each open point whether it is solved, and looks for new faults only in
what is new. This also works in a new session, when your first review is on the pull request. "Done" from the author is no proof for it.

It works on a temporary copy, so your open files stay as they are. It does not run code from a fork before you agree. When new commits
arrive before it posts, it looks at them first. The agent writes no line numbers: it copies the code, and [`frugly comments`](commands.md#review-comments)
finds the line. For GitHub it uses the `gh` command, which you have to install and sign in to.

**You get it with the plugin, and new versions of it with each update.** Nothing goes into your project, and no `frugly init` is needed. Without the plugin, add it
with `frugly init --skills pr-review`. The way of working is influenced by [ReviewPilot](https://github.com/UitsHabib/review-pilot) (MIT): first what the
change is for, then the order of reading, findings with exact lines, and a check for new commits. The text is ours. [What it changed in our test](measurements.md#a-review-of-a-pull-request).

## Starter skills

What each skill does, with an example and its full text:
<https://tonmoytalukder.github.io/frugly/skills.html>.

`frugly init --skills` adds three short skills, for any language and framework:

| Skill | What it does |
|---|---|
| `change-workflow` | [The map](search.md#the-map) of the project, and the entry point for each task. Its table says, for each kind of task, which files to open, what else to update and how to prove it |
| `ask-first` | Asks about choices that are hard to undo before any code is written |
| `project-notes` | A place for lessons and decisions that the code does not show. It starts empty |

These are optional. Add the ones that fit, such as `init --skills api-changes,database-changes`, or
all of them with `--skills all`:

| Skill | For |
|---|---|
| `grill-me` | Testing a plan or an idea with hard questions, until every decision is made. Only when you ask for it |
| `spec-and-plan` | Designing a system, and work that needs a written spec or plan |
| `architecture-review` | Finding code that breaks the structure of the project: skipped layers, circles, data with two owners, a rule that exists twice. |
| `database-changes` | Tables, migrations, seed data, and lists that must not run a query per row |
| `api-changes` | Routes, fields, errors and events that other code depends on |
| `access-and-security` | Who may do what, on which records; sign-in, files, exports |
| `design-styles` | Ten visual styles, from skeuomorphism to spatial UI: where each fits, and what goes wrong |

frugly gives the agent the row that fits each message. The table starts empty, because a general one would say nothing about your project. Run
`/frugly-setup` in Claude Code. It reads your CI configuration, build files and git history, shows
you a draft, and saves it only when you agree. Claude Code then asks for permission to write in `.claude/`.

**`grill-me`** starts when you say "grill me on this plan". It asks in rounds of at most four questions, each with a recommended answer, because
one message with four questions costs less than four messages. Say "one by one" if you prefer that. The idea and the name are from
[Matt Pocock's skill](https://github.com/mattpocock/skills) (MIT). The text is ours, and we have not measured it yet.

What they change in practice is in the [measurements](measurements.md#what-the-skills-change).

## Add and remove

```bash
frugly init --skills                          # change-workflow, ask-first, project-notes
frugly init --skills all                      # and all the others
frugly init --skills database-changes         # add one later
frugly init --skills change-workflow          # only this one
```

They go to `.claude/skills/`, and with `--platform claude,agents` also to `.agents/skills/`. When the
generator source folder exists, or with `--rules`, they go there once and `generate` writes both. A
skill that exists already is never replaced. When a generator of your own writes one of these folders, `init` adds nothing to it and says
what belongs in its source. `frugly show grill-me` prints a skill for that. See
[integration](integration.md#your-project-generates-these-files).

The task table in `change-workflow` has these columns:

| Column | Holds |
|---|---|
| Task | One kind of change, in the words of the project |
| Skills | Project skills to load, in backticks |
| Look at first | The best existing example: paths from the root, in backticks. `path:Name` points to one part of a long file |
| Also update | What has to change with it |
| Prove it with | The narrowest check, then the wider one |

`doctor` warns when the table is empty, and when it names a skill, a path or a `path:Name` that does not exist. It
does not check a path with a placeholder such as `<name>`, and it does not run the commands.

`uninstall` removes the setup skill and each starter skill that you did not change.

## Skills by others

`/frugly-setup` looks at whether a well-known skill or plugin fits the project, such as `frontend-design` for a
project with its own screens. It suggests at most two, with the reason, the licence and the install command. You
install them; frugly never does. The table then names them only in the rows where they help.

`frugly suggest` prints the optional starter skills and the [engineers](engineers.md), then a short list of skills and plugins by other
people: when each one fits, what it adds, its licence, its source and the install command. `/frugly-setup` reads the same list.

- They are not part of frugly. Nothing is copied, installed, checked or updated by it.
- A plugin can add hooks that run in every session. Read its source before you install it.
- The full text of a skill loads only when it is used, but its description is sent in every session. Install
  only what the project needs, and one of a group.
- In the task table, a skill from a plugin is written `plugin:skill`, such as
  `frontend-design:frontend-design`. `doctor` warns when `.claude/settings.json` does not turn that plugin
  on, because a teammate then may not have it. `claude plugin install <name> --scope project` turns it on.
  Each teammate still has to install it once.
- [superpowers](https://github.com/obra/superpowers) is a complete way of working, with its own rule for how
  a task starts. Use it or `change-workflow`, not both. `doctor` and `init --skills` say so when both are on.

Not on the list, because it is no plugin: [PlanetScale's skills](https://github.com/planetscale/database-skills)
for MySQL and other databases (MIT). Copy the one you need by hand.

Not on the list either: [REA](https://github.com/morluto/rea) (Reverse Engineer Anything). It is a tool server, not
only a skill. Some of its functions run the program they analyze or attach to it. If you need it, follow its
own setup guide, and check that you may analyze the software: its licence or terms can forbid it.
