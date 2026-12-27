# Installation

> There is no PyPI package yet, so `pipx install frugly` does not work. Use the commands on this page.

## What you need

- Python 3.10 or later. Check with `python3 --version`. There are no other packages to install.
- Git.
- Linux or macOS. Windows is not tested.
- [Claude Code](https://code.claude.com/docs), Codex, or another assistant that reads `AGENTS.md` or `GEMINI.md`.

Installing gives you the command. It changes no project until you run `frugly init` there.

## Which method

| Method | Choose it when | The hooks run for |
|---|---|---|
| [pipx or uv](#pipx-or-uv) | You want the command in every project | Everyone who has the command |
| [Claude Code plugin](#claude-code-plugin) | You use Claude Code only. The [terminal command](#the-command-in-your-own-terminal) comes with the first `init` | Everyone who has the plugin |
| [Codex plugin](#codex-plugin) | The same, for Codex | Everyone who has the plugin and trusts its hooks |
| [A copy in the repository](#a-copy-in-the-repository) | A team or CI must work with nothing to install | Everyone who clones the repository |
| [From a local copy](#from-a-local-copy) | You change its code | You |

Use one source for the hooks in a project: the plugin, or the project settings. With both, they run twice.
`frugly doctor` reports that.

## pipx or uv

```bash
pipx install git+https://github.com/TonmoyTalukder/frugly
```

```bash
uv tool install git+https://github.com/TonmoyTalukder/frugly
```

These commands install the newest state of `main`. For exactly this beta, add its tag:

```bash
pipx install git+https://github.com/TonmoyTalukder/frugly@v0.1.0-beta.11
```

Check it:

```bash
frugly --version
```

When the command is not found, run `pipx ensurepath` or `uv tool update-shell`, then open a new terminal.

Now [set up a project](integration.md).

## Claude Code plugin

In Claude Code 2.1.275 or later:

```text
/plugin install frugly --marketplace TonmoyTalukder/frugly
```

Or in a terminal:

```bash
claude plugin marketplace add TonmoyTalukder/frugly
claude plugin install frugly@frugly
```

Add `--scope project` to the second command to turn it on for everyone who works in that repository.

The plugin supplies the hooks, two skills (frugly itself and the [PR reviewer](skills.md#comes-with-the-plugin)), and the `frugly` command for the agent. To write the rules and the
configuration of a project, ask in a session:

```text
Set up frugly in this repository. Show me the dry run first.
```

`init` sees that the plugin is installed and puts no second copy of the hooks in the project settings.

### The command in your own terminal

Claude Code gives the command of a plugin to its own sessions only. So right after the installation, your terminal
answers `command not found: frugly`. The first `frugly init` in a session fixes that: it adds a link in `~/.local/bin`
and tells you. `init --no-link` leaves it out.

To add it without `init`, ask Claude Code to run `frugly link`, or run this yourself:

```bash
mkdir -p ~/.local/bin && ln -s ~/.claude/plugins/marketplaces/frugly/bin/frugly ~/.local/bin/frugly
```

`~/.local/bin` must be on your `PATH`. The link stays correct after an update of the plugin. An existing `frugly`
command, such as the one from pipx, is not replaced.

### For one session

To try the plugin for one session, without installing it:

```bash
claude --plugin-dir /path/to/frugly
```

claude.ai and Cowork do not install plugins that have a `bin/` folder.

## Codex plugin

```bash
codex plugin marketplace add TonmoyTalukder/frugly
codex plugin add frugly@frugly
python3 ~/.codex/.tmp/marketplaces/frugly/bin/frugly link
```

The first two install the plugin. The third adds the `frugly` command to your own terminal, as a link in
`~/.local/bin`: Codex does not do that. That folder must be on your `PATH`. Then set up a project with
`frugly init --platform agents`.

**Then trust the hooks:** open Codex, enter `/hooks`, look at the hooks of frugly and trust them. Codex skips them until you do, and
asks again when an update changes one. [What Codex gets from them](integration.md#codex)

The third command needs Codex to keep its marketplaces in that folder, as version 0.147 does. When the file is not there,
[install frugly with pipx or uv](#pipx-or-uv) too.

Without the plugin, `init` writes the same hooks to `.codex/hooks.json`. With it, `init` adds no second copy.

## A copy in the repository

Nobody has to install anything: the hooks start the copy with the `python3` on the machine. This is the
surest method for a team and for CI.

1. In your project, copy the tool:

   ```bash
   git clone --depth 1 https://github.com/TonmoyTalukder/frugly /tmp/frugly
   mkdir -p tools/frugly
   cp -r /tmp/frugly/{bin,src,LICENSE,NOTICE} tools/frugly/
   ```

2. Let it find the toolchains:

   ```bash
   python3 tools/frugly/bin/frugly init
   ```

3. Add the path of the copy to `.frugly.json`:

   ```json
   {
     "launcher": "tools/frugly/bin/frugly",
     "presets": ["node", "php"]
   }
   ```

   Keep the `presets` that `init` found.

4. Run `init` again. The hooks and the rules now use the copy:

   ```bash
   python3 tools/frugly/bin/frugly init
   python3 tools/frugly/bin/frugly doctor --strict
   ```

5. Commit `tools/frugly/` and the [files that `init` wrote](integration.md#4-commit-the-files).

Do not edit the copy. To update it, copy the four items again and run step 4.

## From a local copy

With a clone or a folder on your machine, any of these works:

```bash
pipx install /path/to/frugly
```

```bash
ln -s /path/to/frugly/bin/frugly ~/.local/bin/frugly
```

```bash
claude --plugin-dir /path/to/frugly
```

With the link, a change in the folder is active at once. `~/.local/bin` must be on your `PATH`.

Next: [set up a project](integration.md). [Commands](commands.md) lists every command.

## Update

| Method | Command |
|---|---|
| pipx | `pipx install --force git+https://github.com/TonmoyTalukder/frugly` |
| uv | `uv tool install --force git+https://github.com/TonmoyTalukder/frugly` |
| Claude Code plugin | `claude plugin marketplace update frugly`, then `claude plugin update frugly@frugly` |
| Codex plugin | `codex plugin marketplace upgrade frugly`, then `codex plugin add frugly@frugly` |
| A copy in the repository | Copy it again |

In Codex, `codex plugin marketplace add` does not refresh a copy that is already there. Without `upgrade`, Codex installs the
old version again. `frugly auto-update` shows the commands that fit your computer.

### Automatic updates

Claude Code can update its plugin by itself:

```bash
frugly auto-update on
```

It then looks for a new version in the background during a session, and uses it from the next start or after
`/reload-plugins`. `frugly auto-update off` ends that, and `frugly auto-update` shows whether it is on.

- It is off until you turn it on, because new code then runs on your machine without another question. `init` tells you
  when it is off, and Claude Code asks you during the setup.
- The command sets `autoUpdate` for the frugly marketplace in `~/.claude/settings.json`. The menu `/plugin` has the same
  switch, under **Marketplaces**.
- frugly itself makes no network calls: Claude Code does the update.
- pipx, uv, the Codex plugin and a copy in a repository have no automatic update. There, `frugly auto-update` shows the
  commands for pipx, uv and Codex.

### After an update

Restart Claude Code after an update of its plugin. It updates only when the version number is a new one, so a
change without a release does not arrive.

Then each project needs `frugly init` once, for new rules and [engineers](engineers.md#after-an-update-of-frugly). In Claude Code, the agent
asks you at your first message in that project. `frugly doctor` says it too. The [changelog](../CHANGELOG.md) lists what changed.

## Remove

First take it out of each project, while you still have the command:

```bash
frugly uninstall --dry-run
frugly uninstall
```

This removes the hooks, the rules block, and the starter skills that you did not change. It names what it
leaves in place, such as `.frugly.json`, the backups and the folder `.frugly` with your [findings](beta.md). Files that `generate` wrote stay too.

Then remove the tool: `pipx uninstall frugly`, `uv tool uninstall frugly`,
`claude plugin uninstall frugly@frugly` or `codex plugin remove frugly@frugly`.
With a plugin, delete the link in your terminal too: `rm ~/.local/bin/frugly`.
Saved outputs in `~/.cache/frugly` are safe to delete.
