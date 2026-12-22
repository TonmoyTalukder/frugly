---
name: ask-first
description: "Use before writing code when the request leaves open a choice that is hard to undo: stored data, a public interface, ownership, access rights, deletion or a new dependency."
---
# Ask first

A question takes the user a few seconds. A wrong guess about one of these costs a data migration, a
breaking release or lost data.

## 1. Look before you ask

Read the closest existing example, the docs and the history of the code. Try it, when a short
experiment gives the answer. Ask only what the repository cannot tell you.

## 2. What to ask about

| Open choice | Why it is hard to undo |
|---|---|
| The shape of stored data: fields, types, required or not, unique or not | Real rows must be migrated, and some values cannot be converted back |
| Exact values that are stored or matched on: seed data, codes, enum names, keys | Changing one later leaves old rows behind or breaks the match |
| A public interface: URL, field name, event, command option, exported function | Someone else's code depends on it from the first release |
| Which part of the system owns the data | Moving it later touches every reader and writer |
| Who may see or do something | Too wide exposes data, and nobody reports it |
| Deleting or overwriting data | It may have no copy |
| A new dependency or outside service | Everyone who builds or runs the project then depends on it |
| "The same as X" | Find where the new thing differs from X, and ask about exactly that |

Do not ask about names, messages, layout or anything else that a later edit can change.

## 3. How to ask

- Ask everything in one message, before the code.
- Give concrete options with your recommendation first, and say what each one costs.
- When nobody can answer, take the option that is easiest to undo and say so in the report.

## 4. After the answer

- Build what the user chose. If you disagree, say so in one sentence.
- Write the decision and its reason where the project keeps them. Without such a place, use the
  `project-notes` skill if it is here.
- Add a test for a value or a shape that must not change by accident.
