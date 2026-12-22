---
name: access-and-security
description: "Use when a change reads or writes records that belong to a user, team or customer, or touches roles, sign-in, sessions, passwords, secrets, uploads, downloads or exports."
---
# Access and security

## 1. Two questions, two checks

| Question | Example |
|---|---|
| May this user do this? | A role that may export orders |
| On which records? | Only the orders of their own shop |

One check never replaces the other. Find how this project does each one, and use that. Do not build a
second way.

- Put the limit on records into the query itself: for a list, a count, a search, an export and a report,
  and also for one record by its id, an update and a delete.
- An id in the request is a wish, not a right. Check a filter, a parent and every related record it names
  against what the user may see.
- **A user with no records gets no records.** An empty list of allowed ids must never become a query
  without a limit.
- A check that cannot run refuses. An unknown role has no rights.
- Nobody hands out more than they have: no higher role, and no records outside their own.
- Answer the same for "does not exist" and "belongs to someone else", or the answer shows which ids exist.
- A background job and a download link need the same checks as the screen that started them.

## 2. Sign-in and secrets

- Use the sign-in, password and token code that is here. Never write your own hashing or encryption.
- Give the same answer for an unknown user and for a wrong password, and limit the attempts.
- Signing out, a new password and a lost role must end the sessions that exist.
- Never write a password, token or key into code, a test, a log, an address or an error.

## 3. Input that becomes something else

| Input goes into | Do |
|---|---|
| A query, a command, a page | Pass it as a value or escape it with the library. Never join text |
| A file path | Choose the name on the server. For a given name, resolve the path and check it is inside the folder |
| An address that the server calls | Allow only known hosts, and no internal ones |
| A spreadsheet export | Make a cell that starts with `=`, `+`, `-` or `@` plain text |

Uploads: check size and real type before you read the file, and never run or serve it as code.

## 4. Prove it

Write a test for each user who must be refused, not only for the one who is allowed:

- another owner's record: by id, by filter, and as a related record
- the right role with the wrong owner, and the right owner with the wrong role
- a user who has no records at all, and nobody signed in

In the report, name who can now see or do more than before, or say that nobody can.
