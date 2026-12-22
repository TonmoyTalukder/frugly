---
name: api-changes
description: "Use when an interface that other code calls changes: a route, a request or response field, a status or error code, an event, a webhook, a command option or an exported function."
---
# API changes

## 1. Find who depends on it

Search the whole repository for the route and the field name: clients, generated code, the API
description, examples, request collections, docs, tests. A client in another repository does not show up:
name it in the report.

## 2. Does it break a client?

| Safe | Breaks a client that does not change too |
|---|---|
| A new route | A route, field or value that is removed or renamed |
| A new optional request field | A new required field, or a stricter check |
| A new response field | Another type, unit, format, order or default |
| | A field that can now be empty |
| | Another status or error code for the same case |

- Asked for a breaking change? Add the new form beside the old one, and mark the old one as outdated with
  its replacement. Remove the old form only when the user says that nothing uses it.
- If both cannot exist together, use the `ask-first` skill when it is here.

## 3. Requests

- Check every field at the border: type, length, range, allowed values. Refuse with the name of the field.
- In a partial update, a field that is missing stays as it is, and a field that is empty on purpose is
  cleared. These are two cases.
- Do not take from the request what the server knows better: the owner, the price, the role, the status.
- Say what happens when the same request arrives twice. A payment or an order must not happen twice. A key
  for this that nobody asked for is optional: a request in the agreed form must work.

## 4. Responses

- Send only chosen fields, never a stored record as it is: a field that is added later would leak.
- Send the name of a related record next to its id, so that a screen never has to show an id.
- Follow the names, the wrapper and the paging of the other routes, also when you prefer another form.

## 5. Errors

- Use the status and the error form of the nearest similar route. The usual cases: invalid input, not
  signed in, not allowed, not found, conflict.
- Never send an internal message, a query or a file path to a client. Log it.

## 6. Prove it

- Call the interface the way a client does, not only the function behind it. Test the success, each error
  and the old form that you kept.
- Update what section 1 found: the API description, docs, examples, clients. A changelog, if there is one.
- In the report, name each change that can break a client, or say that there is none.
