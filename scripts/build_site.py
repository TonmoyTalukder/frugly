#!/usr/bin/env python3
"""Build the website: site/ as it is, and a page for each Markdown document.

    pip install markdown-it-py
    python3 scripts/build_site.py _site

A link to a page or a heading that does not exist stops the build.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from frugly import __version__  # noqa: E402

REPO = "https://github.com/TonmoyTalukder/frugly"
# (page, source, title in the menu, what is in it), in reading order
DOCS = [
    ("installation", "docs/installation.md", "Installation", "Every install method, a copy in the repository, "
     "updating, removing"),
    ("integration", "docs/integration.md", "Integration", "Adding it to a Go, Next.js, Java, Python, Laravel or "
     "other project; monorepos, CI, teams"),
    ("configuration", "docs/configuration.md", "Configuration", "Every key of .frugly.json, trim profiles, "
     "starter skills, the generator"),
    ("troubleshooting", "docs/troubleshooting.md", "Troubleshooting", "Common problems and fixes"),
    ("security", "SECURITY.md", "Security", "What it can do on your machine, and what limits it"),
    ("contributing", "CONTRIBUTING.md", "Contributing", "Tests and rules for a change"),
    ("changelog", "CHANGELOG.md", "Changelog", "What changed in each version"),
    ("todo", "docs/todo.md", "Not built yet", "Ideas that are written down, with what was measured"),
]
PAGES = {source: f"{page}.html" for page, source, *_ in DOCS} | {"docs/README.md": "index.html"}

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
    links = [(f"{base}#moments", "What it does", ""), (f"{base}#measured", "Measured", ""),
             (f"{base}docs/installation.html", "Install", "installation"), (f"{base}docs/", "Docs", "docs"),
             (f"{base}docs/changelog.html", "Changelog", "changelog")]
    section = current if current in ("", "installation", "changelog") else "docs"
    nav = "".join(f'<a href="{href}"{HERE if key and key == section else ""}>{label}</a>'
                  for href, label, key in links)
    return f"""<header class="top"><div class="top-inner">
  <a class="brand" href="{home}" aria-label="frugly home"><img src="{base}assets/logo.svg" alt="" width="28" height="28">frugly</a>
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
    docs = "".join(f'<li><a href="{base}docs/{page}.html">{title}</a></li>' for page, _, title, _ in DOCS[:4])
    return f"""<footer class="foot"><div class="foot-inner">
  <div class="foot-brand"><a class="brand" href="{home}"><img src="{base}assets/logo.svg" alt="" width="28" height="28">frugly</a>
    <p>Keeps coding-agent sessions small. Free and open source.</p></div>
  <div><h2>Documentation</h2><ul>{docs}</ul></div>
  <div><h2>Project</h2><ul><li><a href="{REPO}">Source code</a></li><li><a href="{REPO}/issues">Report a problem</a></li>
    <li><a href="{base}docs/security.html">Security</a></li><li><a href="{base}docs/contributing.html">Contributing</a></li></ul></div>
</div><div class="foot-base"><span>© Tonmoy Talukder · <a href="{REPO}/blob/main/LICENSE">Apache License 2.0</a></span>
  <span>An independent project, not affiliated with Anthropic, OpenAI or Google.</span></div></footer>"""


def words(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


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


def render(source: str) -> tuple[str, str, list[tuple[str, str]], list[dict]]:
    """(title, body, table of contents, search entries)"""
    body = MarkdownIt("commonmark").enable("table").render((ROOT / source).read_text(encoding="utf-8"))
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


def doc_list(base: str) -> str:
    arrow = '<svg viewBox="0 0 22 12" aria-hidden="true"><use href="#i-arrow"/></svg>'
    return '<ul class="doclist">' + "".join(
        f'<li><a href="{base}{page}.html"><span><b>{title}</b><span>{html.escape(about)}</span></span>{arrow}</a></li>'
        for page, _, title, about in DOCS) + "</ul>"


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
            target = (page.parent / path).resolve() if path else page.resolve()
            target = target / "index.html" if target.is_dir() else target
            if not target.exists() or (anchor and anchor not in ids.get(target, ())):
                broken.append(f"{page.relative_to(out)}: {href}")
    if broken:
        sys.exit("broken links:\n  " + "\n  ".join(broken))


def main() -> None:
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
                       "DOCS-LIST": doc_list("docs/")}.items():
        if f"<!-- {mark} -->" not in home:
            sys.exit(f"site/index.html: no place for {mark}")
        home = home.replace(f"<!-- {mark} -->", text)
    (out / "index.html").write_text(home, encoding="utf-8")
    (out / "search.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    check(out)
    print(f"built {out}: {len(DOCS) + 2} pages, {len(index)} search entries")


if __name__ == "__main__":
    main()
