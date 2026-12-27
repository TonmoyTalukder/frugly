# Privacy

Everything stays on your machine. frugly makes no network calls by itself, and sends no usage data. One command downloads something when you run it:
`frugly graph --parser` fetches [a parser](search.md#a-real-parser) from PyPI.

As a Claude Code plugin it runs these hooks, each with `python3` and the files of the plugin:

| Hook | What it reads | What it keeps |
|---|---|---|
| After a Bash command | The command and its output. After a commit or a check, the transcript too | The full text of an output that it shortened, and when it gave the advice at the end of a stage |
| Before automatic compaction | The transcript of the session | The size of the context window, which model call it postponed, and since when |
| When you send a message | The message, the transcript, the map, and the text of documents that you added | When it last suggested `/compact`, which rows and pages it gave, the time of the message, and how long the computer had been awake |
| After each step of the agent, in a project with a `.frugly.json` | What it searched for and read | Names, paths and line numbers from that, and some words of your last message, to know what the search is about. No code. For 7 days |
| After an update, once for each project | The names of the files, and the lists of packages, such as `package.json` | Which version it told you about |
| Before a message to a subagent | The receiver, and the end of the transcript of that subagent | Which subagent it warned about, and the time of its latest call |
| Before a subagent waits in the shell | The command, and the end of the transcript of that subagent | Nothing |
| After a compaction | The branch, the last commits and the changed files, from `git` | Nothing |

- Saved output can hold what your command printed, secrets included. Only your user can read the files.
  They are in the scratch folder of the session, or in `~/.cache/frugly`. There, old files are removed after 7 days,
  the next time that frugly saves one. Nothing is saved unless you turn on `limit.max_chars`.
- The [knowledge graph](search.md) is in `~/.cache/frugly/graphs`, one file for each project. It holds the names, paths and line
  numbers of your code, and no source text. It is deleted when nobody used it for 30 days. It is built when you
  run `frugly graph`, or in the background when [the graph is chosen](search.md#map-or-graph). `frugly graph --remove` deletes it at once,
  and also the page that `frugly graph --view` makes. That page holds the same names and paths.
- `frugly graph --wiki` and `--flow` write names and paths of your code where you ask for it. `--with` reads another repository on your machine, and
  changes nothing in it.
- `frugly mcp` opens no connection to the network. It answers the program that started it, with names, paths and lines of your code. That program can send them to its model.
- The text of [documents that you add](documents.md) is in `.frugly/text` in the project, and Git ignores it. frugly reads no other PDF, Word file, image or
  video. `frugly graph --drop` deletes the text. For some files it starts a program on your machine, such as `pdftotext` or `whisper`.
- In a project with a `.frugly.json`, each hook also adds a row to `.frugly/findings.md`: numbers and fixed words, with no
  commands, output, file names or branches. Git ignores it. `frugly set findings off` turns it off;
  [beta feedback](beta.md) shows every kind of row.
- `measure` and `agents` read the transcripts on your machine when you run them, and print totals.
- `auto-update on` changes one setting in `~/.claude/settings.json`. Claude Code then downloads new versions from GitHub.
- The skill [`pr-review`](skills.md#comes-with-the-plugin) lets your agent read a pull request with a command such as `gh`, which uses your own sign-in. It posts a comment
  only after your yes.
- `init`, `generate` and `uninstall` change files of a project only when someone runs them. As a plugin,
  `init` and `link` also add a link to the command in `~/.local/bin`.

To delete what frugly kept, delete `~/.cache/frugly`, and `.frugly` in each project. [Security](../SECURITY.md) lists the risks and their limits.
