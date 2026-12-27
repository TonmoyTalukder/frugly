# Integration

How to add frugly to a project in any language. [Install it](installation.md) first. The steps are the
same everywhere; what differs is which commands count as checks, and
[your toolchain](#by-toolchain) has the details.

## 1. Set up

```bash
cd your-project
frugly init --dry-run
frugly init
```

`init` looks for files such as `go.mod`, `package.json` or `composer.json` in every folder and turns on the
matching presets. Read its last lines: they name the toolchains it found.

It writes `.frugly.json`, the hooks in `.claude/settings.json`, a marked rules block in `CLAUDE.md`, and the
[findings file](beta.md) of the beta.

It sets up Claude Code. For more assistants:

```bash
frugly init --platform claude,agents,gemini
```

`agents` writes `AGENTS.md`, and the hooks for Codex. Open Codex in the project and enter `/hooks` to trust them.

**You already have a `CLAUDE.md` or hooks?** They stay. `init` adds a marked block at the end of the file,
adds its hooks beside yours, and saves the previous version as `<name>.bak`.

### Your project generates these files

Some projects write `CLAUDE.md`, `AGENTS.md` or the files in `.claude/agents/` and `.claude/skills/` with a generator of their own. The next run of it
would take out what frugly added. So `init` looks for a banner near the top of these files, such as `GENERATED FILE` or
`DO NOT EDIT`, and does not change a file that has one. It names what to add to your source, and these commands print it:

```bash
frugly show debugger    # an engineer; init lists the ones that fit
frugly show ask-first   # a skill; init --skills lists them
frugly show CLAUDE.md   # the rules
```

1. Add the engineers and skills that you want first, because the rules have a part about them. Then add the rules, and run your generator.
2. Keep the two lines `<!-- frugly:start -->` and `<!-- frugly:end -->` around the rules. With them, `frugly doctor` can tell you
   after an update that the rules are from another version. It cannot do that for engineers and skills.
3. When your generator writes one text into all the files, take the rules of `CLAUDE.md`. `doctor` accepts them in the others.

4. For the task table of `change-workflow`, tell your assistant: run `frugly show frugly-setup` and follow it.

`frugly agents --slim` does not change such a file either. It prints the line for your source.

`init` still writes `.frugly.json` and the hooks in `.claude/settings.json` and `.codex/hooks.json`, because a JSON file has no
place for a banner. If your project generates those too, use `frugly init --dry-run` first.

**frugly took a file of yours for a generated one?** The message shows the line that it found. Change that line, and run `init` again.

## 2. Check

```bash
frugly doctor
```

Every line should start with `ok`. A `note` is only information. A `warning` or an `error` says what to run.

Then see it work. Start a **new** session in the project and ask the agent to run your tests. After a long
passing run, the output ends with a line such as:

```text
[frugly trim: exit status 0, 40 routine line(s) of go test hidden; full output: ...]
```

Short output, piped output, verbose runs such as `go test -v`, and failing runs are not trimmed. Only some tools are; see the table below.

## 3. Change the settings, if you want

The defaults fit most projects. To see and change them:

```bash
frugly set
frugly compact-window 250k
```

The second command lets Claude Code compact earlier than at 300,000 tokens. [Commands](commands.md) lists every command,
and [Configuration](configuration.md) explains every setting.

## 4. Commit the files

| File | Commit it |
|---|---|
| `.frugly.json` | yes |
| `.claude/settings.json`, `.codex/hooks.json` | yes, so the team has the same hooks |
| `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` | yes |
| `.claude/skills/`, `.agents/skills/` | yes, when you use the starter skills |
| `.frugly/` | no: Git ignores it already. It holds the [findings of the beta](beta.md), one file for each developer |
| `*.bak` | no: add it to `.gitignore`, and delete the backups after you checked the changes |

Someone without the `frugly` command is not blocked: the hooks then do nothing. To have them run for
everyone, [put a copy in the repository](installation.md#a-copy-in-the-repository).

## By toolchain

| Project | Found by | Preset | Counts as a check | Output trimmed |
|---|---|---|---|---|
| [Go](#go) | `go.mod` | `go` | `go test`, `go vet`, `go build`, `golangci-lint` | `go test`, `golangci-lint` |
| [Next.js, React, Node](#nextjs-react-and-node) | `package.json`, `deno.json` | `node` | `test`, `lint`, `build` and type-check scripts; Jest, Vitest, Playwright, ESLint, `tsc`, Biome | JS tests, `next build`, Biome |
| [Python](#python) | `pyproject.toml`, `setup.py`, `requirements*.txt`, `Pipfile` | `python` | `pytest`, `unittest`, `manage.py test`, `mypy`, `ruff`, `tox`, `nox` | `pytest` |
| [Laravel, PHP](#laravel-and-php) | `composer.json` | `php` | `artisan test`, Pest, PHPUnit, PHPStan, Psalm, `composer test` | no |
| [Java, Kotlin](#java-and-kotlin) | `pom.xml`, `build.gradle`, `build.gradle.kts` | `java` | Maven and Gradle tests and builds, with or without the wrapper | no |
| Rust | `Cargo.toml` | `rust` | `cargo test`, `build`, `check`, `clippy`, `nextest` | `cargo test` |
| .NET | `*.sln`, `*.csproj`, `*.fsproj` | `dotnet` | `dotnet test`, `dotnet build` | no |
| Ruby, Rails | `Gemfile` | `ruby` | RSpec, `rails test`, RuboCop | no |
| Make, just | `Makefile`, `justfile` | `make` | targets such as `make test` | no |
| Docker | `Dockerfile`, a Compose file | `docker` | | container logs |
| [Anything else](#any-other-toolchain) | | none | what you add | what you add |

A check that runs through a starter counts too: `npx`, `uv run`, `poetry run`, `bundle exec`,
`docker compose exec app`, `timeout 60` and others.

The compaction gate, the idle rule, the recap and the rules work the same in every project. "No" in the
last column means only that passing output is not shortened. You can add a [profile](#trim-your-own-output).

### Go

Nothing to add in most projects. A script of your own that runs several checks needs one line:

```json
{
  "presets": ["go", "docker"],
  "checks": ["\\bscripts/check\\.sh\\b"],
  "failures": ["^gofmt: files need formatting"]
}
```

`checks` says that the script is a check. `failures` names a line that only a failing run prints. The gate
needs it when the agent pipes the script through `tail`, because the exit status is lost there.

### Next.js, React and Node

The scripts in `package.json` are found by name: `test`, `lint`, `build`, `check`, `typecheck` and
`type-check`, also as `test:unit`, with npm, pnpm, Yarn or Bun. A script with another name is not:

```json
{
  "presets": ["node"],
  "checks": ["\\b(?:npm|pnpm|yarn|bun) (?:run )?verify\\b"]
}
```

The project has its own screens and routes, so look at the optional skills `design-styles` and `api-changes`.

### Python

Django, FastAPI and Flask need nothing when the tests run with pytest, `unittest` or `manage.py test`.
Add a linter that is not in the table, with a pattern for its findings:

```json
{
  "presets": ["python"],
  "checks": ["\\bflake8\\b"],
  "failures": ["^\\S+\\.py:\\d+:\\d+: [A-Z]\\d+ "]
}
```

The hooks run with the `python3` of your system. They do not use or change the project's virtual environment.

### Laravel and PHP

A Laravel project has a `composer.json` and mostly a `package.json`, so `init` finds `php` and `node`.
`php artisan test`, `./vendor/bin/pest`, `sail artisan test` and `docker compose exec app php artisan test`
all count. Pint is not in the preset, because without `--test` it changes files:

```json
{
  "presets": ["node", "php"],
  "checks": ["\\bpint --test\\b"],
  "failures": ["^\\s*FAIL\\b"]
}
```

The project has migrations and mostly sign-in, so look at the optional skills `database-changes` and
`access-and-security`.

### Java and Kotlin

Spring Boot, Quarkus, Android and others need nothing when Maven or Gradle runs the tests. `./mvnw test`,
`mvn verify`, `./gradlew test` and `./gradlew build` count, also for one module such as
`./gradlew :api:test`.

### Any other toolchain

Flutter, Elixir, Swift, C++ and others have no preset. `init` then turns every preset on, which is harmless.
Set `presets` to those you use, or to `[]`, and name your checks:

| Toolchain | `checks` | `failures` |
|---|---|---|
| Flutter | `"\\bflutter (?:test\|analyze)\\b"` | `"^\\d+ issues? found"` |
| Elixir | `"\\bmix (?:test\|credo)\\b"` | |
| Swift | `"\\bswift (?:test\|build)\\b"` | |
| C and C++ | `"\\bctest\\b"` | |
| Bazel | `"\\bbazel (?:test\|build)\\b"` | `"^//\\S+\\s+FAILED\\b"` |

The table writes `\|` for `|`. For Flutter, the file is:

```json
{
  "presets": [],
  "checks": ["\\bflutter (?:test|analyze)\\b"],
  "failures": ["^\\d+ issues? found"]
}
```

An empty cell means that the general signs were enough, such as `1 failure` or `error:`. Patterns are
Python regular expressions, and in JSON each backslash is written twice.

## Trim your own output

Add a profile when a check prints many lines that never matter. `drop` lists those lines; all others stay.
This one is for a runner that prints `[ok]` for each passing case:

```json
{
  "checks": ["\\bmake verify\\b"],
  "trim": {
    "profiles": [
      { "name": "make verify", "command": "\\bmake verify\\b", "drop": ["^\\[ok\\]"] }
    ]
  }
}
```

[Configuration](configuration.md#a-profile) has the other kinds.

## What each assistant gets

| | Rules | Skills and agents | Hooks |
|---|---|---|---|
| Claude Code | `CLAUDE.md` | yes | yes |
| Codex | `AGENTS.md` | yes | idle rule, recap and [help in a search](#codex); `frugly graph` as a command |
| Other tools that read `AGENTS.md` | `AGENTS.md` | no | no |
| Gemini CLI | `GEMINI.md` | no | no |
| Tools that use MCP | – | no | no; [the graph as five tools](search.md#other-assistants) |

Choose with `frugly init --platform claude,agents,gemini`. Without `--platform`, `init` keeps to what
is set up already, or starts with Claude Code.

### Codex

`init` writes `.codex/hooks.json`. **Codex runs a new or changed hook only after you trust it:** open Codex in the repository
and enter `/hooks`. Until then it gets no hints and logs few findings. `frugly doctor` says when a hook was never trusted.

What it gets:

- **The commands.** `AGENTS.md` tells it to ask `frugly graph` before a text search, and to write down with `frugly note` what
  went wrong. This works without the hooks.
- **Your word counts.** When your message names frugly, the hook gives Codex the commands at once.
- **Help in a long search,** as in Claude Code: after several look-ups in a row it gets the rows of the map or the places from the graph.

Codex runs commands in a sandbox that can write only inside the project. So there the graph is kept in the folder `.frugly`, which Git
ignores. In a read-only sandbox it stays in memory, and `frugly note` cannot write.

Two parts stay out on purpose:

- **The gate.** When a hook stops a compaction, Codex ends the whole turn. So compaction runs, and the
  recap then names the check that was failing, with the end of its output.
- **The output trim.** A Codex hook can only reject an output, not shorten it.

## Monorepos

Run `init` once, in the root of the repository. It finds the toolchains of all the parts, and one
`.frugly.json` serves them all. Start your assistant in the root too: that is where its settings are.

When a part is a project of its own with another setup, run `init` in that folder after you made a
`.frugly.json` there: the nearest file upwards wins.

```bash
cd apps/mobile
echo '{"presets": ["node"]}' > .frugly.json
frugly init
```

Then start the assistant in that folder when you work on that part.

**Another Git repository inside the project,** such as a submodule: when Claude Code started in the outer project and goes into it, the
settings of the outer project still count, unless the inner one has its own `.frugly.json`. A session that starts in the inner
repository does not take them. Codex does not tell a hook where the session started, so there the inner repository has the defaults.

## Rules and skills

`init` adds short rules about saving tokens. Two more parts are optional.

**Starter skills** send the agent to the right files and checks for each kind of task:

```bash
frugly init --skills
```

Then run `/frugly-setup` in Claude Code, or ask Codex to use the skill `frugly-setup`. It reads the
project, shows you a filled-in task table, and saves it when you agree. `frugly suggest` lists the
optional skills and when each one fits.

**The generator** is for a project with many rules, or with both Claude Code and Codex. You write them once:

```bash
frugly init --rules
frugly generate
```

An existing hand-written `CLAUDE.md` is not replaced. Move its text to `agent-system/rules/`, then run
`frugly generate --force`; the old file stays as a backup. See
[configuration](configuration.md#generator-source).

## CI

CI can check that the hooks, the rules and the generated files are current. With a
[copy in the repository](installation.md#a-copy-in-the-repository), it needs only Python. In GitHub Actions:

```yaml
- run: python3 tools/frugly/bin/frugly doctor --strict
```

`--strict` makes a warning fail too. In other CI systems, run the same command.

When you use the generator with [pre-commit](https://pre-commit.com), this checks the generated files:

```yaml
repos:
  - repo: https://github.com/TonmoyTalukder/frugly
    rev: v0.1.0-beta.10
    hooks:
      - id: frugly-generate
```

## Is it worth it?

After a week or two, compare token use before and after the day you added it:

```bash
frugly measure --split 2026-12-22
```

It reads the Claude Code sessions on your machine and sends nothing. Your work differs from week to week too,
so read the result with care.
