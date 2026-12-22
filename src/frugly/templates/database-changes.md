---
name: database-changes
description: "Use when stored data changes: a table, column, index or constraint, a migration, seed data, or a query that loads a list or its related records."
---
# Database changes

## 1. Find how this project does it

- Read the newest migration, and use the tool that made it. Never edit a migration that may have run
  somewhere else: add a new one.
- Find the database and its version in the configuration, not from habit. They differ in what blocks
  writes, what a transaction can undo, and how a unique rule treats empty values.
- Read what a generator wrote before you trust it.

## 2. The shape

- Put a rule in the database too: required, unique, reference, allowed values. A check in the code alone
  fails when two requests arrive together.
- Ask what a unique rule is unique *within*: everything, one customer, or only active rows. Many
  databases allow any number of rows with an empty value.
- Choose what happens to the children when a parent is deleted. Do not leave it to the default.
- Index what you search, join and sort by. A reference column does not always get an index by itself.
- Money is an exact number, never a floating one. A point in time has a time zone.

## 3. Changing data that exists

Old rows must fit the new shape, and during a release old and new code run at the same time.

| Change | Safe order |
|---|---|
| Add a required field | Add it optional, fill the existing rows, then make it required |
| Rename, or change a type | Add the new one, write both, copy, read the new one. Remove the old one in a later release |
| Remove | Stop using it in the code and release that. Remove it later |
| Add a unique rule or another limit | Assume that old rows break it, also when you cannot see the live data. The migration repairs them first, by a rule you can explain, and keeps each value it removes. One that just fails on them stops the release |
| Index a large table | Build it without blocking writes, when the database can |

- Fill many rows in batches that can start again, apart from the change of the structure.
- Say how to undo the change. If undoing loses data, say that too.
- Not released yet, or no rows? Then one step is enough.

## 4. Lists

A list that runs one query for each row returns the right data and passes every other test. It fails when
the table grows.

- Load related records in the same query, or in one more query for the whole page.
- **A new or changed list needs a test that counts queries**, also when the code looks right today: the next
  change breaks it. Count them for 1 row and for 5 rows, and compare. Zero means the counter does not work.
- Every list has a limit and a fixed order. End the order with a unique field, or pages repeat rows.

## 5. Seed data

- A second run changes nothing. Find a row by a stable key, not by a label that a user can edit.
- Never overwrite or switch on again what a user changed. Write a parent and its children in one
  transaction.

## 6. Prove it

Run the migration on a throwaway database that holds rows of the old shape, with the awkward ones: empty,
duplicate, very long. Check that they survived. Never test on a shared database.
