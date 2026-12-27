# Security

Report a vulnerability privately with "Report a vulnerability" on the repository's Security tab.
Do not open a public issue for it.

## What it can do on your machine

| Risk | What limits it |
|---|---|
| A hook changes what runs | No hook changes a command, so permission checks see the command the agent wrote. One can refuse a command: a [long wait of a subagent](docs/subagents.md#when-one-waits) |
| Saved output holds secrets | Nothing is saved unless you turn on `limit.max_chars`. The files are then readable by your user only, in the session scratchpad or for 7 days in `~/.cache/frugly` |
| A cut output hides a fault | The limit is off by default. It cuts only reads and searches, never a test run, and the line in the gap names the full output |
| A setup command damages settings | Settings that cannot be parsed stop the command before it writes. Each changed file has a `.bak` copy, and an earlier copy is never overwritten |
| `generate` deletes your files | It deletes only stale files that start with its own header, and keeps a backup of a file that `--force` replaces |
| The findings file tells something private | The hooks write only numbers and fixed words to `.frugly/findings.md`. Notes are free text, so the file asks you to read it before you share it. Git ignores it, it never follows a link, and `findings` turns it off |
| An update brings unwanted code | Automatic updates are off until you run `frugly auto-update on`. Without them, you decide when a new version runs |
| Your usage data leaves the machine | There are no network calls. `measure` reads usage numbers and prints totals |

A repository's `.frugly.json` can hold regular expressions that run in the hooks. A slow pattern
is stopped by the 15-second hook limit. Use the same care as for other project hooks.
