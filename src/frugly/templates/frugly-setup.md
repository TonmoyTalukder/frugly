---
name: frugly-setup
description: "Only when the user asks for it: fill in or refresh the task table of the change-workflow skill from what this repository really contains."
disable-model-invocation: true
---
# Set up the project skills

Fill in the table in {entry} for this repository. Every cell must come from a file you read or a
command you ran here. What a framework usually does is not evidence: projects differ, and a wrong row
is worse than a missing one.

## 1. Collect facts

Read only. Start with the first source; it is the most reliable.

1. **CI configuration:** the commands that must pass. Then the scripts of the package or build files,
   the task runner, and any container setup a check needs.
2. **Parts:** each folder with its own package or build file is a part. A repository can hold several,
   in different languages. Note how to test one part, and one single test in it.
3. **Written rules:** README, contributing guide, pull request template, agent rules, structure docs.
4. **History:** which files change together. This shows what people must remember to update.

   ```bash
   git log -n 100 --no-merges --name-only --format='--- %s'
   ```

5. **The code:** `{launcher} graph` lists its areas, where each starts, and the files that most others use.
6. **One example** of each common kind of change: open a commit that made one, with `git show --stat`.

## 2. Draft the table

- 5 to 12 rows, for the kinds of change that the history shows most, and none that never happens here.
- **Task:** in the words this project uses. In a repository with several parts, name the part.
- **Skills:** the project's own skills for that kind of work, in backticks, or `-`. Leave out
  `ask-first`, because section 3 of the skill says when to use it, and `project-notes` while it has no
  notes.
- **Look at first:** one or two full paths from the root of the repository, in backticks, never
  shortened with `...`: the best existing example, not a whole folder. In a long file, add the name but no
  line number: `src/orders.py:create_order`.
- **Also update:** what the history shows is changed together with it, such as docs, generated files,
  translations, a changelog or a client. This column is the most valuable one.
- **Prove it with:** the narrowest command first, then the wider check. Read what a command
  does, then run it once if it is safe. Do not run one that installs, downloads, deploys, publishes,
  deletes, or changes a shared database. Tell the user which ones you did not run.
- Write `<name>` for the part of a path or a command that differs each time. Escape `|` as `\|`.

## 3. Look for more skills

`{launcher} suggest` lists our optional skills and subagents, then skills by other people, and when each one fits.

- Suggest one only when the facts from step 1 show that it fits. A subagent is for work that comes back often. By others: at most two, and one of a
  group. Suggesting none is a normal result, and a skill the project already has makes a similar one useless.
- For each, give the reason from this repository, the commands, what it adds and its licence.
- Never install one yourself, also not when the user agrees: the user runs the commands.
- Put its name in the **Skills** column only when the list says it is already on, or after the user has
  installed it, and only in the rows where it helps.

## 4. Show it before you write it

Show the user the whole table, what you suggest from step 3, and what you were not sure about.
Ask for corrections. Write nothing until they agree.

## 5. Write it

1. Put the table in {entry}. Remove the `frugly:unfilled` comment and the paragraph under it.
2. If you found a surprise that is not written down anywhere, propose it as a first entry for the
   `project-notes` skill when that skill is here.
3. Run `{finish}`, and correct every warning about the table. Tell the user what is left.

Run this skill again when the structure or the commands of the project change.
