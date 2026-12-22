---
name: spec-and-plan
description: "Use when a change is too large for one sitting or several people must agree first: designing a system or a service, writing a spec or a plan, or updating one while the work is running."
---
# Spec and plan

Two documents with two jobs. When they disagree, the spec is right.

| | Spec | Plan |
|---|---|---|
| Answers | What it does, and why | How, in what order, how far |
| Holds | Behaviour, data, errors, limits, decisions with reasons | Steps with files and the command that proves each one |
| Lives | As long as the feature | Until the work is done |

Put them where this repository keeps such documents. If it has no place, use `docs/spec/` and
`docs/plan/`.

## When to write one

| Change | Spec | Plan |
|---|---|---|
| New feature or new public interface | yes | yes |
| New behaviour in an existing feature | update the existing one | when it takes more than one sitting |
| Refactoring in stages | no | yes |
| Bug fix or small change | no, the test says it | no |

## Spec

- Write each rule so that a test can check it. Say what happens in the failing case.
- List what is deliberately left out.
- Changed behaviour goes into the spec before it goes into the code, with a dated line that gives
  the reason.

## Designing a new part

Before the spec, when the change adds a service, a store, a queue, an outside system or a new boundary:

1. **Numbers:** users, requests, data size, growth, how slow and how long unavailable is acceptable. Take them
   from the project or ask. Mark each one that you assume.
2. **The simplest option first:** what the present system can do with a small change. A new part must beat it
   on a number from step 1.
3. **Two or three options** in a table: what each one costs to build, to run and to undo.
4. **Failure:** for each connection, what the user sees when the other side is slow, down, answers twice or
   answers late. Say who owns each piece of data, and how two copies agree again.
5. **Decision:** the choice, the reason, the rejected options, and what would make you decide again. Date it.
6. **The way there:** steps that can each be released and undone, and how you will see that it works.

## Plan

- Every step names its files and the command that proves it. A step without them is not ready.
- Order steps by what depends on what. Each phase ends in something that works.
- Mark a step in the same change that finishes it: `[ ]` open, `[x]` done and proven, `[~]` skipped
  with the reason, `[!]` blocked with the reason.
- When the approach changes, add a dated line that says why.

## Length

Say each thing once. A spec over about 400 lines, or a plan with more than 5 phases, usually means
that the change should be split.
