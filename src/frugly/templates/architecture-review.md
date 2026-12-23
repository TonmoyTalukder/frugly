---
name: architecture-review
description: "Use to review the architecture of a change, a module or the whole project: layers, the direction of imports, who owns which data, rules that exist twice, and files in the wrong place."
---
# Architecture review

Review the code against the architecture that this repository has, not against one that you prefer. Report
only. Change no code unless the user asks.

## 1. Find the rules first

- **Written:** documents, rule files and import checks. Note the file and the line of each rule, and every
  exception that it allows.
- **Unwritten:** open at least three files of the same kind. What most of them do is the rule. Count it: "9 of 11
  entry points call one service". A layer that is missing everywhere is a decision, not a mistake.

Then write at most ten lines: the layers, who may call whom, who owns each piece of stored data, and where a new
file goes.

## 2. Search for each kind of break

Search the whole area for each row, also when an earlier row gave results.

| Break | Proof |
|---|---|
| A call that skips a layer or goes back up | The import or the call |
| Parts that need each other in a circle | Every import of the circle |
| Data that is written by a part that does not own it | Every place that writes it |
| One business rule in two places | Both places, and an input where they differ |
| An inner type, such as a stored record, that leaves through a public interface | The path from the store to the outside, and a field that should stay inside |
| A slow outside call while a transaction or a lock is open | The start, the call and the end |
| A file in the wrong place, or a generated file that was edited | The rule, and the file |

## 3. Try to disprove each finding

Drop it when a document allows it, when its neighbours do the same on purpose, or when it is a test, a one-time
script or generated code. When a document and most of the code disagree, report that the document is out of date.

## 4. Report

Order by the damage it can do. For each finding:

- the file and line, the rule, and where the rule comes from;
- what goes wrong, with an example, and the smallest change that fixes it.

Put at most three opinions in a part of their own. Say what you checked and what you did not. "No break found" is
a good result. When the same break is there three times, suggest an automatic check and not one more document.
