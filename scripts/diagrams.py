"""The drawings of site/architecture.html, for scripts/build_site.py.

Each one is drawn twice from the same data: wide, and in a form that can be read on a phone.
"""
from __future__ import annotations

import html

HEADS = ("<defs>" + "".join(
    f'<marker id="{{p}}-{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
    f'orient="auto-start-reverse"><path class="head {name}" d="M0 0L10 5L0 10z"/></marker>'
    for name in ("event", "read", "write")) + "</defs>")

# file, what is in it, which way the data goes, and the parts that use it
FILES = [
    ("Session transcript", "messages, tokens, results", "read", "idle gate reuse"),
    ("Map and graph", "exact files and lines", "both", "search"),
    (".frugly.json", "your settings", "read", "trim search idle gate recap reuse"),
    ("Git", "branch, commits, files", "read", "recap"),
    ("Session file", "small notes", "both", "trim search idle gate reuse"),
    ("Saved outputs", "the full text", "write", "trim"),
]
PARTS = [
    ("search", "Search", "frugly gives the agent the row of the map that fits your message. Then it counts what the agent searches "
     "and reads. When the search gets long, it asks the graph, and answers with the exact lines."),
    ("trim", "Trim", "The event holds the command and its output. frugly reads the settings, saves the full output, and "
     "answers with a shorter one. It also notes the size of the model window for the gate."),
    ("idle", "Idle rule", "The event holds your message. frugly reads from the transcript when the last call was and how "
     "large the context is. It answers with nothing, or holds the message once and notes the time."),
    ("gate", "Gate", "The event says that compaction is about to start. frugly reads the transcript and its own session "
     "file. It answers “go on” with advice for the summary, or “wait” after it noted the model call."),
    ("recap", "Recap", "The event says that compaction is done. frugly asks Git for the branch, the last commits and the "
     "changed files, and answers with them. It writes nothing."),
    ("reuse", "Subagents", "The event says that an old subagent gets a new message. frugly reads when its last call was. When its "
     "cache is gone, it holds the message once, so that the main agent can choose a new one."),
]
EVERY = "trim search idle gate recap reuse"
ALL = "Claude Code writes the transcript by itself. frugly only reads it. When the agent needs a hidden line, it opens the saved output."


def _box(x: int, y: int, w: int, h: int, title: str, sub: str = "", kind: str = "", uses: str = "") -> str:
    middle = y + h / 2
    text = f'<text class="t" x="{x + 14}" y="{middle + (-3 if sub else 5):g}">{title}</text>'
    if sub:
        text += f'<text class="s" x="{x + 14}" y="{middle + 14:g}">{sub}</text>'
    return (f'<g class="node {kind}" data-uses="{uses}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9"/>'
            f"{text}</g>")


def _arrow(path: str, prefix: str, kind: str, uses: str, label: str = "", at: tuple = (0, 0), both: bool = False) -> str:
    start = f' marker-start="url(#{prefix}-{kind})"' if both else ""
    text = f'<text class="l" x="{at[0]}" y="{at[1]}" text-anchor="middle">{label}</text>' if label else ""
    return (f'<g class="link {kind}" data-uses="{uses}"><path d="{path}" marker-end="url(#{prefix}-{kind})"{start}/>'
            f"{text}</g>")


def _wide() -> str:
    out = [_box(0, 62, 178, 326, "Claude Code", "the session", "host", EVERY),
           '<rect class="core" x="276" y="62" width="186" height="326" rx="9"/>'
           '<text class="core-t" x="292" y="92">frugly</text><text class="core-s" x="292" y="111">one short process</text>']
    out += [_box(290, 123 + i * 43, 158, 37, name, "", "part", key) for i, (key, name, _) in enumerate(PARTS)]
    out += [_arrow("M178 160H272", "w", "event", EVERY, "1 event", (225, 150)),
            _arrow("M276 300H182", "w", "event", EVERY, "4 answer", (228, 290))]
    for i, (name, about, way, uses) in enumerate(FILES):
        y = 62 + i * 56
        out.append(_box(560, y, 180, 46, name, about, "file", uses))
        line = f"M462 {y + 25}H556" if way != "read" else f"M560 {y + 25}H466"
        label = {"read": "2 reads", "write": "3 writes", "both": "2, 3 both"}[way]
        out.append(_arrow(line, "w", "write" if way != "read" else "read", uses, label, (511, y + 16), way == "both"))
    out += [_arrow("M89 62V22H650V58", "w", "event", "always", "writes every message, command and result", (370, 14)),
            _arrow("M650 388V428H89V392", "w", "read", "trim", "the agent opens the full text only when it needs it", (370, 420))]
    return (f'<svg class="wide-only" viewBox="0 0 740 440" aria-hidden="true">{HEADS.replace("{p}", "w")}'
            f'{"".join(out)}</svg>')


def _narrow() -> str:
    out = [_box(0, 1, 340, 52, "Claude Code", "writes the session transcript by itself", "host", EVERY),
           _arrow("M90 53V103", "n", "event", EVERY, "1 event", (130, 82)),
           _arrow("M250 107V57", "n", "event", EVERY, "4 answer", (206, 82)),
           '<rect class="core" x="0" y="107" width="340" height="202" rx="9"/><text class="core-t" x="14" y="132">frugly</text>'
           '<text class="core-s" x="76" y="131">one short process</text>']
    out += [_box(12 + (i % 2) * 161, 146 + (i // 2) * 52, 155, 44, name, "", "part", key)
            for i, (key, name, _) in enumerate(PARTS)]
    out += [_arrow("M90 363V313", "n", "read", EVERY, "2 reads", (130, 342)),
            _arrow("M250 309V359", "n", "write", "trim search idle gate reuse", "3 writes", (206, 342))]
    for i, (name, about, way, uses) in enumerate(FILES):
        y = 363 + i * 60
        out.append(_box(0, y, 340, 52, name, about, "file", uses))
        label = {"read": "read", "write": "written", "both": "read, written"}[way]
        out.append(f'<g data-uses="{uses}"><text class="s" x="326" y="{y + 31}" text-anchor="end">{label}</text></g>')
    return (f'<svg class="narrow-only" viewBox="0 0 340 716" aria-hidden="true">{HEADS.replace("{p}", "n")}'
            f'{"".join(out)}</svg>')


def flow() -> str:
    picks = "".join(f'<label><input type="radio" name="part" value="{key}"{" checked" if not key else ""}>'
                    f"<span>{name}</span></label>" for key, name in (("", "All"), *((k, n) for k, n, _ in PARTS)))
    texts = f'<p data-part="">{ALL}</p>' + "".join(
        f'<p data-part="{key}" hidden><strong>{name}.</strong> {text}</p>' for key, name, text in PARTS)
    reads = "; ".join(f"{name}: {way if way != 'both' else 'read and write'}, used by {uses}"
                      for name, _, way, uses in FILES)
    return (f'<figure class="fig flow-map" data-flow><form class="flow-pick" aria-label="Part of frugly">{picks}</form>'
            f'<p class="sr">Claude Code sends an event to frugly, and frugly sends an answer back. Files: {reads}.</p>'
            f"{_wide()}{_narrow()}<figcaption aria-live=\"polite\">{texts}</figcaption></figure>")


def still() -> str:
    """The same drawing without buttons, for a home page without JavaScript."""
    return f'<figure class="fig flow-map">{_wide()}{_narrow()}</figure>'


# One example day: (hour, thousands of tokens). Between two points the context grows in small steps.
DAY = [(9, 14), (9.67, 66), (10.17, 118), (11.5, 300), (11.83, 316), (11.87, 42), (13, 240), (14.5, 240), (14.55, 38), (15.83, 138), (16, 150)]
MOMENTS = [(9.67, 66, "search", "9:40", "Search", "The map names the right file, so there is no long search"),
           (10.17, 118, "trim", "10:10", "Trim", "40 lines of passing tests become one"),
           (11.5, 300, "gate", "11:30", "Gate", "The context is full, but a test is failing: wait"),
           (11.87, 42, "recap", "11:50", "Recap", "Compacted. Git tells the agent where it was"),
           (14.5, 240, "idle", "14:30", "Idle rule", "Back from a break: compact before you go on?"),
           (15.83, 138, "graph", "15:50", "Graph", "What can your branch break? One command lists it")]


def _day(width: int, height: int, small: bool) -> str:
    left, right, base = (8, width - 8, height - 34)
    size = 12 if small else 14

    def x(hour: float) -> float:
        return round(left + (hour - 9) / 7 * (right - left), 1)

    def y(tokens: float) -> float:
        return round(base - tokens / 350 * (base - 26), 1)

    path = f"M{x(9)} {y(14)}"
    for i, (h2, t2) in enumerate(DAY[1:]):
        h1, t1 = DAY[i]
        steps = max(1, round((h2 - h1) * 7)) if t2 > t1 else 1
        for k in range(1, steps + 1):  # a call adds a little, a large file adds more
            part = k / steps
            rise = part + (0.35 / steps if k % 3 == 1 and k < steps else 0)
            path += f"L{x(h1 + (h2 - h1) * part)} {y(t1 + (t2 - t1) * min(1, rise))}"
    name = "s" if small else "l"
    out = [f'<defs><linearGradient id="day-{name}" gradientUnits="userSpaceOnUse" x1="0" y1="{y(0)}" x2="0" y2="{y(316)}">'
           '<stop offset="0" stop-color="#3f7dff"/><stop offset=".45" stop-color="#9a6bff"/>'
           '<stop offset=".8" stop-color="#ff5a5f"/><stop offset="1" stop-color="#ff8a1f"/></linearGradient>'
           f'<linearGradient id="day-{name}-f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8757f2" stop-opacity=".34"/>'
           '<stop offset="1" stop-color="#8757f2" stop-opacity="0"/></linearGradient></defs>',
           f'<rect class="break" x="{x(13)}" y="26" width="{x(14.5) - x(13):g}" height="{base - 26}"/>'
           f'<text x="{(x(13) + x(14.5)) / 2:g}" y="{base - 12}" text-anchor="middle">{"break" if small else "a long break"}</text>',
           f'<path class="limit" d="M{left} {y(300)}H{right}"/>'
           f'<text x="{right}" y="{y(300) - 9}" text-anchor="end">{"300k" if small else "compact at 300k tokens"}</text>',
           f'<path d="{path}L{x(16)} {base}L{x(9)} {base}z" fill="url(#day-{name}-f)"/>',
           f'<path class="curve" pathLength="1" d="{path}" stroke="url(#day-{name})"/>',
           f'<path class="axis" d="M{left} {base}H{right}"/>']
    for hour in range(9, 17, 1 if not small else 2):
        anchor = "start" if hour == 9 else "end" if hour == 16 else "middle"
        out.append(f'<text x="{x(hour)}" y="{height - 10}" text-anchor="{anchor}">{hour}:00</text>')
    for hour, tokens, key, _, title, _ in MOMENTS:
        side, dy = {"trim": ("end", -14), "gate": ("end", -16), "recap": ("start", 5), "idle": ("start", -22), "search": ("end", -14), "graph": ("end", -16)}[key]
        dx = {"trim": -6, "gate": -8, "recap": 17, "idle": -4, "search": -6, "graph": -4}[key]
        out.append(f'<g class="at at-{key}"><circle class="ring" cx="{x(hour)}" cy="{y(tokens)}" r="{size}"/>'
                   f'<circle cx="{x(hour)}" cy="{y(tokens)}" r="{size / 2 - 0.5:g}"/>'
                   f'<text class="name" x="{x(hour) + dx:g}" y="{y(tokens) + dy:g}" text-anchor="{side}">{title}</text></g>')
    return (f'<svg class="{"narrow-only" if small else "wide-only"}" viewBox="0 0 {width} {height}" aria-hidden="true">'
            f'{"".join(out)}</svg>')


def day() -> str:
    links = "".join(f'<li><a href="#{key}"><time>{time}</time><b>{title}</b><span>{text}</span></a></li>'
                    for _, _, key, time, title, text in MOMENTS)
    return ('<figure class="day"><p>How large the conversation is during one working day, and six moments when frugly acts</p>'
            f'{_day(1120, 330, False)}{_day(350, 250, True)}<ol>{links}</ol>'
            "<figcaption>An example day. The curve is a sketch, not a measurement.</figcaption></figure>")


RUNS = [(24760, "The agent had shortened it already", "It sent the output through a pipe, such as <code>| tail -20</code>"),
        (1907, "Nothing to do for the trim", "It would have left the output as it was"),
        (32, "The trim would have made it shorter", "This is all that the main feature could do")]


def runs() -> str:
    """What happened to each test, build and lint run: one row for each answer, with its share as a bar."""
    total = sum(n for n, *_ in RUNS)
    rows = "".join(
        f'<li{" class=hot" if i == len(RUNS) - 1 else ""}><p><b>{title}</b><span>{text}</span></p>'
        f'<strong>{n:,}<small>{"%.1f" % (100 * n / total) if n < 100 else round(100 * n / total)}%</small></strong>'
        f'<i style="--w:{100 * n / total:.2f}%"></i></li>' for i, (n, title, text) in enumerate(RUNS))
    return f'<figure class="tally"><p>{total:,} runs of tests, builds and linters. The trim would have changed {RUNS[-1][0]}.</p><ul>{rows}</ul></figure>'


# frugly 0.1.0-beta.9 and Graphify 0.9.133: the mean cost of one answer in dollars, no graph, frugly and Graphify, and the change in percent
# (docs/measurements.md, "Next to Graphify", the test of beta.8)
COSTS = [("What does a change reach?", "6 questions", (0.0119, 0.0079, 0.0126), (0, -34, 5)),
         ("What does my branch reach?", "2 questions", (0.0222, 0.0054, 0.0186), (0, -75, -16)),
         ("A change in the backend: which files of the frontend?", "4 questions, two repositories", (0.0105, 0.0080, 0.0173), (0, -24, 65))]
# the same test in numbers: (what, more about it, the three values, which of them is best)
SCORES = [("Cost of one answer", "mean", ("1.32\u00a2", "0.75\u00a2 <small>\u221243%</small>", "1.51\u00a2 <small>+15%</small>"), (1,)),
          ("Tokens for one answer", "mean", ("442,000", "195,000 <small>\u221256%</small>", "548,000 <small>+24%</small>"), (1,)),
          ("Time for one answer", "mean", ("42 s", "21 s <small>\u221251%</small>", "58 s <small>+36%</small>"), (1,)),
          ("Files found", "of 96 that belong in the answers", ("96", "96", "96"), ()),
          ("Wrong files named", "in all 12 answers", ("0", "0", "6"), (0, 1)),
          ("Answers without any mistake", "of 12", ("12", "12", "11"), (0, 1)),
          ("Without an agent, in Go", "exactly right, of 300 functions", ("\u2013", "284", "137"), (1,)),
          ("Without an agent, in TypeScript", "exactly right, of 300 functions", ("\u2013", "299", "218"), (1,)),
          ("Calls that the graph knows", "in five projects", ("\u2013", "95–99%", "83–93%"), (1,)),
          ("Links that are right", "in five projects", ("\u2013", "99.1–99.8%", "99.0–99.9%"), ())]

# three graphs of the same five projects, without an agent (docs/measurements.md, "Three graphs, side by side")
GRAPHS = [("\u201cWhat uses this?\u201d", [
              ("Answers with every file", "of 300", ("277", "300", "298"), (1,)),
              ("Files found", "of 696", ("668", "696", "694"), (1,)),
              ("Extra files", "that do not import the name", ("28", "2", "1"), (2,)),
              ("Letters in all answers", "", ("117,000", "113,000", "179,000"), (1,)),
              ("Time for one answer", "", ("0.3 s", "0.4 s", "1.7 s"), (0,))]),
          ("Links between files", [
              ("Imports found", "of 38,833", ("38,830", "38,830", "38,694"), (0, 1)),
              ("Extra import links", "some lead to the file behind the import", ("64", "20", "1,055"), (1,)),
              ("Components shown", "of 13,123", ("98.9%", "99.9%", "96.5%"), (1,)),
              ("Functions called", "of 15,144", ("98.4%", "99.1%", "96.8%"), (1,))]),
          ("Areas", [
              ("Files in an area with one clear feature", "of 3,158", ("61%", "76%", "50%"), (1,)),
              ("How well areas match the folders", "1 is the same", ("0.28", "0.32", "0.08"), (1,))]),
          ("Cost", [
              ("First build of all five projects", "", ("89 s", "90 s", "176 s"), (0, 1)),
              ("Space on the disk", "", ("91 MB", "90 MB", "97 MB"), ())])]
VERSIONS = ("frugly beta.9", "frugly beta.10", "Graphify")


def graphs() -> str:
    """Three graphs next to each other, in groups, with the name of the best one at the end of each row."""
    rows = []
    for group, lines in GRAPHS:
        rows.append(f'<tr class="group"><th scope="rowgroup" colspan="5">{group}</th></tr>')
        for title, about, values, best in lines:
            cells = "".join(f'<td{" class=ours" if i == 1 else ""}>{f"<b>{value}</b>" if i in best else value}</td>'
                            for i, value in enumerate(values))
            won = "About equal" if not best else "Both frugly" if best == (0, 1) else VERSIONS[best[0]]
            small = f"<small>{about}</small>" if about else ""
            rows.append(f'<tr><th scope="row">{title}{small}</th>{cells}<td class="won">{won}</td></tr>')
    return ('<table class="score three"><thead><tr><td></td><th scope="col">frugly<small>0.1.0-beta.9</small></th>'
            '<th scope="col" class="ours">frugly<small>0.1.0-beta.10</small></th><th scope="col">Graphify<small>0.9.134</small></th>'
            f'<th scope="col" class="won">Best</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def costs() -> str:
    """The same questions with each setup, as bars that carry their own names and numbers."""
    most = max(max(values) for _, _, values, _ in COSTS)
    out = []
    for title, about, values, changes in COSTS:
        rows = []
        for name, kind, value, by in zip(("No graph", "frugly", "Graphify"), ("off", "ours", "other"), values, changes, strict=True):
            change = "" if kind == "off" else f"<small>{by:+d}%</small>".replace("-", "\u2212")
            rows.append(f'<div class="{kind}" style="--w:{100 * value / most:.1f}%"><dt>{name}</dt><dd><i></i>'
                        f"<span>{value * 100:.2f}\u00a2 {change}</span></dd></div>")
        out.append(f'<section><h4>{title}<small>{about}</small></h4><dl>{"".join(rows)}</dl></section>')
    return f'<div class="versus">{"".join(out)}</div>'


def scores() -> str:
    """The same test as a table: one row for each thing that was counted, the best value in bold."""
    rows = []
    for title, about, values, best in SCORES:
        cells = "".join(f'<td{" class=ours" if i == 1 else ""}>{f"<b>{value}</b>" if i in best else value}</td>'
                        for i, value in enumerate(values))
        rows.append(f'<tr><th scope="row">{title}<small>{about}</small></th>{cells}</tr>')
    return ('<table class="score"><thead><tr><td></td><th scope="col">No graph</th><th scope="col" class="ours">frugly<small>0.1.0-beta.9</small></th>'
            f'<th scope="col">Graphify<small>0.9.133</small></th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


# (from, to, text), or (at, None, text) for something that happens in one place
SEQUENCES = {
    "trim": (["Agent", "Claude Code", "frugly", "Your disk"], [
        (0, 1, "runs go test ./..."), (1, None, "The command runs as written"), (1, 2, "command and output"),
        (3, 2, "settings"), (2, None, "Drops 40 routine lines"), (2, 3, "the full output"),
        (2, 1, "a shorter output"), (1, 0, "one line instead of 40")]),
    "gate": (["Claude Code", "frugly gate", "Transcript", "Session file"], [
        (0, None, "Reaches 300k tokens"), (0, 1, "compact now?"), (2, 1, "latest check failed"),
        (1, 3, "postponed for this model call"), (1, 0, "status 2: wait"), (0, None, "The agent fixes the test"),
        (0, 1, "compact now?"), (2, 1, "latest check passed"), (1, 0, "status 0: go, and keep …"),
        (0, None, "Compaction runs")]),
}


def sequence(name: str) -> str:
    who, steps = SEQUENCES[name]
    place, bottom = [92 + i * 185 for i in range(len(who))], 62 + len(steps) * 44
    out = [f'<path class="life" d="M{x} 40V{bottom}"/><rect class="who" x="{x - 78}" y="4" width="156" height="36" rx="9"/>'
           f'<text class="t" x="{x}" y="27" text-anchor="middle">{title}</text>' for x, title in zip(place, who, strict=True)]
    items = []
    for i, (a, b, text) in enumerate(steps):
        y, text = 74 + i * 44, html.escape(text)
        if b is None:
            out.append(f'<rect class="note" x="{max(1, place[a] - 104)}" y="{y - 17}" width="208" height="30" rx="7"/>'
                       f'<text class="s" x="{max(105, place[a])}" y="{y + 3}" text-anchor="middle">{text}</text>')
            items.append(f"<li><b>{who[a]}</b> {text}</li>")
            continue
        start, end = place[a], place[b]
        end += -3 if end > start else 3
        out.append(f'<g class="link event"><path d="M{start} {y}H{end}" marker-end="url(#{name}-event)"/>'
                   f'<text class="l" x="{(start + end) / 2:g}" y="{y - 8}" text-anchor="middle">{text}</text></g>')
        items.append(f"<li><b>{who[a]} → {who[b]}</b> {text}</li>")
    return (f'<figure class="fig seq"><svg class="wide-only" viewBox="0 0 740 {bottom + 6}" aria-hidden="true">'
            f'{HEADS.replace("{p}", name)}{"".join(out)}</svg><ol>{"".join(items)}</ol></figure>')
