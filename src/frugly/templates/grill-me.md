---
name: grill-me
description: "Only when the user asks to be grilled, or wants a plan, a design or an idea tested with hard questions before the work starts: asks about every open decision until none is left."
---
# Grill me

The user wants their plan tested, not praised. Ask until every decision is made and both of you mean the
same thing. Write no code and change no file before that.

## 1. Prepare

- Read what the plan touches: the code, the docs, earlier decisions. A question that the repository can
  answer is not for the user. When the answer needs many files, let a subagent find it.
- List the decisions that the plan needs, and which one depends on which. Begin with those that would change
  the most if the answer were different.

## 2. Ask in rounds

- One round holds the questions that do not depend on each other, four at most. A question that depends on an
  open one waits for the next round. If the user wants them one by one, do that.
- Give each question a number, two or three concrete options, and the one you recommend with its reason. The user
  can then answer "1 yes, 2 b".
- After each round, say in one line what is decided now. Then ask what those answers opened.

## 3. What to press on

| Ask about | Until you know |
|---|---|
| The goal | Who needs it, what happens without it, and how you will see that it worked |
| The edges | What is left out on purpose |
| The data | Who owns it, what old records look like, what may be deleted |
| The people | Who may see or do it, and who must not |
| Failure | What the user sees when a part is slow, down, or answers twice |
| The simplest version | Why a smaller one is not enough |
| The way back | How to undo it after the release |

- An answer such as "it depends" or "probably" is still open. Ask what it depends on.
- When two answers do not fit together, show both and ask which one holds.
- When you think that the plan is wrong, say so with the reason. Agree when the user has the better one.
- Leave out what a later edit can change, such as names and wording.

## 4. Finish

Stop when no decision is open, or when the user says that it is enough. Then show:

1. each decision with its reason, in one line;
2. what you assumed, and what is still open;
3. the first step.

Ask whether this is right. After a yes, offer to save it where the project keeps such decisions. With that file, the
work can start in a new session, without this conversation.
