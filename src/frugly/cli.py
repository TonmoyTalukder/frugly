"""The frugly command."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import __version__, findings, gate, output
from . import config as cfg

# A hook starts on every command, so `_hook` runs before the imports the other commands need.
# "trim" is what "output" was called until 0.1.0-beta.12. Settings that an older `init` wrote still have it.
HOOK_NAMES = ("output", "gate", "idle", "recap", "search", "reuse", "wait", "trim")


ASKED = {"ideas": "ideas", "others": "another repository", "view": "the picture", "diff": "what the branch reaches",
         "flow": "a call diagram", "wiki": "the pages", "path": "a path", "affected": "what a change reaches",
         "words": "a name or words", "map": "the map"}


def _with_update(event: dict, config, result: dict | None) -> dict | None:
    """After an update of frugly, the first message of a person in a project also brings what is new for it."""
    from . import transcript, updates

    path, prompt = event.get("transcript_path"), str(event.get("prompt") or "")
    script = os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")  # nobody reads along
    if (script or prompt.lstrip().startswith("/") or any(m in prompt for m in gate.AUTOMATED)
            or transcript.is_codex(path)):
        return result
    try:
        text = updates.notice(config)
    except Exception as exc:  # what the other parts found for this message is worth more
        findings.error(config, "idle", exc)
        return result
    if not text:
        return result
    more = ((result or {}).get("hookSpecificOutput") or {}).get("additionalContext")
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "additionalContext": f"{more}\n{text}" if more else text}}


def _hook(name: str) -> int:
    """Run one hook. An unexpected error must not stop the user's session: status 1 is a
    non-blocking error for Claude Code, and 2 would block."""
    config = None
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return 0
        config = cfg.load_for_hook(event.get("cwd"))
        result = None
        if name in ("output", "trim"):
            gate.remember_window(event)
            result = output.hook(event, config)
        elif name == "gate":
            reason = gate.gate(event, config)
            if reason:
                print(reason, file=sys.stderr)
                return 2
            if event.get("trigger") == "auto":
                print(gate.SUMMARY_INSTRUCTIONS)  # becomes instructions for the summary
        elif name == "idle":
            result = gate.idle(event, config)
            if not result:
                from . import search
                result = search.new_message(event, config)
                result = _with_update(event, config, result)
        elif name == "search":
            from . import search
            result = search.hook(event, config)
        elif name == "reuse":
            from . import agents
            result = agents.reuse(event, config)
        elif name == "wait":
            from . import waits
            result = waits.hook(event, config)
        elif name == "recap":
            from . import search
            from .recap import recap
            result = recap(config, event)
            search.forget(event)
        if result:
            json.dump(result, sys.stdout)
        return 0
    except Exception as exc:
        print(f"frugly hook {name}: {type(exc).__name__}: {exc}", file=sys.stderr)
        if config is not None:
            findings.error(config, name, exc)
        return 1


def _parser():
    import argparse

    ap = argparse.ArgumentParser(
        prog="frugly", description="Keep coding-agent sessions small.",
        epilog="Every command: https://tonmoytalukder.github.io/frugly/docs/commands.html")
    ap.add_argument("--version", action="version", version=f"frugly {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="set up this repository")
    p.add_argument("--platform",
                   help="comma-separated: claude, agents (AGENTS.md, Codex), gemini, or all; without it, "
                        "those that are set up here, else claude")
    p.add_argument("--hooks", action=argparse.BooleanOptionalAction, default=None,
                   help="put the hooks in the project settings, or keep them out; the choice is remembered")
    p.add_argument("--rules", action="store_true", help="create a source folder for generated rules")
    p.add_argument("--skills", nargs="?", const="", metavar="NAMES",
                   help="add starter skills; NAMES is a comma-separated list or 'all'")
    p.add_argument("--agents", nargs="?", const="auto", metavar="NAMES",
                   help="which engineers (subagents) this project gets: auto, all, off, or names; "
                        "auto,-NAME leaves one out; the choice is remembered")
    p.add_argument("--subagent-model", metavar="MODEL", help="set CLAUDE_CODE_SUBAGENT_MODEL")
    p.add_argument("--no-link", action="store_true",
                   help="as a plugin: do not add the command to your own terminal")
    p.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")

    sub.add_parser("link", help="as a plugin: add the command to your own terminal")

    p = sub.add_parser("set", help="show or change the settings of this project")
    p.add_argument("name", nargs="?", help="such as compact.window; without it, show every setting")
    p.add_argument("values", nargs="*", metavar="value",
                   help="on, off, a number such as 200k, a text or several; 'default' takes your value out")

    p = sub.add_parser("compact-window", help="show or change the context size at which Claude Code compacts")
    p.add_argument("size", nargs="?", help="such as 200k, or 'default' for 300k")
    p.add_argument("--local", action="store_true", help="only for you, not for the others in this project")

    p = sub.add_parser("auto-update", help="let Claude Code update its frugly plugin by itself")
    p.add_argument("state", nargs="?", choices=("on", "off"), help="without it, show whether it is on")

    p = sub.add_parser("uninstall", help="remove the hooks and the rules block")
    p.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")

    p = sub.add_parser("doctor", help="check the setup")
    p.add_argument("--strict", action="store_true", help="fail on a warning too (for CI)")

    p = sub.add_parser("generate", help="render rules, skills and agents")
    p.add_argument("--check", action="store_true", help="report drift, write nothing")
    p.add_argument("--force", action="store_true", help="replace files frugly did not generate")

    sub.add_parser("suggest", help="list optional skills and subagents, and skills by others, with when each one fits")

    p = sub.add_parser("skill", help="print a skill, also one that this project did not add")
    p.add_argument("name", help="such as database-changes; frugly suggest lists them")

    p = sub.add_parser("show", help="print the rules, an engineer or a skill, for the source of your own generator")
    p.add_argument("name", help="CLAUDE.md, AGENTS.md or GEMINI.md for the rules, or a name such as debugger or "
                                "ask-first")

    p = sub.add_parser("hold", help="postpone automatic compaction: almost done")
    p.add_argument("step", nargs="*")
    sub.add_parser("release", help="end the hold")

    p = sub.add_parser("note", help="add a note to the findings file of this project")
    p.add_argument("text", nargs="+", help="what happened, without names or secrets")
    sub.add_parser("findings", help="show where the findings file is, and what it holds")

    p = sub.add_parser("graph", help="where a name is defined, what uses it, and the map of this project")
    p.add_argument("words", nargs="*", metavar="name",
                   help="a name such as Orders.create, or words in quotes; without it, show the map")
    p.add_argument("--path", nargs=2, metavar=("FROM", "TO"), help="how one definition reaches another")
    p.add_argument("--affected", metavar="NAME", help="what uses a definition, and what uses that")
    p.add_argument("--diff", nargs="?", const="", metavar="BASE",
                   help="what the changes of this branch reach, and which tests cover them (default: since main)")
    p.add_argument("--depth", type=int, default=2, 
                   help="how many steps --affected, --diff and --flow follow (default 2)")
    p.add_argument("--view", nargs="?", const="", metavar="FILE",
                   help="open the graph as a picture in the browser; with FILE, write the page there")
    p.add_argument("--flow", metavar="NAME",
                   help="draw what a definition calls, or what answers a path, as text for Mermaid")
    p.add_argument("--wiki", nargs="?", const="", metavar="FOLDER",
                   help="write Markdown pages about the areas of this project (default: .frugly/wiki)")
    p.add_argument("--parser", nargs="?", const="on", choices=("on", "off"),
                   help="fetch a real parser (tree-sitter) from PyPI, once for all your projects; off removes it")
    p.add_argument("--with", nargs="*", metavar="REPO", dest="others",
                   help="link requests to the routes of another repository (../backend); without REPO, show them")
    p.add_argument("--without", nargs="+", metavar="REPO", help="forget another repository")
    p.add_argument("--remove", action="store_true", help="delete the graph of this project")
    p.add_argument("--add", nargs="*", metavar="FILE",
                   help="read PDF, Word, image and video files, or a folder of them; without FILE, those that changed")
    p.add_argument("--ideas", nargs="*", metavar="FILE",
                   help="the task for a subagent that reads documents and links their ideas to the code")
    p.add_argument("--text", metavar="TEXT",
                   help="with --add: what one file shows, in your words; with --ideas: what the subagent found. "
                        "- reads it from the input")
    p.add_argument("--drop", nargs="*", metavar="FILE", help="forget files that --add read; without FILE, all")

    p = sub.add_parser("comments",
                       help="find the lines of review comments, and write the review for GitHub; sends nothing")
    p.add_argument("file", type=Path, help="JSON with `event`, `body` and `comments`, each with `path`, `code` and "
                                           "`body`")
    p.add_argument("base", help="the branch that the change goes into, such as origin/main")
    p.add_argument("head", nargs="?", default="HEAD", help="the newest commit of the change (default HEAD)")

    p = sub.add_parser("mcp", help="offer the graph to assistants that use MCP; they start this command themselves")
    p.add_argument("--project", type=Path, help="the folder of the project (default: the one where it starts)")

    p = sub.add_parser("measure", help="token use from local Claude Code transcripts")
    p.add_argument("--split", metavar="YYYY-MM-DD", help="compare before and after this date")
    p.add_argument("--project", type=Path, action="append", help="a project folder; repeatable")
    p.add_argument("--all-projects", action="store_true")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("agents", help="what the subagents of this project cost, and how to make them smaller")
    p.add_argument("--slim", metavar="NAME", help="let this subagent load only the tools that it used")
    p.add_argument("--tools", help="with --slim: these tools instead, with commas")
    p.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")

    p = sub.add_parser("hook", help="run by Claude Code")
    p.add_argument("name", choices=HOOK_NAMES)
    return ap


def _measure(args) -> int:
    from datetime import datetime

    from . import measure

    base = measure.transcripts_dir()
    if args.all_projects:
        folders = [base]
    else:
        roots = args.project or [cfg.find_root()]
        folders = [base / measure.project_folder(r.resolve()) for r in roots]
    split = None
    if args.split:
        try:
            split = datetime.strptime(args.split, "%Y-%m-%d").astimezone().timestamp()
        except ValueError:
            print(f"--split must be YYYY-MM-DD, got {args.split!r}", file=sys.stderr)
            return 2
    records = list(measure.calls([f for f in folders if f.is_dir()]).values())
    if not records:
        print("no transcripts found for this project", file=sys.stderr)
        return 1
    result = measure.report(records, split)
    print(json.dumps(result, indent=2) if args.json else f"{measure.table(result)}\n\n{measure.models_table(result)}")
    if split is not None:
        sys.stdout.flush()  # the notes come after the tables, also in a file that takes both
        notes = [measure.moved(result), "Different work before and after changes these numbers too."]
        print("\n".join(["", *filter(None, notes)]), file=sys.stderr)
    return 0


def _agents(args) -> int:
    from . import agents, measure
    from .files import FileError

    root = cfg.find_root()
    folder = measure.transcripts_dir() / measure.project_folder(root)
    try:
        config = cfg.load(root)
        if args.tools and not args.slim:
            raise FileError("--tools needs --slim NAME")
        records = [] if args.tools else list(measure.calls([folder] if folder.is_dir() else []).values())
        lines = agents.slim(root, args.slim, records, args.tools, config, args.dry_run) if args.slim \
            else agents.report(records, root, config.launcher)
    except (cfg.ConfigError, FileError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


def _build_graph() -> int:
    """Started by the search hook, in the background."""
    import os

    from . import graph
    if hasattr(os, "nice"):
        os.nice(19)
    built = graph.build(cfg.find_root(), wait=False)
    if built:
        built.close()
    graph.clean()
    return 0


def _parsers(state: str) -> int:
    from . import graph, syntax

    if state == "off":
        print("removed, the graph reads with patterns again" if syntax.drop() else "there is no parser")
        return 0
    root = cfg.find_root()
    files = graph.source_files(root) if any((root / n).exists() for n in (".git", cfg.FILENAME)) else []
    try:
        print("\n".join(syntax.fetch(syntax.missing(files))))
    except (OSError, ValueError) as error:  # no network, a full disk, or a file with another checksum
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _picture(code, target: str) -> list[str]:
    from . import graph, picture

    if not target and code.path == graph.MEMORY:
        raise OSError("this sandbox can write nothing here, so there is no place for the page. Run it outside of it")
    path = picture.write(code, Path(target).resolve() if target else None)
    opened = not target and picture.show(path)
    return [f"{'Opened' if opened else 'Written:'} {path}",
            "It shows the names and paths of this project, so share it only with people who may see the code."]


def _graph(args) -> int:
    from . import answers, graph

    if args.parser:
        return _parsers(args.parser)
    config = cfg.load_for_hook()
    if not any((config.root / name).exists() for name in (".git", cfg.FILENAME)):
        print(f"{config.root} is no project: it has no .git and no {cfg.FILENAME}", file=sys.stderr)
        return 2
    if args.remove:
        found = [graph.remove(path) for path in graph.paths_for(config.root)]
        print("removed" if any(found) else "there is no graph of this project")
        return 0
    if args.text is not None and args.add is None and args.ideas is None:
        print("error: --text belongs to --add FILE or --ideas FILE", file=sys.stderr)
        return 2
    if args.text == "-":
        args.text = sys.stdin.read()
    if args.add is not None or args.drop is not None:
        from . import documents
        lines, status = documents.command_drop(config.root, args.drop) if args.drop is not None else \
            documents.command_add(config.root, args.add, args.text, config.launcher)
        print("\n".join(lines))
        return status
    if args.others is not None or args.without:
        from . import across
        lines, status = across.command(config.root, args.others or [], args.without or [])
        if status or (args.without and args.others is None):
            print("\n".join(lines))
            return status
    if not any(path.is_file() for path in graph.paths_for(config.root)):
        print("Reading the code. This happens once, later only what changed.", file=sys.stderr)
    code = graph.build(config.root)
    # Written here and not by a hook, so the findings show whether an assistant uses the graph where no hook runs too.
    asked = next((name for name in ("ideas", "others", "view", "diff", "flow", "wiki", "path", "affected", "words")
                  if getattr(args, name) not in (None, [])), "map")
    findings.add(config, "search", f"the graph was asked: {ASKED[asked]}")
    if args.ideas is not None:
        from . import documents
        lines, status = documents.command_ideas(config.root, args.ideas, args.text, config.launcher,
                                                lambda name: bool(code.defs(name, exact=True)))
        code.close()
        print("\n".join(lines))
        return status
    if args.others is not None:
        lines += across.about(code)
    elif args.view is not None:
        try:
            lines = _picture(code, args.view)
        except OSError as error:
            code.close()
            print(f"error: {error}", file=sys.stderr)
            return 1
    elif args.diff is not None:
        from . import impact
        try:
            lines = impact.report(code, args.diff, max(1, min(args.depth, 5)))
        except impact.NoBase as error:
            code.close()
            print(f"error: {error}", file=sys.stderr)
            return 2
    elif args.flow is not None:
        from . import flow
        lines = flow.draw(code, args.flow, max(1, min(args.depth, 5))) or [f"nothing found for {args.flow!r}"]
    elif args.wiki is not None:
        from . import wiki
        try:
            lines = wiki.write(code, args.wiki)
        except (OSError, ValueError) as error:
            code.close()
            print(f"error: {error}", file=sys.stderr)
            return 1
    elif args.path:
        lines = answers.path_between(code, *args.path)
    elif args.affected:
        lines = answers.affected(code, args.affected, max(1, min(args.depth, 5))) or \
            [f"nothing found for {args.affected!r}"]
    else:
        from . import documents
        old = documents.refresh(config.root)
        if args.words:
            lines = answers.answer(code, args.words)
        else:
            from . import search
            lines = [*answers.overview(code), *documents.about(config.root, old, config.launcher),
                     *search.about(config)]
    code.close()
    print("\n".join(lines))
    return 0


def _note(text: str) -> int:
    config = cfg.load_for_hook()
    if len(text) > findings.MAX_NOTE:
        print(f"a note has at most {findings.MAX_NOTE} characters, this one has {len(text)}", file=sys.stderr)
        return 2
    if text.strip() and findings.add(config, "note", text):
        print(f"added to {findings.path_for(config)}")
        return 0
    folder = findings.folder_for(config.root)
    if findings.is_on(config) and not os.access(folder if folder.is_dir() else folder.parent, os.W_OK):
        print(f"not added: this process may not write to {folder}. In a sandbox, run it again outside of it.",
              file=sys.stderr)
        return 1
    print("not added.", *findings.summary(config), sep="\n", file=sys.stderr)
    return 1


def _init(args, root: Path) -> list[str]:
    from . import install, skills, team
    from .files import FileError

    if args.platform is None:
        names = install.platforms_here(root) or ["claude"]
    else:
        names = [n.strip() for n in args.platform.split(",") if n.strip()]
    if names == ["all"]:
        names = list(install.PLATFORMS)
    wrong = [n for n in names if n not in install.PLATFORMS]
    if wrong or not names:
        raise FileError(f"unknown platform {', '.join(wrong) or '(none)'}; choose from "
                        f"{', '.join(install.PLATFORMS)} or all")
    try:
        chosen = None if args.skills is None else skills.choose(args.skills)
        if args.agents is not None:
            team.choose(args.agents)
    except ValueError as exc:
        raise FileError(str(exc)) from exc
    lines = install.init(root, names, args.hooks, args.rules, args.subagent_model, args.dry_run, chosen,
                         None if args.agents is None else args.agents or "auto")
    if args.platform is None and "claude" not in names:
        lines.append(f"Kept to what is set up here: {', '.join(names)}. Add another with --platform.")
    if not args.no_link:
        from . import terminal
        lines += terminal.link(args.dry_run)
    from . import updates
    if updates.is_on() is False:
        lines += updates.status()
    return lines


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == "hook" and argv[1] in HOOK_NAMES:
        return _hook(argv[1])
    if argv[:1] == ["hook"] and not {"-h", "--help"} & set(argv):
        # Never status 2 from the parser: for a hook that means "block".
        print(f"frugly hook: choose from {', '.join(HOOK_NAMES)}", file=sys.stderr)
        return 1
    if argv == ["graph", "--background"]:
        return _build_graph()
    args = _parser().parse_args(argv)
    if args.cmd == "hold":
        # The gate reads this line back from the transcript, so a hold applies to one session.
        step = " ".join(args.step).replace("(", "[").replace(")", "]") or "almost done"
        print(f"{gate.HOLD_SET} ({step}). Automatic compaction waits. "
              f"Run `{cfg.load_for_hook().launcher} release` at the end.")
        return 0
    if args.cmd == "release":
        print(f"{gate.HOLD_RELEASED}.")
        return 0
    if args.cmd == "measure":
        return _measure(args)
    if args.cmd == "agents":
        return _agents(args)
    if args.cmd == "link":
        from . import terminal
        print("\n".join(terminal.link() or ["nothing to do: your terminal has frugly, or this is no plugin"]))
        return 0
    if args.cmd == "graph":
        return _graph(args)
    if args.cmd == "mcp":
        from . import mcp
        return mcp.serve(cfg.find_root(args.project))
    if args.cmd == "note":
        return _note(" ".join(args.text))
    if args.cmd == "findings":
        print("\n".join(findings.summary(cfg.load_for_hook())))
        return 0
    from . import install
    from .files import FileError
    from .generate import SourceError, generate

    root, status = cfg.find_root(), 0
    try:
        if args.cmd == "init":
            lines = _init(args, root)
        elif args.cmd == "uninstall":
            lines = install.uninstall(root, args.dry_run)
        elif args.cmd == "suggest":
            from .skills import listing
            lines = listing(cfg.load(root))
        elif args.cmd == "skill":
            from .skills import show
            try:
                lines = [show(args.name, cfg.load_for_hook()).rstrip("\n")]
            except ValueError as exc:
                raise FileError(str(exc)) from exc
        elif args.cmd == "show":
            try:
                lines = [install.show(cfg.load(root), args.name).rstrip("\n")]
            except ValueError as exc:
                raise FileError(str(exc)) from exc
        elif args.cmd == "set":
            from . import settings
            if args.values:
                lines = settings.change(root, args.name, args.values)
            else:
                lines = settings.show(root, args.name) if args.name else settings.listing(root)
        elif args.cmd == "compact-window":
            from . import settings
            if args.local and not args.size:
                raise FileError("--local needs a size, such as 200k, or 'default'")
            lines = settings.change(root, settings.WINDOW, [args.size], args.local) if args.size \
                else settings.window(root)
        elif args.cmd == "auto-update":
            from . import updates
            lines = updates.set_to(args.state == "on") if args.state else updates.status()
        elif args.cmd == "comments":
            from . import comments
            lines, status = comments.prepare(root, args.file, args.base, args.head)
        elif args.cmd == "doctor":
            lines, status = install.doctor(root, args.strict)
        else:
            lines, status = generate(cfg.load(root), args.check, args.force)
    except (cfg.ConfigError, FileError, SourceError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return status
