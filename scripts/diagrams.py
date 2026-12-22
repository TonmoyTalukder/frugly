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
    ("Session transcript", "messages, tokens, results", "read", "idle gate"),
    (".frugly.json", "your settings", "read", "trim idle gate recap"),
    ("Git", "branch, commits, files", "read", "recap"),
    ("Session file", "what was postponed", "both", "trim idle gate"),
    ("Saved outputs", "the full text", "write", "trim"),
]
PARTS = [
    ("trim", "Trim", "The event holds the command and its output. frugly reads the settings, saves the full output, and "
     "answers with a shorter one. It also notes the size of the model window for the gate."),
    ("idle", "Idle rule", "The event holds your message. frugly reads from the transcript when the last call was and how "
     "large the context is. It answers with nothing, or holds the message once and notes the time."),
    ("gate", "Gate", "The event says that compaction is about to start. frugly reads the transcript and its own session "
     "file. It answers “go on” with advice for the summary, or “wait” after it noted the model call."),
    ("recap", "Recap", "The event says that compaction is done. frugly asks Git for the branch, the last commits and the "
     "changed files, and answers with them. It writes nothing."),
]
EVERY = "trim idle gate recap"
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
    out += [_box(290, 128 + i * 62, 158, 50, name, "", "part", key) for i, (key, name, _) in enumerate(PARTS)]
    out += [_arrow("M178 160H272", "w", "event", EVERY, "1 event", (225, 150)),
            _arrow("M276 300H182", "w", "event", EVERY, "4 answer", (228, 290))]
    for i, (name, about, way, uses) in enumerate(FILES):
        y = 62 + i * 68
        out.append(_box(560, y, 180, 54, name, about, "file", uses))
        line = f"M462 {y + 27}H556" if way != "read" else f"M560 {y + 27}H466"
        label = {"read": "2 reads", "write": "3 writes", "both": "2, 3 both"}[way]
        out.append(_arrow(line, "w", "write" if way != "read" else "read", uses, label, (511, y + 18), way == "both"))
    out += [_arrow("M89 62V22H650V58", "w", "event", "always", "writes every message, command and result", (370, 14)),
            _arrow("M650 388V428H89V392", "w", "read", "trim", "the agent opens the full text only when it needs it", (370, 420))]
    return (f'<svg class="wide-only" viewBox="0 0 740 440" aria-hidden="true">{HEADS.replace("{p}", "w")}'
            f'{"".join(out)}</svg>')


def _narrow() -> str:
    out = [_box(0, 1, 340, 52, "Claude Code", "writes the session transcript by itself", "host", EVERY),
           _arrow("M90 53V103", "n", "event", EVERY, "1 event", (130, 82)),
           _arrow("M250 107V57", "n", "event", EVERY, "4 answer", (206, 82)),
           '<rect class="core" x="0" y="107" width="340" height="150" rx="9"/><text class="core-t" x="14" y="132">frugly</text>'
           '<text class="core-s" x="76" y="131">one short process</text>']
    out += [_box(12 + (i % 2) * 161, 146 + (i // 2) * 52, 155, 44, name, "", "part", key)
            for i, (key, name, _) in enumerate(PARTS)]
    out += [_arrow("M90 311V261", "n", "read", EVERY, "2 reads", (130, 290)),
            _arrow("M250 257V307", "n", "write", "trim idle gate", "3 writes", (206, 290))]
    for i, (name, about, way, uses) in enumerate(FILES):
        y = 311 + i * 60
        out.append(_box(0, y, 340, 52, name, about, "file", uses))
        label = {"read": "read", "write": "written", "both": "read, written"}[way]
        out.append(f'<g data-uses="{uses}"><text class="s" x="326" y="{y + 31}" text-anchor="end">{label}</text></g>')
    return (f'<svg class="narrow-only" viewBox="0 0 340 604" aria-hidden="true">{HEADS.replace("{p}", "n")}'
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
