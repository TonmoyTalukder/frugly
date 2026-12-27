#!/usr/bin/env python3
"""Build the website: site/ as it is, and a page for each Markdown document.

    pip install markdown-it-py
    python3 scripts/build_site.py _site

A link to a page or a heading that does not exist stops the build.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import diagrams  # noqa: E402

from frugly import __version__, shell, skills, team  # noqa: E402
from frugly.config import DEFAULTS  # noqa: E402

REPO = "https://github.com/TonmoyTalukder/frugly"
AUTHOR = "https://www.tonmoytalukder.com/"
# (page, source, title in the menu, what is in it), in reading order
DOCS = [
    ("installation", "docs/installation.md", "Installation", "Every install method, a copy in the repository, "
     "updating, removing"),
    ("integration", "docs/integration.md", "Integration", "Adding it to a Go, Next.js, Java, Python, Laravel or "
     "other project; monorepos, CI, teams"),
    ("commands", "docs/commands.md", "Commands", "Every command and its options, and the usual setup"),
    ("configuration", "docs/configuration.md", "Configuration", "Every setting, the compaction window, trim profiles, "
     "the generator"),
    ("engineers", "docs/engineers.md", "Engineers", "The subagents that your project gets: which ones, their skills, "
     "and several at once"),
    ("subagents", "docs/subagents.md", "Subagents", "What they cost, how to make them start smaller, and when an old one is "
     "used again"),
    ("search", "docs/search.md", "How the agent finds code", "The map, the knowledge graph, and how frugly changes between them"),
    ("documents", "docs/documents.md", "PDF, Word, images, videos", "Letting the agent read one page of a document instead "
     "of all of it"),
    ("starter-skills", "docs/skills.md", "Starter skills", "How to add them, their task table, and skills by others"),
    ("comparison", "docs/comparison.md", "Comparison", "Claude Code by itself and with frugly; frugly, RTK and "
     "Graphify"),
    ("troubleshooting", "docs/troubleshooting.md", "Troubleshooting", "Common problems and fixes, and the known "
     "limits"),
    ("beta", "docs/beta.md", "Beta feedback", "The findings file of your project: what is in it, how to add a note, how to "
     "share it"),
    ("measurements", "docs/measurements.md", "Measurements", "What was measured about tokens and skills, and what "
     "that does not show"),
    ("privacy", "docs/privacy.md", "Privacy", "What each hook reads and keeps"),
    ("security", "SECURITY.md", "Security", "What it can do on your machine, and what limits it"),
    ("contributing", "CONTRIBUTING.md", "Contributing", "Tests and rules for a change"),
    ("changelog", "CHANGELOG.md", "Changelog", "What changed in each version"),
    ("todo", "docs/todo.md", "Not built yet", "Ideas that are written down, with what was measured"),
]
# the pages that the home page names; the others are one link away
FIRST = ("installation", "integration", "commands", "configuration", "search", "comparison", "troubleshooting")
PAGES = {source: f"{page}.html" for page, source, *_ in DOCS} | {"docs/README.md": "index.html"}

# the examples of the architecture page; what frugly makes of them is worked out by the code itself
COMMANDS = ["cd api && CI=1 .venv/bin/pytest -q > out.txt", 'git commit -m "make go test pass"',
            "docker compose exec app npx vitest run", "npm test 2>&1 | tail -20"]
# the menu of the architecture page, where the heading itself is too long
SHORT = {"problem": "The problem", "overview": "How the data flows", "search": "Search", "trim": "Trim", "gate": "Gate",
         "recap": "Recap", "idle": "Idle rule", "subagents": "Subagents", "graph": "Graph", "graph-design": "Inside the graph", "constraints": "What it must never do", "measured": "Measurements",
         "rejected": "Ideas that did not make it", "platforms": "Claude Code and Codex"}
TABINDEX = ' tabindex="-1"'
HERE = ' aria-current="page"'
THEME = """<script>
  // Before the page paints: the visitor's choice, else light.
  (() => { let t = null; try { t = localStorage.getItem("frugly-theme"); } catch {}
    document.documentElement.dataset.theme = t === "dark" ? "dark" : "light"; })();
</script>"""


def icon(name: str, extra: str = "") -> str:
    return f'<svg class="icon{extra}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def header(base: str, current: str = "") -> str:
    home = base or "./"
    front = home if current or base else ""  # on the home page itself, its sections are plain anchors
    links = [(f"{front}#moments", "What it does", ""), (f"{base}skills.html", "Skills", "skills"),
             (f"{base}engineers.html", "Engineers", "team"),
             (f"{front}#compare", "Compare", ""), (f"{base}architecture.html", "Architecture", "architecture"),
             (f"{base}docs/installation.html", "Install", "installation"), (f"{base}docs/", "Docs", "docs"),
             (f"{base}docs/changelog.html", "Changelog", "changelog")]
    section = current if current in ("", "installation", "changelog", "skills", "team", "architecture") else "docs"
    nav = "".join(f'<a href="{href}"{HERE if key and key == section else ""}>{label}</a>'
                  for href, label, key in links)
    return f"""<header class="top"><div class="top-inner">
  <a class="brand" href="{home}" aria-label="frugly home"><img src="{base}assets/logo.svg" alt="" width="28" height="28">frugly<span class="beta">beta</span></a>
  <nav id="topnav" aria-label="Main">{nav}</nav>
  <div class="top-actions">
    <button class="icon-btn search-btn" type="button" aria-haspopup="dialog" aria-label="Search the site and docs">{icon("search")}<span class="search-label">Search</span><kbd class="search-key" aria-hidden="true">/</kbd></button>
    <button class="icon-btn theme-toggle" type="button" aria-label="Switch between light and dark theme">{icon("sun", " sun")}{icon("moon", " moon")}</button>
    <a class="icon-btn" href="{REPO}" aria-label="frugly on GitHub">{icon("github")}<span class="gh-label">GitHub</span></a>
    <button class="icon-btn menu-toggle" type="button" aria-expanded="false" aria-controls="topnav" aria-label="Menu">{icon("menu")}</button>
  </div>
</div></header>"""


def footer(base: str) -> str:
    home = base or "./"
    docs = "".join(f'<li><a href="{base}docs/{page}.html">{title}</a></li>' for page, _, title, _ in DOCS if page in
                   ("installation", "integration", "commands", "configuration", "comparison", "troubleshooting"))
    return f"""<footer class="foot"><div class="foot-inner">
  <div class="foot-brand"><a class="brand" href="{home}"><img src="{base}assets/logo.svg" alt="" width="28" height="28">frugly</a>
    <p>Keeps coding-agent sessions small. Free and open source.</p></div>
  <div><h2>Documentation</h2><ul>{docs}</ul></div>
  <div><h2>Project</h2><ul><li><a href="{base}skills.html">Skills</a></li><li><a href="{base}engineers.html">Engineers</a></li><li><a href="{base}architecture.html">Architecture</a></li><li><a href="{REPO}">Source code</a></li><li><a href="{REPO}/issues">Report a problem</a></li>
    <li><a href="{base}docs/beta.html">Beta feedback</a></li>    <li><a href="{base}docs/privacy.html">Privacy</a></li><li><a href="{base}docs/security.html">Security</a></li><li><a href="{base}docs/contributing.html">Contributing</a></li></ul></div>
</div><div class="foot-base"><span>© <a href="{AUTHOR}" rel="author">Tonmoy Talukder</a> · <a href="https://github.com/TonmoyTalukder">@TonmoyTalukder</a> · <a href="{REPO}/blob/main/LICENSE">Apache License 2.0</a></span>
  <span>An independent project, not affiliated with Anthropic, OpenAI or Google.</span></div></footer>"""


def words(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text.replace("<wbr>", ""))).split())


def slug(text: str) -> str:
    """The anchor that GitHub gives a heading, so links work in both places."""
    return re.sub(r"[^\w -]", "", text).strip().lower().replace(" ", "-")


def link(source: str, href: str) -> str:
    """From a link in the repository to the page on the site, or to the file on GitHub."""
    if re.match(r"[a-z]+:|#", href):
        return href
    path, _, anchor = href.partition("#")
    target = ((ROOT / source).parent / path).resolve()
    name = target.relative_to(ROOT).as_posix()
    if not target.exists():
        sys.exit(f"{source}: no such file: {href}")
    page = PAGES.get(name) or f"{REPO}/{'tree' if target.is_dir() else 'blob'}/main/{name}"
    return page + (f"#{anchor}" if anchor else "")


def markdown(text: str, tables: bool = True) -> str:
    from markdown_it import MarkdownIt  # here, so that a wrong option gets its answer without the package

    parser = MarkdownIt("commonmark")
    return (parser.enable("table") if tables else parser).render(text)


def render(source: str) -> tuple[str, str, list[tuple[str, str]], list[dict]]:
    """(title, body, table of contents, search entries)"""
    body = markdown((ROOT / source).read_text(encoding="utf-8"))
    body = re.sub(r"<td>(?=<code>(?:[^<]{1,9}|frugly [a-z-]{2,12})</code></td>)", '<td class="short">', body)  # not broken on a phone
    head = re.match(r"<h1>(.*?)</h1>\n", body, re.S)
    title, body = words(head[1]), body[head.end():]
    contents: list[tuple[str, str]] = []

    def heading(match: re.Match) -> str:
        level, inner = match[1], match[2]
        anchor = slug(words(inner))
        if level == "2":
            contents.append((anchor, words(inner)))
        return (f'<h{level} id="{anchor}">{inner}<a class="anchor" href="#{anchor}" '
                f'aria-label="Link to this section">#</a></h{level}>')

    body = re.sub(r"<h([23])>(.*?)</h\1>", heading, body, flags=re.S)
    body = body.replace('src="../site/assets/', 'src="../assets/').replace("<img ", '<img loading="lazy" ')
    body = re.sub(r'href="([^"]+)"', lambda m: f'href="{html.escape(link(source, html.unescape(m[1])))}"', body)
    url, entries = f"docs/{PAGES[source]}", []
    for part in re.split(r"(?=<h[23] id=)", body):
        found = re.match(r'<h[23] id="([^"]+)">(.*?)<a class="anchor".*?</h[23]>', part, re.S)
        text = words(part[found.end():] if found else part)
        if found:
            entries.append({"p": title, "s": words(found[2]), "u": f"{url}#{found[1]}", "x": text})
        elif text:
            entries.append({"p": title, "u": url, "x": text})
    return title, body, contents, entries


def skill_page(page: str) -> tuple[str, list[dict]]:
    """Adds the tabs, and to each skill its trigger, its command and its full text from the source file."""
    known = {name: ROOT / f"src/frugly/templates/{name}.md" for name in (*skills.STARTERS, *skills.OPTIONAL,
                                                                        skills.SETUP)}
    known["frugly"] = ROOT / "skills/frugly/SKILL.md"
    shown = re.findall(r'<section data-skill="([^"]+)" data-group="([^"]+)" data-label="([^"]+)">', page)
    if [name for name, *_ in shown] != list(known):
        sys.exit(f"site/skills.html must show these skills, in this order: {', '.join(known)}")
    tabs, group, index = "", "", []
    for i, (name, kind, label) in enumerate(shown):
        text = known[name].read_text(encoding="utf-8")
        # The setup skill is filled in when it is installed. These are its usual values.
        for mark, value in {"{entry}": "`.claude/skills/change-workflow/SKILL.md`", "{launcher}": "frugly",
                            "{finish}": "frugly doctor"}.items():
            text = text.replace(mark, value)
        head, body = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S).groups()
        when = re.search(r'^description: "(.*)"$', head, re.M)[1]
        full = markdown(re.sub(r"<!--.*?-->\n", "", body))
        full = re.sub(r"<h1>.*?</h1>\n", "", full, count=1)
        full = re.sub(r"<(/?)h[23]>", r"<\1h4>", full).replace("<table>", '<div class="scroll"><table>')
        full = full.replace("</table>", "</table></div>")
        add = {"Starter": "frugly init --skills", "Optional": f'frugly init --skills <span class="nb">{name}</span>',
               "Setup": "frugly init --skills", "In the plugin": ""}[kind]
        if name == "frugly" or name in skills.IN_THE_PLUGIN:
            add = "claude plugin install frugly@frugly"
        command = (f'<div class="cmd"><pre><code>{add}</code></pre><button class="copy" type="button">'
                   f'{icon("copy", " copy-icon")}{icon("check", " done-icon")}<span>Copy</span></button></div>')
        note = {"Starter": "Adds the three starter skills together.", "Optional": "Adds this skill to the project.",
                "Setup": "Comes with the starter skills. Then enter <code>/frugly-setup</code> in Claude Code.",
                "In the plugin": ""}[kind]
        ask = " With the plugin, ask the agent to run it."
        if name == "frugly" or name in skills.IN_THE_PLUGIN:
            note, ask = "Comes with the plugin.", ""
        if name in skills.IN_THE_PLUGIN:
            note = ("Comes with the plugin, so an update brings it by itself. Without the plugin: "
                    f"<code>frugly init --skills {name}</code>")
        if kind != group:
            title = {"Starter": "Starter skills", "Optional": "Optional skills", "Setup": "Setup and use",
                     "In the plugin": "Comes with the plugin"}[kind]
            tabs += f'<p class="group" role="presentation">{title}</p>'
            group = kind
        tabs += (f'<button role="tab" id="tab-{name}" aria-controls="{name}" aria-selected="{str(i == 0).lower()}"'
                 f'{"" if i == 0 else TABINDEX}><b>{name}</b><span>{label}</span></button>')
        start = f'<section data-skill="{name}" data-group="{kind}" data-label="{label}">'
        at = page.index(start)
        end = page.index("</section>", at)
        inner = page[at + len(start):end]
        index.append({"p": "Skills", "s": f"{name}: {label}", "u": f"skills.html#{name}",
                      "x": words(re.sub(r"<figure.*?</figure>", "", inner, flags=re.S)) + " " + when})
        page = (page[:at] + f'<section class="skill" role="tabpanel" id="{name}" aria-labelledby="tab-{name}"'
                f'{"" if i == 0 else " hidden"}><h2>{name}</h2>{inner}'
                f'<div class="use"><div><h3>When the agent loads it</h3><p>{html.escape(when)}</p></div>'
                f'<div><h3>Add it</h3>{command}<p>{note}{ask}</p></div></div>'
                f'<details class="full"><summary>Read the full skill</summary><div class="doc">{full}</div></details>'
                + page[end:])
    return page.replace("<!-- SKILL-TABS -->", tabs), index


LABELS = {"product-analyst": "Turns a wish into criteria", "software-architect": "Plans before anybody builds",
          "ui-ux-engineer": "Screens that everybody can use", "backend-engineer": "Routes, rules and jobs",
          "frontend-engineer": "Data, forms and state in the browser", "mobile-engineer": "Apps that survive a bad connection",
          "database-engineer": "Changes data without losing it", "data-engineer": "Imports, exports and reports",
          "ai-engineer": "Features on a model, with proof", "systems-engineer": "Tools, libraries and devices",
          "devops-engineer": "Builds that repeat", "test-engineer": "Tests that fail for a reason",
          "debugger": "Finds the cause, then fixes it", "pr-reviewer": "The last look before a merge",
          "security-reviewer": "Thinks like someone who misuses it", "performance-engineer": "Measures, changes, measures",
          "reliability-engineer": "Logs, outages and alerts", "maintenance-engineer": "Upgrades and cleaning",
          "release-engineer": "A release without fear", "technical-writer": "Docs that match the code"}


# the projects of the home page: what they are, and the files that show it
PROJECTS = (("Full stack", "server web database devops git", "api/go.mod, web/package.json, migrations/"),
            ("Backend", "server database devops git", "go.mod, migrations/, Dockerfile"),
            ("Frontend", "web git", "package.json with React, Vue or another"),
            ("Mobile app", "mobile releases git", "pubspec.yaml, CHANGELOG.md"),
            ("Command line tool", "systems releases docs git", "Cargo.toml, CHANGELOG.md, docs/"),
            ("Data and AI", "data ai git", "requirements.txt, notebooks"))


def team_board() -> str:
    """Which engineers a project gets, by the same table that `init` uses."""
    crews = [[name for name in team.ROLES if name in team.ALWAYS or set(team.NEEDS[name]) & set(kinds.split())]
             for _, kinds, _ in PROJECTS]
    picks = "".join(f'<button type="button" aria-pressed="{str(not i).lower()}" data-crew="{i}" data-files="{files}">'
                    f'{label}</button>' for i, (label, _, files) in enumerate(PROJECTS))
    tiles = "".join(
        f'<li{" class=on" if name in crews[0] else ""} data-in="{" ".join(str(i) for i, c in enumerate(crews) if name in c)}"'
        f' style="--i:{n}"><a href="engineers.html#{name}"><b>{name}</b><span>{LABELS[name]}</span></a></li>'
        for n, name in enumerate(team.ROLES))
    return (f'<div class="team-board" data-team><div class="team-picks" role="group" aria-label="Kind of project">{picks}</div>'
            f'<p class="team-says" aria-live="polite"><b data-count>{len(crews[0])}</b> of {len(team.ROLES)} engineers. '
            f'frugly sees <span data-files>{PROJECTS[0][2]}</span></p><ul class="crew">{tiles}</ul></div>')


def team_page(page: str) -> tuple[str, list[dict]]:
    """Every role, from its own file: nothing on this page is written twice."""
    def render_(text: str) -> str:
        return markdown(text, tables=False)

    tabs, stage, index = "", "", []
    for group, roles in team.GROUPS.items():
        tabs += f'<p class="group" role="presentation">{group}</p>'
        for name, fits in roles.items():
            first = not index
            head, body = re.match(r"---\n(.*?)\n---\n(.*)", team.for_claude(name), re.S).groups()
            when = re.search(r'^description: "(.*)"$', head, re.M)[1]
            lead, *parts = re.split(r"^## .*\n", body, flags=re.M)
            how, back = render_(parts[1]), render_(parts[3])
            reads = "Edit" not in head
            model = "of your session" if "model: inherit" in head else "Sonnet"
            tabs += (f'<button role="tab" id="tab-{name}" aria-controls="{name}" aria-selected="{str(first).lower()}"'
                     f'{"" if first else TABINDEX}><b>{name}</b><span>{LABELS[name]}</span></button>')
            command = (f'<div class="cmd"><pre><code>frugly set engineers <span class="nb">auto,{name}</span></code></pre>'
                       f'<button class="copy" type="button">{icon("copy", " copy-icon")}{icon("check", " done-icon")}'
                       '<span>Copy</span></button></div>')
            full = re.sub(r"<(/?)h[23]>", r"<\1h4>", render_(body))
            stage += (f'<section class="skill" role="tabpanel" id="{name}" aria-labelledby="tab-{name}"'
                      f'{"" if first else " hidden"}><h2>{name}</h2><p class="lead">“{html.escape(lead.strip())}”</p>'
                      f'<div class="role"><div class="role-how"><h3>How it works</h3>{how}</div>'
                      f'<div class="role-back"><h3>What you get back</h3>{back}<p class="role-facts"><span>'
                      f'{"Only reads" if reads else "Reads and edits"}</span><span>Model: {model}</span></p></div></div>'
                      f'<div class="use"><div><h3>When the assistant picks it</h3><p>{html.escape(when)}</p></div>'
                      f'<div><h3>When your project gets it</h3><p>{html.escape(fits[0].upper() + fits[1:])}. To add it by hand:</p>{command}</div></div>'
                      f'<details class="full"><summary>Read the full text</summary><div class="doc">{full}</div></details>'
                      '</section>')
            index.append({"p": "Engineers", "s": f"{name}: {LABELS[name]}", "u": f"engineers.html#{name}",
                          "x": f"{when} {words(how)}"})
    return page.replace("<!-- TEAM-TABS -->", tabs).replace("<!-- TEAM -->", stage), index


def article(page: str) -> tuple[str, list[dict]]:
    """Adds the drawings, the facts that come from the code, the reading time and the tables of contents."""
    known = [name for test in (ROOT / "tests").glob("test_*.py")
             for name in re.findall(r"def (test_\w+)", test.read_text(encoding="utf-8"))]
    named = re.findall(r"<code data-test>(\w+)</code>", page)
    if set(named) - set(known):
        sys.exit(f"site/architecture.html names tests that do not exist: {sorted(set(named) - set(known))}")
    defaults = {key: DEFAULTS[key] for key in ("compact", "idle", "trim", "limit", "checks", "failures", "recap", "findings")}
    rows = "".join(f"<tr><td><code>{html.escape(line)}</code></td><td>"
                   + " and ".join(f"<code>{html.escape(part)}</code>" for part in shell.commands(line).splitlines())
                   + "</td></tr>" for line in COMMANDS)
    for mark, text in {
            "DAY": diagrams.day(), "RUNS": diagrams.runs(), "COSTS": diagrams.costs(), "SCORES": diagrams.scores(), "GRAPHS": diagrams.graphs(), "FLOW": diagrams.flow(), "SEQUENCE trim": diagrams.sequence("trim"),
            "SEQUENCE gate": diagrams.sequence("gate"), "TESTS": str(len(known)), "VERSION": __version__,
            "DEFAULTS": f"<pre><code>{html.escape(json.dumps(defaults, indent=2))}</code></pre>",
            "COMMANDS": "<table><thead><tr><th>The agent writes</th><th>frugly sees</th></tr></thead>"
                        f"<tbody>{rows}</tbody></table>"}.items():
        if f"<!-- {mark} -->" not in page:
            sys.exit(f"site/architecture.html: no place for {mark}")
        page = page.replace(f"<!-- {mark} -->", text)
    # in a narrow table a name breaks after a sign, and not in the middle of a word
    page = re.sub(r"<td>.*?</td>", lambda cell: re.sub(
        r"(<code[^>]*>)(.*?)(</code>)", lambda code: code[1] + re.sub(r"([_/.])(?=\w)", r"\1<wbr>", code[2]) + code[3],
        cell[0]), page)
    bars = []
    for call in range(12):
        x, height = 6 + call * 60, 34 + call * 16
        bars.append(f'<rect class="bar" x="{x}" y="{236 - height}" width="46" height="{height}" rx="5"/>')
        if call >= 2:  # the output that call 3 added stays at the same place in every later one
            bars.append(f'<rect class="hot" x="{x}" y="178" width="46" height="13"/>')
        bars.append(f'<text x="{x + 23}" y="258" text-anchor="middle">{call + 1}</text>')
    body = page[page.index("<article"):page.index("</article>")]
    folded = re.findall(r'<details id="([^"]+)">\s*<summary><b>(.*?)</b>(.*?)</summary>(.*?)</details>', body, re.S)
    story = re.sub(r"<details.*?</details>|<pre.*?</pre>", "", body, flags=re.S)
    minutes = max(1, round(len(words(re.sub(r"<form.*?</form>|<svg.*?</svg>", "", story, flags=re.S)).split()) / 220))
    parts = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>(.*?)</section>', story, re.S)
    index = [{"p": "Architecture", "s": words(title), "u": f"architecture.html#{name}",
              "x": words(re.sub(r"<form.*?</form>|<svg.*?</svg>", "", text, flags=re.S))}
             for name, title, text in [*parts, *((name, title, about + " " + text) for name, title, about, text in folded)]]
    groups = [("High-level design", [(name, SHORT.get(name) or title) for name, title, _ in parts if name != "low-level"]),
              ("Low-level design", [(name, title) for name, title, _, _ in folded])]
    toc = "".join(f'<p>{label}</p><ol>' + "".join(f'<li><a href="#{name}">{title}</a></li>' for name, title in entries)
                  + "</ol>" for label, entries in groups)
    for mark, text in {"BARS": "".join(bars), "MINUTES": str(minutes), "TOC":
                       '<nav class="rail" aria-label="On this page"><details open><summary>On this page<span data-here></span></summary>'
                       f"<div>{toc}</div></details></nav>"}.items():
        page = page.replace(f"<!-- {mark} -->", text)
    return page, index


def doc_list(base: str, only: tuple[str, ...] = ()) -> str:
    arrow = '<svg viewBox="0 0 22 12" aria-hidden="true"><use href="#i-arrow"/></svg>'
    return '<ul class="doclist">' + "".join(
        f'<li><a href="{base}{page}.html"><span><b>{title}</b><span>{html.escape(about)}</span></span>{arrow}</a></li>'
        for page, _, title, about in DOCS if not only or page in only) + "</ul>"


def doc_page(sprite: str, name: str, title: str, about: str, body: str, contents=(), source: str = "") -> str:
    menu = "".join(f'<li><a href="{page}.html"{HERE if page == name else ""}>{label}</a></li>'
                   for page, _, label, _ in DOCS)
    toc = "".join(f'<li><a href="#{anchor}">{html.escape(text)}</a></li>' for anchor, text in contents)
    aside = f'<aside class="toc" aria-label="On this page"><p>On this page</p><ol>{toc}</ol></aside>' if toc else ""
    foot = ""
    names = [page for page, *_ in DOCS]
    if name in names:
        i, sides = names.index(name), []
        for at, label in ((i - 1, "Previous"), (i + 1, "Next")):
            sides.append(f'<a href="{DOCS[at][0]}.html"><small>{label}</small>{DOCS[at][2]}</a>'
                         if 0 <= at < len(DOCS) else "<span></span>")
        foot = (f'<nav class="doc-foot" aria-label="Previous and next">{"".join(sides)}</nav>'
                f'<p class="edit"><a href="{REPO}/blob/main/{source}">This page on GitHub</a></p>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · frugly</title>
<meta name="description" content="{html.escape(about)}">
<meta name="theme-color" content="#0b1020">
<link rel="icon" href="../assets/logo.svg" type="image/svg+xml">
<link rel="preload" href="../fonts/Geist-300-700.woff2" as="font" type="font/woff2" crossorigin>
{THEME}
<link rel="stylesheet" href="../styles.css">
</head>
<body class="docs">
<a class="skip" href="#doc">Skip to content</a>
{sprite}
{header("../", name)}
<div class="docs-shell">
  <nav class="docs-nav" aria-label="Documentation"><details open><summary>Documentation</summary><ol>{menu}</ol></details></nav>
  <main class="doc" id="doc"><h1>{html.escape(title)}</h1>
{body}
{foot}</main>
  {aside}
</div>
{footer("../")}
<script src="../site.js" defer></script>
</body>
</html>
"""


def stamp(out: Path) -> None:
    """Browsers keep the style and the script for ten minutes. A name that changes with the content
    keeps a new page from being shown with an old style."""
    for name in ("styles.css", "site.js", "player.js", "film.js", "graph.js", "dots.js"):
        version = hashlib.sha256((out / name).read_bytes()).hexdigest()[:10]
        for page in out.rglob("*.html"):
            text = page.read_text(encoding="utf-8")
            page.write_text(text.replace(f'{name}"', f'{name}?v={version}"'), encoding="utf-8")


def check(out: Path) -> None:
    """Every link inside the site leads somewhere."""
    pages = {page: page.read_text(encoding="utf-8") for page in out.rglob("*.html")}
    ids = {page.resolve(): set(re.findall(r'\bid="([^"]+)"', text)) for page, text in pages.items()}
    broken = []
    for page, text in pages.items():
        for href in re.findall(r'\b(?:href|src)="([^"]+)"', text):
            if re.match(r"[a-z]+:", href):
                continue
            path, _, anchor = html.unescape(href).partition("#")
            path = path.partition("?")[0]
            target = (page.parent / path).resolve() if path else page.resolve()
            target = target / "index.html" if target.is_dir() else target
            if not target.exists() or (anchor and anchor not in ids.get(target, ())):
                broken.append(f"{page.relative_to(out)}: {href}")
    if broken:
        sys.exit("broken links:\n  " + "\n  ".join(broken))


def main() -> None:
    if len(sys.argv) > 2 or any(arg.startswith("-") for arg in sys.argv[1:]):
        sys.exit("usage: python3 scripts/build_site.py [FOLDER]   (without FOLDER: _site)")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve()
    if out.exists() and not (out / "search.json").exists():
        sys.exit(f"{out} exists and was not built by this script")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)
    (out / "docs").mkdir()
    home = (out / "index.html").read_text(encoding="utf-8")
    sprite = re.search(r'<svg width="0".*?</svg>(?=\n<!-- HEADER)', home, re.S)[0]
    index = [{"p": "Home", "s": words(re.search(r"<h2[^>]*>(.*?)</h2>", part, re.S)[1]), "u": f"#{name}",
              "x": words(re.sub(r"<svg.*?</svg>", "", part, flags=re.S))}
             for name, part in re.findall(r'<section class="section[^"]*" id="([^"]+)"[^>]*>(.*?)</section>',
                                          home, re.S) if name != "docs"]
    for name, source, _, about in DOCS:
        title, body, contents, entries = render(source)
        index += entries
        (out / "docs" / f"{name}.html").write_text(
            doc_page(sprite, name, title, about, body, contents, source), encoding="utf-8")
    about = "Everything about installing, using and configuring frugly."
    (out / "docs/index.html").write_text(
        doc_page(sprite, "index", "Documentation", about, f"<p>{about}</p>{doc_list('')}"), encoding="utf-8")
    for mark, text in {"THEME": THEME, "HEADER": header(""), "FOOTER": footer(""), "VERSION": __version__,
                       "FILM-STILL": diagrams.still(), "COSTS": diagrams.costs(), "SCORES": diagrams.scores(), "GRAPHS": diagrams.graphs(), "TEAM-BOARD": team_board(), "DOCS-LIST": doc_list("docs/", FIRST)}.items():
        if f"<!-- {mark} -->" not in home:
            sys.exit(f"site/index.html: no place for {mark}")
        home = home.replace(f"<!-- {mark} -->", text)
    # the header starts in the colours of the first screen
    home = home.replace('<header class="top">', '<header class="top night over">', 1)
    (out / "index.html").write_text(home, encoding="utf-8")
    for name, make in (("skills", skill_page), ("engineers", team_page), ("architecture", article)):
        page, entries = make((out / f"{name}.html").read_text(encoding="utf-8"))
        index += entries
        for mark, text in {"THEME": THEME, "SPRITE": sprite, "HEADER": header("", "team" if name == "engineers" else name),
                           "FOOTER": footer("")}.items():
            page = page.replace(f"<!-- {mark} -->", text)
        (out / f"{name}.html").write_text(page, encoding="utf-8")
    (out / "search.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    stamp(out)
    check(out)
    print(f"built {out}: {len(DOCS) + 5} pages, {len(index)} search entries")


if __name__ == "__main__":
    main()
