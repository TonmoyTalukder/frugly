---
name: change-workflow
description: "Load first for any task in this repository, before you search or edit. Its table is the map: the files to open, the project skills and the checks for each kind of task."
---
# Change workflow

## 1. Find the task on the map

This table is the map of the project. Pick the row that fits. **Your next step is to open the files it
names,** not to search. For `path:Name`, search for that name in that file and read that range. Of the
project's skills, load only those it names. If two rows fit, use both. If none fits, follow the closest existing example in the code, and say in
the report that a row is missing.

<!-- frugly:unfilled -->
**This table is not filled in yet.** Use the other sections as they are, and tell the user once that
the `frugly-setup` skill fills it in.

| Task | Skills | Look at first | Also update | Prove it with |
|---|---|---|---|---|

## 2. Read narrowly

- Search the project only for what the map does not name. Then read that range, not the whole file.
- Read one existing example of the same kind of change before you write a new one.
- Stop reading when you can name each file you will change.

## 3. Settle what cannot be undone

Stored data, a public interface, access rights: if the request leaves one of these open, use the
`ask-first` skill before you write code.

## 4. Make the change

- Follow the pattern of the code around it. Change nothing that the task does not need.
- Write or change the test in the same step as the code. Test the failing case too.
- Make the "Also update" changes now, not at the end.

## 5. Prove it

- Run the narrowest check that can fail because of this change. When it passes, run the wider check
  of the row once.
- Never weaken a test to make it pass.

## 6. Report

Say what changed, which command proved it with one line of its real output, and what you did not do
or could not run.
