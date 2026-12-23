# Privacy

Everything stays on your machine. frugly makes no network calls, and sends no usage data.

As a Claude Code plugin it runs these hooks, each with `python3` and the files of the plugin:

| Hook | What it reads | What it keeps |
|---|---|---|
| After a Bash command | The command and its output | The full text of an output that it shortened |
| Before automatic compaction | The transcript of the session | The size of the context window, which model call it postponed, and since when |
| When you send a message | The message and the transcript | When it last suggested `/compact`, the time of the message, and how long the computer had been awake |
| After a compaction | The branch, the last commits and the changed files, from `git` | Nothing |

- Saved output can hold what your command printed, secrets included. Only your user can read the files.
  They are in the scratch folder of the session, or in `~/.cache/frugly`. There, old files are removed after 7 days,
  the next time that frugly saves one. `trim.save_full_output` turns saving off.
- In a project with a `.frugly.json`, each hook also adds a row to `.frugly/findings.md`: numbers and fixed words, with no
  commands, output, file names or branches. Git ignores it. `frugly set findings off` turns it off;
  [beta feedback](beta.md) shows every kind of row.
- `measure` reads the transcripts on your machine when you run it, and prints totals.
- `auto-update on` changes one setting in `~/.claude/settings.json`. Claude Code then downloads new versions from GitHub.
- `init`, `generate` and `uninstall` change files of a project only when someone runs them. As a plugin,
  `init` and `link` also add a link to the command in `~/.local/bin`.

To delete what frugly kept, delete `~/.cache/frugly`, and `.frugly` in each project. [Security](../SECURITY.md) lists the risks and their limits.
