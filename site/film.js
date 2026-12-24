// The film on the home page: the data flow drawing, played as six scenes on a canvas.
// Every frame is worked out from the scene and the time alone, so it can stop, jump and repeat.
(() => {
  const box = document.querySelector("[data-film]");
  const c = box?.querySelector("canvas").getContext("2d");
  if (!c) return;
  const canvas = c.canvas;
  const SAFFRON = "#ff8a1f", RED = "#ff6b6f", VIOLET = "#a07bff", BLUE = "#5c93ff", GREEN = "#4fd18b";
  const INK = "#f2f4fb", SOFT = "#b4bcd6", DIM = "#7f89ab";
  const SANS = '"Geist", system-ui, sans-serif', MONO = '"Geist Mono", ui-monospace, monospace';
  const LOGO = [
    [0.322, -0.833, 0.255, "#0f62fe"], [0.659, -0.418, 0.240, "#2a60fb"], [0.741, 0.079, 0.226, "#445df9"], [0.568, 0.522, 0.214, "#5f5bf6"],
    [0.212, 0.793, 0.202, "#7a58f3"], [-0.209, 0.832, 0.190, "#9857dd"], [-0.561, 0.649, 0.178, "#bb58b2"], [-0.741, 0.324, 0.166, "#de5987"],
    [-0.707, -0.022, 0.155, "#ff5b5e"], [-0.492, -0.263, 0.144, "#ff694b"], [-0.199, -0.321, 0.133, "#ff7837"], [0.043, -0.190, 0.122, "#ff8624"],
    [0.129, 0.046, 0.111, "#ff8f1f"], [0.031, 0.252, 0.100, "#ff971f"], [-0.168, 0.302, 0.090, "#ff9e1f"], [-0.298, 0.175, 0.079, "#ffa51f"],
  ];
  const PARTS = ["Search", "Trim", "Idle rule", "Gate", "Recap"];
  const [SEARCH, TRIM, IDLE, GATE, RECAP] = [0, 1, 2, 3, 4];
  const FILES = [["Session transcript", "messages, tokens, results"], ["Map and graph", "exact files and lines"], [".frugly.json", "your settings"],
    ["Git", "branch, commits, files"], ["Session file", "small notes"], ["Saved outputs", "the full text"]];
  const [SCRIPT, GRAPH, SETTINGS, GIT, MEMORY, SAVED] = [0, 1, 2, 3, 4, 5];
  const USES = [[GRAPH, SETTINGS, MEMORY], [SETTINGS, MEMORY, SAVED], [SCRIPT, SETTINGS, MEMORY], [SCRIPT, SETTINGS, MEMORY], [SETTINGS, GIT]];

  /* ------------------------------------------------------------ the five scenes */
  // lines: [time, text, colour, { type: seconds to type it, until: when it folds away }]
  // runs:  one visit to frugly. Its steps are an event, reads, writes and an answer.
  const packages = ["account", "address", "audit", "basket", "billing", "cache", "catalog", "checkout", "config", "coupon",
    "currency", "customer", "delivery", "discount", "email", "export", "feed", "gateway", "health", "image", "import",
    "invoice", "ledger", "login", "mailer", "media", "notify", "order", "payment", "price", "product", "queue", "refund",
    "report", "review", "search", "session", "stock", "tax", "webhook"];
  const SCENES = [
    { seconds: 11.6, tokens: [[0, 150], [2.9, 151], [3.3, 240], [5.3, 241], [5.8, 300], [7.9, 300], [8.3, 41], [11.6, 44]], flash: 7.9,
      lines: [[0.1, "Bash(go test ./...)", INK, { until: 2.9 }], [2.4, "[40 routine lines hidden]", SAFFRON, { until: 7.9 }],
        [3, "1 h 30 min later", VIOLET, { until: 7.9 }], [3.1, "> now add the refund email", SAFFRON, { until: 7.9 }], [5.1, "Held once: compact first?", SAFFRON, { until: 7.9 }],
        [5.5, "--- FAIL: TestPartialRefund", RED, { until: 7.9 }], [7.4, "Compaction waits for the fix", SAFFRON, { until: 7.9 }],
        [8.1, "Conversation compacted", VIOLET], [10.4, "- Branch: refund-email", GREEN], [10.55, "- Uncommitted files: 2", GREEN]],
      runs: [
        { at: 0.3, k: 0.6, part: TRIM, event: "output", reads: [[SETTINGS, "your settings"]], writes: [[SAVED, "full output"]], answer: "1 line" },
        { at: 3.2, k: 0.55, part: IDLE, event: "message", reads: [[SCRIPT, "last call"]], writes: [[MEMORY, "held once"]], answer: "hold" },
        { at: 5.65, k: 0.52, part: GATE, event: "compact?", reads: [[SCRIPT, "check failed", RED]], writes: [[MEMORY, "postponed"]], answer: "wait" },
        { at: 8.2, k: 0.58, part: RECAP, event: "compacted", reads: [[GIT, "branch, files", GREEN]], writes: [], answer: "your place", tint: GREEN }],
      says: [[0, "One session with an agent, and four moments when frugly steps in."], [3.1, "Each time, a short program reads what it needs and gives one answer."],
        [6.6, "Then it is gone. There is no server, and nothing leaves your machine."]] },

    { seconds: 12, tokens: [[0, 60], [1.4, 61], [3, 84], [7, 84], [7.7, 86], [12, 87]],
      lines: [[0.1, "> why is a partial refund two cents off?", SAFFRON, { type: 0.9 }], [1.2, "map: refunds → internal/refund/a.go", SAFFRON], [1.6, "Read(internal/refund/a.go)", INK],
        [1.9, "Grep(RoundCents)", INK], [2.2, "Read(internal/order/total.go)", INK], [2.5, "Grep(remainder)", INK], [2.8, "Read(internal/order/tax.go)", INK],
        [7, "frugly: 5 look-ups in a row. Not opened yet, from the knowledge graph:", SAFFRON], [7.3, "- internal/money/split.go: Split 12-19", SAFFRON],
        [7.6, "13      share := total / parts", SOFT], [9.3, "Split drops the remainder. That is the cause.", INK, { type: 1 }]],
      runs: [{ at: 3, k: 1, part: SEARCH, event: "5 look-ups", reads: [[GRAPH, "what fits, and where"]], writes: [[MEMORY, "count and names"]], answer: "exact lines" }],
      says: [[0, "The map names the file for this task, so the agent opens it at once."], [3, "The cause is somewhere else. After five look-ups in a row, frugly asks the graph."],
        [5.4, "The graph was built in the background. It knows what is defined where, and what uses it."], [7, "The agent gets the exact lines, next to the result that it was waiting for."]] },

    { seconds: 10.6, tokens: [[0, 150], [10.6, 151]],
      lines: [[0.2, "> run the tests", SAFFRON, { type: 0.6 }], [1, "Bash(go test ./...)", INK],
        ...packages.map((name, i) => [1.3 + i * 0.03, `ok   shop/internal/${name}`, DIM, { until: 6.5 }]),
        [6.6, "[frugly trim: exit status 0, 40 routine line(s) of go test hidden; full output: …]", SAFFRON], [8.1, "All 40 packages pass. Next, the refund email.", INK, { type: 1 }]],
      runs: [{ at: 2.6, k: 1, part: TRIM, event: "40 lines", swarm: true, reads: [[SETTINGS, "your settings"]],
        writes: [[SAVED, "all 40 lines", SAFFRON, true], [MEMORY, "model window"]], answer: "1 line" }],
      says: [[0, "The agent runs your tests. Forty packages pass, in forty lines."], [2.6, "frugly gets the output before the agent does."],
        [4.6, "The full text goes to a file. Nothing is lost."], [6.4, "The agent gets one line, and pays for one line."]] },

    { seconds: 12.6, tokens: [[0, 240], [10.8, 240], [11.5, 38]], clock: [0.3, 2.5], flash: 10.9,
      lines: [[0, "Read(internal/refund/a.go)", INK, { until: 10.9 }], [0, "The refund code is ready.", SOFT, { until: 10.9 }],
        [2.7, "> now add the refund email", SAFFRON, { type: 0.9, until: 10.9 }],
        [7.8, "frugly: this session was idle for 1 h 30 min, so its prompt cache has probably expired. Run /compact first, then send your message.", SAFFRON, { until: 10.9 }],
        [9.8, "> /compact", SAFFRON, { type: 0.6 }], [11.2, "Conversation compacted", VIOLET]],
      runs: [{ at: 3.7, k: 1.02, part: IDLE, event: "your message", reads: [[SCRIPT, "1 h 30 min ago, 240k"], [SETTINGS, "your settings"]],
        writes: [[MEMORY, "held once"]], answer: "hold" }],
      says: [[0, "You take a break. The prompt cache expires."], [2.7, "You come back and send the next message."],
        [4.8, "After a long break, continuing would pay for the whole context again."], [7.6, "So frugly asks once: compact first? Send it again to go on."]] },

    { seconds: 15.2, tokens: [[0, 262], [1.6, 300], [13.2, 306], [13.9, 41]], mark: 300, flash: 13.3,
      lines: [[0.2, "Bash(go test ./internal/refund)", INK, { until: 13.3 }], [0.7, "--- FAIL: TestPartialRefund", RED, { until: 13.3 }], [0.9, "got 1200, want 1000", RED, { until: 13.3 }],
        [5.8, "frugly: compaction postponed; the latest test, build or lint run in this session failed.", SAFFRON, { until: 13.3 }],
        [7, "Edit(internal/refund/a.go)", INK, { until: 13.3 }], [7.7, "Bash(go test ./internal/refund)", INK, { until: 13.3 }], [8.3, "ok   shop/internal/refund", GREEN, { until: 13.3 }],
        [13.6, "Conversation compacted", VIOLET]],
      runs: [
        { at: 1.7, k: 1, part: GATE, event: "compact now?", reads: [[SCRIPT, "latest check failed", RED]], writes: [[MEMORY, "postponed"]], answer: "wait", tint: RED },
        { at: 9.1, k: 1, part: GATE, event: "compact now?", reads: [[SCRIPT, "latest check passed", GREEN]], writes: [], answer: "go", tint: GREEN }],
      says: [[0, "The context is full, and a test is failing."], [2.7, "A summary now could lose the error that you are working on."],
        [5.2, "So compaction waits, and the agent fixes the test with everything in view."], [9.1, "The check passes. Now is a good moment."]] },

    { seconds: 10.4, tokens: [[0, 306], [0.7, 306], [1.4, 41], [10.4, 44]], flash: 0.7,
      lines: [[0, "Bash(go test ./internal/refund)", INK, { until: 0.7 }], [0, "ok   shop/internal/refund", GREEN, { until: 0.7 }], [0, "Edit(internal/refund/a.go)", INK, { until: 0.7 }],
        [0, "Read(internal/email/a.go)", INK, { until: 0.7 }], [1.1, "Conversation compacted", VIOLET], [6, "Repository state after the compaction:", INK],
        [6.4, "- Branch: refund-email", GREEN], [6.8, "- Last commits: fe94710 Email: add the refund template", GREEN], [7.2, "- Uncommitted files: 2", GREEN],
        [7.5, "   M internal/refund/a.go", SOFT], [7.7, "  ?? internal/email/refund.go", SOFT], [8.5, "I continue with the refund email.", INK, { type: 0.8 }]],
      runs: [{ at: 1.9, k: 1, part: RECAP, event: "compacted", reads: [[GIT, "branch, commits, files", GREEN], [SETTINGS, "your settings"]], writes: [], answer: "where you are", tint: GREEN }],
      says: [[0, "The conversation was compacted. A summary can be vague about details."], [2.8, "frugly does not trust the summary. It asks Git."],
        [5.4, "The agent gets its branch, commits and changed files, and carries on."]] },
  ];

  /* ------------------------------------------------------------ small helpers */
  const clamp = (v) => Math.min(1, Math.max(0, v));
  const part = (t, a, b) => clamp((t - a) / (b - a));
  const ease = (v) => (v < 0.5 ? 4 * v * v * v : 1 - (2 - 2 * v) ** 3 / 2);
  const out = (v) => 1 - (1 - v) ** 3;
  const mix = (a, b, v) => a + (b - a) * v;
  const alpha = (value, draw) => { if (value <= 0.003) return; c.save(); c.globalAlpha *= Math.min(1, value); draw(); c.restore(); };
  const round = (x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, r); };
  const text = (value, x, y, font, colour, align = "left") => { c.font = font; c.fillStyle = colour; c.textAlign = align; c.fillText(value, x, y); };
  const between = (points, t) => {
    for (let i = 1; i < points.length; i++) if (t <= points[i][0]) return mix(points[i - 1][1], points[i][1], ease(part(t, points[i - 1][0], points[i][0])));
    return points.at(-1)[1];
  };
  // a soft light, drawn once for each colour and then only copied
  const lights = {};
  const light = (x, y, r, colour, strength) => {
    if (!lights[colour]) {
      const spot = lights[colour] = document.createElement("canvas");
      spot.width = spot.height = 128;
      const s = spot.getContext("2d"), g = s.createRadialGradient(64, 64, 0, 64, 64, 64);
      g.addColorStop(0, colour); g.addColorStop(0.35, colour + "66"); g.addColorStop(1, colour + "00");
      s.fillStyle = g; s.fillRect(0, 0, 128, 128);
    }
    alpha(strength, () => { c.globalCompositeOperation = "lighter"; c.drawImage(lights[colour], x - r, y - r, r * 2, r * 2); });
  };
  // a line as points at equal distances
  const curve = (x1, y1, x2, y2) => Array.from({ length: 41 }, (_, i) => {
    const u = i / 40, v = 1 - u, m = (x1 + x2) / 2;
    return [v ** 3 * x1 + 3 * v * v * u * m + 3 * v * u * u * m + u ** 3 * x2, v ** 3 * y1 + 3 * v * v * u * y1 + 3 * v * u * u * y2 + u ** 3 * y2];
  });
  const bends = (...points) => {
    const lengths = points.slice(1).map((p, i) => Math.hypot(p[0] - points[i][0], p[1] - points[i][1]));
    const all = lengths.reduce((a, b) => a + b);
    return Array.from({ length: 41 }, (_, n) => {
      let left = (n / 40) * all, i = 0;
      while (i < lengths.length - 1 && left > lengths[i]) left -= lengths[i++];
      const u = clamp(left / lengths[i]);
      return [mix(points[i][0], points[i + 1][0], u), mix(points[i][1], points[i + 1][1], u)];
    });
  };
  const at = (line, u) => {
    const n = clamp(u) * 40, i = Math.min(39, Math.floor(n));
    return [mix(line[i][0], line[i + 1][0], n - i), mix(line[i][1], line[i + 1][1], n - i)];
  };

  /* ------------------------------------------------------------ two stages: wide, and for a phone */
  const wide = { w: 1200, h: 600, size: 15, row: 22.5, bar: 42, foot: 66, zoom: 1.17, r: 16,
    host: [24, 56, 380, 488], core: [540, 56, 180, 488], logo: [630, 122, 44], name: [630, 190],
    chips: PARTS.map((_, i) => [554, 210 + i * 66, 152, 56]), files: FILES.map((_, i) => [870, 56 + i * 83.2, 306, 72]) };
  wide.ask = wide.chips.map(([x, y, , h], i) => curve(404, 190 + i * 24, x, y + h / 2 - 9));
  wide.reply = wide.chips.map(([x, y, , h], i) => curve(x, y + h / 2 + 9, 404, 330 + i * 24));
  wide.wires = wide.chips.map(([x, y, w, h]) => wide.files.map(([fx, fy, , fh]) => curve(x + w, y + h / 2, fx, fy + fh / 2)));
  const tall = { w: 400, h: 734, size: 11.6, row: 16.8, bar: 32, foot: 50, zoom: 1, r: 13,
    host: [10, 10, 380, 270], core: [10, 344, 380, 150], logo: [62, 408, 29], name: [62, 460],
    chips: PARTS.map((_, i) => [118 + (i % 2) * 134, 355 + (i >> 1) * 44, 126, 38]),
    files: FILES.map((_, i) => [10 + (i % 2) * 194, 558 + (i >> 1) * 58, 186, 50]) };
  tall.ask = tall.chips.map(() => bends([110, 280], [110, 344]));
  tall.reply = tall.chips.map(() => bends([290, 344], [290, 280]));
  const lane = [bends([103, 494], [103, 558]), bends([297, 494], [297, 558]), ...[641, 699].flatMap((y) => [196, 204].map((x) => bends([200, 494], [200, y], [x, y])))];
  tall.wires = tall.chips.map(() => lane);

  /* ------------------------------------------------------------ drawing */
  let stage = wide, scale = 1;

  const wire = (line, colour, strength, width = 1.4) => alpha(strength, () => {
    c.beginPath(); line.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.strokeStyle = colour; c.lineWidth = width; c.stroke();
  });

  // something on its way: a label with a trail of light, or a swarm of output lines
  const travel = (line, t, from, to, label, colour, swarm) => {
    const u = part(t, from, to);
    if (t < from || t > to + 0.35) return;
    wire(line, colour, 0.9 * (1 - part(t, to, to + 0.35)), 2.2);
    if (swarm) {
      for (let i = 0; i < 40; i++) {
        const v = part(t, from + i * 0.011, to - 0.44 + i * 0.011);
        if (v <= 0 || v >= 1) continue;
        const [x, y] = at(line, ease(v)), spread = Math.sin(v * Math.PI) * 17 * Math.sin(i * 2.4);
        const w = stage === wide ? 26 + (i % 5) * 5 : 16 + (i % 5) * 3, side = stage === wide;
        alpha(0.9, () => { c.fillStyle = i % 4 ? "#c8d0ea" : colour; round(x - w / 2 + (side ? 0 : spread * 1.6), y - 1.2 + (side ? spread : 0), w, 2.6, 1.3); c.fill(); });
      }
    }
    if (u >= 1) return;
    const v = ease(u);
    for (let i = 14; i > 0; i--) { const [x, y] = at(line, v - i * 0.022); if (v - i * 0.022 > 0) light(x, y, 15 - i * 0.7, colour, 0.5 * (1 - i / 15)); }
    const [x, y] = at(line, v), size = stage === wide ? 13.5 : 11.5;
    light(x, y, 46, colour, 0.55);
    alpha(Math.min(part(u, 0, 0.12), 1 - part(u, 0.9, 1)), () => {
      c.font = `600 ${size}px ${SANS}`;
      const w = c.measureText(label).width + size * 1.7, h = size * 1.95;
      const left = Math.min(stage.w - w - 6, Math.max(6, x - w / 2));
      c.fillStyle = colour; round(left, y - h / 2, w, h, h / 2); c.fill();
      text(label, left + w / 2, y + size * 0.36, c.font, "#0b1020", "center");
    });
  };

  const wrap = (value, columns) => {
    const rows = [];
    let row = "";
    for (const word of value.split(/(?<= )/)) {
      if ((row + word).trimEnd().length > columns && row) { rows.push(row); row = ""; }
      row += word;
    }
    return [...rows, row];
  };

  const session = (scene, t, shown) => {
    const [x, y, w, h] = stage.host, { size, row, bar, foot } = stage, pad = stage === wide ? 18 : 14;
    c.fillStyle = "#0a0f1f"; round(x, y, w, h, stage.r); c.fill();
    c.strokeStyle = "#2c3658"; c.lineWidth = 1.2; c.stroke();
    if (scene.flash !== undefined) {
      const f = part(t, scene.flash, scene.flash + 1.1);
      if (f > 0 && f < 1) alpha(1 - f, () => { c.strokeStyle = VIOLET; c.lineWidth = 3; round(x - f * 16, y - f * 16, w + f * 32, h + f * 32, stage.r + f * 16); c.stroke(); light(x + w / 2, y + h / 2, w * 0.8, VIOLET, 0.5); });
    }
    [RED, SAFFRON, GREEN].forEach((colour, i) => { c.fillStyle = colour; c.beginPath(); c.arc(x + pad + 4 + i * 15, y + bar / 2, 4, 0, 7); c.fill(); });
    text("Claude Code", x + w / 2, y + bar / 2 + size * 0.35, `600 ${size}px ${SANS}`, SOFT, "center");
    c.fillStyle = "#222b49"; c.fillRect(x, y + bar, w, 1); c.fillRect(x, y + h - foot, w, 1);

    // the conversation: each row grows in, and folds away when its time is over
    c.save(); c.beginPath(); c.rect(x, y + bar + 1, w, h - bar - foot - 2); c.clip(); c.globalAlpha *= shown;
    const columns = Math.floor((w - pad * 2) / (size * 0.6)), rows = [];
    for (const [start, value, colour, more = {}] of scene.lines) {
      if (t < start) continue;
      const fold = more.until === undefined ? 1 : 1 - ease(part(t, more.until, more.until + 0.55));
      if (fold <= 0) continue;
      const grow = out(part(t, start, start + 0.16)) * fold;
      const typed = more.type ? Math.floor(value.length * part(t, start, start + more.type)) : value.length;
      let used = 0;
      for (const line of wrap(value, columns)) {
        if (used > 0 && used >= typed) break;
        rows.push([line.slice(0, typed - used), colour, grow, more.type && typed < value.length && typed <= used + line.length, t - start]);
        used += line.length;
      }
    }
    const height = rows.reduce((sum, r) => sum + r[2] * row, 0), room = h - bar - foot - 22;
    let top = y + bar + 10 - Math.max(0, height - room);
    for (const [value, colour, grow, caret, age] of rows) {
      top += grow * row;
      if (top < y + bar) continue;
      alpha(grow, () => {
        if (colour === SAFFRON && age < 1.2) { c.fillStyle = "rgba(255,138,31,.16)"; c.globalAlpha *= 1 - part(age, 0.2, 1.2); c.fillRect(x, top - row * 0.76, w, row); c.globalAlpha = grow * shown; }
        text(value, x + pad, top, `500 ${size}px ${MONO}`, colour);
        if (caret) { c.fillStyle = SAFFRON; c.fillRect(x + pad + value.length * size * 0.6 + 2, top - size * 0.85, size * 0.55, size * 1.1); }
      });
    }
    c.restore();

    // a break: the hands of a clock run
    if (scene.clock) {
      const [a, b] = scene.clock, seen = part(t, a, a + 0.3) * (1 - part(t, b, b + 0.3)), run = ease(part(t, a, b));
      alpha(seen, () => {
        const cx = x + w / 2, cy = y + h / 2 - size, r = stage === wide ? 62 : 42;
        c.fillStyle = "rgba(8,12,26,.86)"; c.fillRect(x + 1, y + bar + 1, w - 2, h - bar - foot - 2);
        light(cx, cy, r * 2.4, VIOLET, 0.5);
        c.lineCap = "round"; c.strokeStyle = INK; c.lineWidth = 3; c.beginPath(); c.arc(cx, cy, r, 0, 7); c.stroke();
        const hand = (turn, length, colour, width) => { c.strokeStyle = colour; c.lineWidth = width; c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.sin(turn) * length, cy - Math.cos(turn) * length); c.stroke(); };
        hand(run * 1.5 * Math.PI * 2, r * 0.78, SAFFRON, 3.5); hand(0.6 + run * 1.5 * Math.PI / 6, r * 0.5, INK, 4.5);
        const minutes = Math.round(run * 90);
        text(`${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`, cx, cy + r + size * 2.3, `600 ${size * 1.5}px ${SANS}`, INK, "center");
      });
    }

    // how full the context is
    const tokens = between(scene.tokens, t), full = clamp(tokens / 360), my = y + h - foot * 0.36, mw = w - pad * 2;
    text("Context", x + pad, y + h - foot * 0.58, `500 ${size * 0.95}px ${SANS}`, DIM);
    text(`${Math.round(tokens)}k tokens`, x + w - pad, y + h - foot * 0.58, `600 ${size * 0.95}px ${SANS}`, tokens > 295 ? RED : INK, "right");
    c.fillStyle = "#1d2643"; round(x + pad, my, mw, 7, 3.5); c.fill();
    const g = c.createLinearGradient(x + pad, 0, x + pad + mw, 0);
    g.addColorStop(0, "#0f62fe"); g.addColorStop(0.45, "#8757f2"); g.addColorStop(0.75, "#ff5a5f"); g.addColorStop(1, SAFFRON);
    c.fillStyle = g; round(x + pad, my, Math.max(7, mw * full), 7, 3.5); c.fill();
    light(x + pad + mw * full, my + 3.5, 16, tokens > 295 ? RED : VIOLET, 0.8);
    if (scene.mark) { c.fillStyle = INK; c.fillRect(x + pad + mw * (scene.mark / 360), my - 4, 2, 15); }
  };

  // the coloured light behind everything: it is soft, so a very small picture is enough
  const small = document.createElement("canvas"), sc = small.getContext("2d");
  small.width = 96; small.height = 96;
  const glow = (x, y, rx, ry, colour) => {
    sc.setTransform(rx, 0, 0, ry, x, y);
    const g = sc.createRadialGradient(0, 0, 0, 0, 0, 1);
    g.addColorStop(0, colour + "50"); g.addColorStop(0.35, colour + "20"); g.addColorStop(1, colour + "00");
    sc.fillStyle = g; sc.fillRect(-1, -1, 2, 2);
  };
  const sky = (clock) => {
    const flat = stage.w / stage.h;
    sc.setTransform(1, 0, 0, 1, 0, 0);
    sc.globalCompositeOperation = "source-over"; sc.fillStyle = "#070b18"; sc.fillRect(0, 0, 96, 96);
    sc.globalCompositeOperation = "lighter";
    glow(96 * (0.2 + 0.08 * Math.sin(clock * 0.31)), 10, 50, 50 * flat, "#0f62fe");
    glow(96 * (0.55 + 0.1 * Math.cos(clock * 0.23)), 91, 46, 46 * flat, "#8757f2");
    glow(96 * (0.92 + 0.06 * Math.sin(clock * 0.27)), 19, 36, 36 * flat, "#8a4a14");
    c.drawImage(small, 0, 0, stage.w, stage.h);
  };

  const draw = (index, t) => {
    const scene = SCENES[index], before = SCENES.slice(0, index).reduce((sum, s) => sum + s.seconds, 0), clock = before + t;
    const shown = Math.min(part(t, 0, 0.35), 1 - part(t, scene.seconds - 0.35, scene.seconds));
    const run = scene.runs.find((r) => t >= r.at && t <= r.at + 4.3 * r.k), step = run ? (t - run.at) / run.k : -1;

    // the camera follows the data
    let focus = 0.5, zoom = 1;
    for (const r of scene.runs) {
      const s = (t - r.at) / r.k;
      if (s < -0.5 || s > 4.9) continue;
      const near = r.k < 1 ? 0 : ease(part(s, -0.5, 0.5)) * (1 - ease(part(s, 3.9, 4.9)));
      zoom = mix(1, stage.zoom, near);
      focus = mix(0.5, ease(part(s, 0.6, 1.4)) - ease(part(s, 2.7, 3.5)), near);
    }
    const seen = stage.w / zoom, left = mix(0, stage.w - seen, focus), top = (stage.h - stage.h / zoom) / 2;
    c.setTransform(scale, 0, 0, scale, 0, 0);
    sky(clock);
    c.setTransform(scale * zoom, 0, 0, scale * zoom, -left * scale * zoom, -top * scale * zoom);

    // the wires, with a little traffic at all times
    PARTS.forEach((_, i) => {
      const on = run?.part === i ? 0.5 : 0.17;
      [stage.ask[i], stage.reply[i], ...USES[i].map((f) => stage.wires[i][f])].forEach((line, n) => {
        wire(line, "#8ea0dc", on);
        const [x, y] = at(line, (clock * 0.22 + n * 0.37 + i * 0.21) % 1);
        light(x, y, 7, n < 2 ? BLUE : VIOLET, 0.65);
      });
    });

    session(scene, t, shown);

    // frugly itself
    const [x, y, w, h] = stage.core, busy = run ? part(step, 0.7, 1) * (1 - part(step, 3.6, 4.2)) : 0;
    light(x + w / 2, y + h / 2, Math.max(w, h) * 0.75, SAFFRON, 0.12 + busy * 0.32);
    c.fillStyle = "#141b33"; round(x, y, w, h, stage.r); c.fill();
    const edge = c.createLinearGradient(x, y, x + w, y + h);
    edge.addColorStop(0, SAFFRON); edge.addColorStop(0.5, "#8757f2"); edge.addColorStop(1, "#0f62fe");
    alpha(0.45 + busy * 0.55, () => { c.strokeStyle = edge; c.lineWidth = 1.5 + busy; c.stroke(); });
    const [lx, ly, lr] = stage.logo;
    let turn = clock * 0.25;
    for (const r of scene.runs) turn += ease(part(t, r.at + 0.7 * r.k, r.at + 3.9 * r.k)) * Math.PI * 2;
    c.save(); c.translate(lx, ly); c.rotate(turn);
    LOGO.forEach(([dx, dy, r, colour], i) => {
      const beat = 1 + busy * 0.35 * Math.sin(clock * 9 - i * 0.55);
      c.fillStyle = colour; c.beginPath(); c.arc(dx * lr, dy * lr, r * lr * beat, 0, 7); c.fill();
    });
    c.restore();
    text("frugly", stage.name[0], stage.name[1], `600 ${stage === wide ? 19 : 14}px ${SANS}`, INK, "center");
    stage.chips.forEach(([cx, cy, cw, ch], i) => {
      const on = run?.part === i ? part(step, 0.65, 0.95) * (1 - part(step, 3.8, 4.3)) : 0;
      c.fillStyle = "#222c4e"; round(cx, cy, cw, ch, 10); c.fill();
      c.strokeStyle = "#364370"; c.stroke();
      if (on) {
        const pulse = part(step, 0.8, 1.6);
        light(cx + cw / 2, cy + ch / 2, cw * 0.95, SAFFRON, on * 0.45);
        alpha(on, () => { c.fillStyle = SAFFRON; round(cx, cy, cw, ch, 10); c.fill(); });
        if (pulse < 1) alpha((1 - pulse) * 0.8, () => { c.strokeStyle = SAFFRON; c.lineWidth = 2; round(cx - pulse * 14, cy - pulse * 14, cw + pulse * 28, ch + pulse * 28, 10 + pulse * 14); c.stroke(); });
      }
      text(PARTS[i], cx + cw / 2, cy + ch / 2 + (stage === wide ? 5.5 : 4.5), `600 ${stage === wide ? 16 : 13}px ${SANS}`, on > 0.5 ? "#0b1020" : "#d5dbef", "center");
    });

    // the files
    stage.files.forEach(([fx, fy, fw, fh], i) => {
      let on = 0, label = "", colour = BLUE, count = 0;
      for (const r of scene.runs) {
        const s = (t - r.at) / r.k;
        for (const [file, value, tint] of r.reads) if (file === i && s >= 0.95) { on = Math.max(on, part(s, 0.95, 1.15) * (1 - part(s, 4.2, 5))); if (s < 5) { label = value; colour = tint || BLUE; } }
        for (const [file, value, tint, swarm] of r.writes) if (file === i && s >= 2.6) { on = Math.max(on, part(s, 2.6, 2.9) * (1 - part(s, 4.6, 5.4))); if (s < 5.4) { label = value; colour = tint || SAFFRON; } if (swarm) count = part(s, 2.5, 2.95); }
      }
      if (on) light(fx + fw / 2, fy + fh / 2, fw * 0.62, colour, on * 0.42);
      c.fillStyle = "#10172c"; round(fx, fy, fw, fh, 12); c.fill();
      c.strokeStyle = "#2c3658"; c.lineWidth = 1.2; c.stroke();
      alpha(on, () => { c.strokeStyle = colour; c.lineWidth = 2; c.stroke(); });
      const big = stage === wide, px = fx + (big ? 20 : 12), mid = fy + fh / 2;
      text(FILES[i][0], px, mid - (big ? 6 : 4), `600 ${big ? 17 : 13}px ${SANS}`, INK);
      alpha(1 - on * 2, () => text(FILES[i][1], px, mid + (big ? 18 : 13), `400 ${big ? 14 : 11}px ${SANS}`, DIM));
      alpha(on * 2 - 1, () => text(label, px, mid + (big ? 18 : 13), `600 ${big ? 14 : 11}px ${SANS}`, colour));
      if (count) for (let n = 0; n < 10; n++) alpha(part(count, n / 10, n / 10 + 0.1), () => { c.fillStyle = n % 4 ? "#8c97bd" : SAFFRON; round(fx + fw - (big ? 78 : 60), fy + fh - (big ? 14 : 9) - n * (big ? 6 : 3.6), (big ? 34 : 26) + (n * 7) % 22, big ? 3 : 2, 1); c.fill(); });
    });

    // the data on its way
    for (const r of scene.runs) {
      const s = (t - r.at) / r.k;
      if (s < 0 || s > 4.4) continue;
      travel(stage.ask[r.part], s, 0, 0.9, r.event, "#dfe5fa", r.swarm);
      r.reads.forEach(([file, value, tint], n) => travel([...stage.wires[r.part][file]].reverse(), s, 1.05 + n * 0.12, 1.9 + n * 0.12, value, tint || BLUE));
      r.writes.forEach(([file, value, tint, swarm], n) => travel(stage.wires[r.part][file], s, 2.05 + n * 0.3, 2.85 + n * 0.3, value, tint || SAFFRON, swarm));
      travel(stage.reply[r.part], s, 3.05, 3.9, r.answer, r.tint || SAFFRON);
    }
  };

  /* ------------------------------------------------------------ playback */
  const tabs = [...box.querySelectorAll("[data-scene]")], says = box.querySelector("[data-says]"), button = box.querySelector("[data-play]");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let scene = 0, time = calm ? 2.6 : 0, playing = !calm, visible = false, last = 0, frame = 0, sharp = 2, pace = 16;

  const show = () => {
    draw(scene, time);
    const line = SCENES[scene].says.findLast(([start]) => time >= start)[1];
    if (says.textContent !== line) says.textContent = line;
    tabs.forEach((tab, i) => {
      tab.setAttribute("aria-pressed", i === scene);
      tab.style.setProperty("--done", i === scene ? time / SCENES[i].seconds : 0);
    });
  };
  const tick = (now) => {
    frame = 0;
    time += Math.min(0.1, (now - last) / 1000);
    // a device that cannot keep up gets a less sharp picture, and so a smoother one
    pace = mix(pace, Math.min(100, now - last), 0.04);
    if (pace > 30 && sharp > 0.7) { sharp = Math.min(sharp, devicePixelRatio || 1) * 0.75; pace = 16; fit(); }
    last = now;
    if (time >= SCENES[scene].seconds) { scene = (scene + 1) % SCENES.length; time = 0; }
    show();
    go();
  };
  const go = () => {
    if (playing && visible && !document.hidden) { if (!frame) frame = requestAnimationFrame(tick); } else { cancelAnimationFrame(frame); frame = 0; }
  };
  const play = (on) => {
    playing = on;
    button.setAttribute("aria-label", on ? "Pause" : "Play");
    button.classList.toggle("paused", !on);
    last = performance.now();
    go();
  };
  const fit = () => {
    stage = matchMedia("(max-width: 800px)").matches ? tall : wide;
    const pixels = Math.round(canvas.clientWidth * Math.min(sharp, devicePixelRatio || 1));
    if (!pixels || (canvas.width === pixels && scale === pixels / stage.w)) return;
    canvas.width = pixels;
    canvas.height = Math.round(pixels * stage.h / stage.w);
    scale = pixels / stage.w;
    show();
  };

  tabs.forEach((tab, i) => tab.addEventListener("click", () => { scene = i; time = 0; play(true); show(); }));
  button.addEventListener("click", () => play(!playing));
  canvas.addEventListener("click", () => play(!playing));
  document.addEventListener("visibilitychange", () => { last = performance.now(); go(); });
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; last = performance.now(); go(); }, { threshold: 0.3 }).observe(canvas);
  fit();
  new ResizeObserver(fit).observe(box);
  document.fonts?.load(`600 16px "Geist"`).then(() => document.fonts.load(`500 13px "Geist Mono"`)).then(show);
  box.film = { seek(i, t) { play(false); scene = i; time = t; show(); }, lengths: SCENES.map((s) => s.seconds) };  // for tests
  play(playing);
})();
