"""What each toolchain's commands look like, and which of their output lines are noise.

A preset has these parts:

  checks    regexes for the test, build and lint commands. While the latest one failed,
            the compaction gate treats the session as "debugging".
  scripts   the same, for commands that can start any tool, such as `npm run lint`. The format of
            their output is not known, so more general patterns read it.
  failures  regexes for output lines that only a failing run prints. `go test | tail` reports
            the exit status of tail, so the status alone misses most failures.
  profiles  how to trim the output of a command.

`checks` and `command` are matched against the lines of `shell.commands`, `failures` against output.

A profile drops lines it KNOWS are noise and keeps every other line. The one exception is
kind "logs", which keeps fault lines and the tail.
"""
from __future__ import annotations

# `shell.commands` puts each command on its own line without `cd`, `CI=1`, `npx`, `uv run` or a folder in
# front, so a pattern starts at the command: `cat pytest.ini` is not a run of pytest.
START = r"^"
_END = r"(?![\w.=-])"  # after a name that is a whole command: not `jest.config.js`


def _options(with_value: str = "") -> str:
    """Options between a command and its next word. The limit keeps the search short."""
    value = rf"(?:{with_value})(?:=|\s+)\S+\s+|" if with_value else ""
    return rf"(?:{value}-\S+\s+){{0,8}}"


_PACKAGE = _options(r"--(?:prefix|filter|workspace|dir|cwd)|-[CFw]")
_RUNNER = (rf"(?:npm|pnpm|yarn|bun)\s+{_PACKAGE}(?:workspace\s+\S+\s+)?"
           rf"(?:(?:run|run-script)\s+{_PACKAGE})?")

# For every toolchain: make itself, and the `echo "exit $?"` that often follows a run.
FAILURES = [
    r"^make(?:\[\d+\])?: \*\*\* ",
    r'^service "[^"\n]+" is not running', r"^Error response from daemon: ",
    r"(?i)^[^\w\n]{0,20}(?:[\w.+-]{1,60}[ \t]+){0,3}(?:exit(?:ed)?(?:[ _-]?(?:code|status))?|rc)"
    r"[ \t]*[:=]?[ \t]*[1-9]\d{0,2}[^\w\n]{0,20}$",
]
PASSES = [
    r"(?i)^[^\w\n]{0,20}(?:[\w.+-]{1,60}[ \t]+){0,3}(?:exit(?:ed)?(?:[ _-]?(?:code|status))?|rc)"
    r"[ \t]*[:=]?[ \t]*0[^\w\n]{0,20}$",
]

# For a check whose exit status is hidden, as in `check | tail`, and whose format no preset knows.
LIKELY_FAILURES = [
    r"(?i)^[^\w\n]{0,12}(?:error|fatal|failed|failures?|panic|exception)\b(?!\W{0,3}(?:0|none)\b)"
    r"\s*(?:[:!\[(]|$)",
    r"(?i)\b[1-9]\d*\s+(?:\w+\s+)?(?:failed|failures?|failing|errors?)\b(?!.*\b0 remaining)",
    r"(?i)\b(?:failed|failures?|errors?)\s*[:=]\s*[1-9]",
    r"(?i)^\S+?[:(]\d+(?:[:,]\d+)?\)?:?\s+(?:fatal\s+)?error\b",
    r"(?i)(?<!\b0 )(?<!\bno )\b(?:tests?|build|checks?|compilation|lint|suite|task|job|command)"
    r"\s+(?:has\s+|have\s+)?failed\b",
]
LIKELY_PASSES = [
    r"(?i)\b(?:0|no)\s+(?:\w+\s+)?(?:errors?|failures?|failed|problems?|issues?|offen[cs]es?)\b"
    r"|\b(?:errors?|failures?|failed)\W{1,3}0\b",
    r"(?i)\b(?:tests?|checks?|specs?|suites?)\b.{0,20}\b(?:passed|ok|succeeded)\b"
    r"|\b[1-9]\d*\s+pass(?:ed|ing)?\b",
    r"(?i)\b(?:build|compil\w+|run|check|lint)\w*\s+(?:was\s+|is\s+)?(?:succe\w+|completed?|clean|ok)\b",
    r"(?i)^[^\w\n]{0,12}(?:ok|pass(?:ed)?|success\w*|finished|up to date)\b|\ball\b.{0,30}\bpassed\b",
    r"(?i)\bno fixes applied\b|^[ℹ# \t]{0,8}fail 0$|\bserver-rendered on demand\b|\bprerendered as static\b",
]

PRESETS: dict[str, dict] = {
    "go": {
        "checks": [START + rf"go\s+{_options('-C')}(?:test|build|vet)\b",
                   START + rf"(?:golangci-lint|gotestsum){_END}"],
        "failures": [r"^[ \t]*--- FAIL: ", r"^FAIL(?:\t|[ \t]*$)", r"^panic: ",
                     r"^(?:vet: )?\S+\.go:\d+:\d+: ",
                     r"^go: (?!downloading |finding |extracting |added |upgraded |downgraded |removed )",
                     r"^(?:pattern|stat|package) \S+: ", r"^error obtaining VCS status: "],
        "profiles": [
            {
                "name": "go test",
                "command": START + rf"go\s+{_options('-C')}test\b",
                "drop": [
                    # Not routine: a filter that matched no test, and a coverage number.
                    r"^ok\s(?!.*(?:\[no tests to run\]|\bcoverage:))",
                    r"^\?\s+\S+\s+\[no test files\]",
                    r"^=== (?:RUN|PAUSE|CONT|NAME)\s",
                    r"^\s*--- (?:PASS|SKIP): ",
                    r"^PASS$",
                ],
            },
            {"name": "golangci-lint", "command": START + rf"golangci-lint{_END}", "kind": "caret"},
        ],
    },
    "node": {
        "scripts": [
            START + _RUNNER + r"(?:\w+:)?(?:test|lint|build|type-?check|check)\b",
            START + rf"(?:npm|pnpm)\s+{_PACKAGE}t{_END}",
            START + r"(?:turbo|nx)\s+(?:run\s+)?(?:run-many\b.*)?(?:test|lint|build|type-?check)\b",
        ],
        "checks": [
            START + rf"(?:vitest|jest|mocha|ava|tsc|vue-tsc|eslint|oxlint|stylelint|biome){_END}",
            START + r"(?:(?:next|vite)\s+build|playwright\s+test|cypress\s+run)\b",
            START + r"deno\s+(?:test|lint|check)\b",
            START + r"node\s+(?:-\S+\s+){0,8}--test\b",
        ],
        "failures": [
            r"^[ \t]*FAIL\s", r"^[ \t]*Tests?:?\s.*\b[1-9]\d* failed\b", r"^[ \t]+[1-9]\d* failed[ \t]*$",
            r"^[ \t]*[1-9]\d* failing\b", r"^[ℹ# \t]{0,8}fail [1-9]\d*$", r"\bELIFECYCLE\b",
            r"\berror TS\d+: ", r"^npm (?:ERR!|error) ", r"^error Command failed", r"^error: script ",
            r"^[^\w\n]{0,20}Failed to compile",
            r"^[ \t]*✖ \d+ problems? \([1-9]", r"^[ \t]*✖ (?!\d+ problems?)\S",
            r"^[ \t]*[×✖] Some errors were ",
            r"^Found [1-9]\d* errors?\b(?!.*\b0 remaining)",
        ],
        "profiles": [
            {
                "name": "js tests",
                "command": START + r"(?:" + _RUNNER + rf"test\b|(?:vitest|jest){_END})",
                "drop": [
                    r"^\s*[✓√✔]\s",
                    r"^\s*PASS\s",
                    r"^\s*❯ .*\bnode_modules/",
                    r"^\s+at .*\bnode_modules/",
                ],
            },
            {
                "name": "next build",
                "command": START + r"(?:" + _RUNNER + r"build\b|next\s+build\b)",
                "drop": [r"^\s*[┌├└]\s", r"^[○ƒ●◐]\s+\(", r"^Route \((?:app|pages)\)"],
            },
            {
                "name": "biome",
                "command": START + r"biome\s+(?:check|lint|format|ci)\b",
                "drop": [r"^\s*>?\s*(?:\d+\s+){0,2}│", r"^\s*$"],
            },
        ],
    },
    "python": {
        "checks": [
            START + rf"(?:pytest|py\.test|mypy|pyright|ruff|tox|nox){_END}",
            START + r"python[\d.]*\s+(?:-\S+\s+){0,6}?-m\s+(?:pytest|unittest|mypy|tox)\b",
            START + r"(?:python[\d.]*\s+)?(?:\S*/)?manage\.py\s+test\b",
        ],
        "failures": [
            r"^FAILED[ (]", r"^ERROR (?:collecting )?\S+\.py\b", r"^=+ .*\b[1-9]\d* (?:failed|errors?)\b",
            r"^(?:\d+ \w+, ){0,8}[1-9]\d* (?:failed|errors?)\b.* in [\d.]+", r"^[1-9]\d* failed\b",
            r"^Found [1-9]\d* errors?\b(?!.*\b0 remaining)",
        ],
        "profiles": [
            {
                "name": "pytest",
                "command": START + rf"(?:pytest{_END}|python[\d.]*\s+(?:-\S+\s+){{0,6}}?-m\s+pytest\b)",
                "drop": [r"\bPASSED(?:\s+\[\s*\d+%\])?\s*$", r"^\S+\.py \.+\s*(?:\[\s*\d+%\])?\s*$"],
            },
        ],
    },
    "rust": {
        "checks": [START + r"cargo\s+(?:\+\S+\s+)?(?:-\S+\s+){0,8}(?:test|build|check|clippy|nextest)\b"],
        "failures": [r"^test .* \.\.\. FAILED", r"^test result: FAILED", r"^error(?:\[E\d+\])?: "],
        "profiles": [
            {
                "name": "cargo test",
                "command": START + r"cargo\s+(?:\+\S+\s+)?(?:-\S+\s+){0,8}test\b",
                "drop": [r"^test .* \.\.\. ok$"],
            },
        ],
    },
    "make": {
        "checks": [],
        "scripts": [START + r"(?:make|gmake|just)(?:\s+[\w./=-]+)*?\s+"
                   r"[\w-]*(?:test|lint|check|build|vet|verify)[\w-]*",
                    START + r"g?make(?:\s+-C\s+\S+|\s+-\S+|\s+\w+=\S*){0,8}\s*$"],
    },
    "java": {
        "checks": [START + r"(?:gradlew?|mvnw?)\s+(?:\S+\s+)*?[\w:-]*"
                           r"(?:test|build|check|verify|compile|package|install)\w*"],
        "failures": [r"^BUILD FAILED", r"^\[INFO\] BUILD FAILURE", r"^\[ERROR\] "],
    },
    "dotnet": {
        "checks": [START + r"dotnet\s+(?:test|build)\b"],
        "failures": [r"^Build FAILED", r": error [A-Z]+\d+: ", r"^Failed!\s"],
    },
    "ruby": {
        "checks": [START + rf"(?:rspec|rubocop){_END}", START + r"(?:rake|rails)\s+(?:test|spec)\b"],
        "failures": [r"^\d+ examples?, [1-9]\d* failures?", r"\b[1-9]\d* offenses? detected",
                     r"^\d+ runs, .*\b[1-9]\d* (?:failures|errors)\b"],
    },
    "php": {
        "checks": [START + rf"(?:php\s+(?:-\S+\s+){{0,6}}(?:\S*/)?)?(?:phpunit|pest|phpstan|psalm){_END}",
                   START + r"(?:php\s+|sail\s+)?(?:\S*/)?(?:artisan\s+)test\b", START + r"sail\s+test\b"],
        "scripts": [START + r"composer\s+(?:run(?:-script)?\s+)?(?:test|lint|check|phpstan|analy[sz]e)\b"],
        "failures": [r"^FAILURES!", r"^ERRORS!", r"^[ \t]*\[ERROR\] Found [1-9]"],
    },
    "docker": {
        "checks": [],
        "profiles": [
            {
                "name": "container logs",
                "command": START + r"docker(?:-compose|\s+compose)?\s+"
                + _options(r"-[fpHc]|--(?:file|project-name|profile|env-file|context|host|project-directory)")
                + r"(?:container\s+|service\s+)?logs\b",
                "kind": "logs",
            },
        ],
    },
}

# File names that show a toolchain is in use. `frugly init` looks for them in every folder.
MARKERS = {
    "go": ("go.mod",),
    "node": ("package.json", "deno.json"),
    "python": ("pyproject.toml", "setup.py", "requirements*.txt", "Pipfile"),
    "rust": ("Cargo.toml",),
    "make": ("Makefile", "makefile", "GNUmakefile", "justfile"),
    "java": ("pom.xml", "build.gradle", "build.gradle.kts"),
    "dotnet": ("global.json", "Directory.Build.props", "*.sln", "*.slnx", "*.csproj", "*.fsproj"),
    "ruby": ("Gemfile",),
    "php": ("composer.json",),
    "docker": ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml",
               "Dockerfile"),
}
