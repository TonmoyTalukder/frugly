// The second film on the home page: how the knowledge graph is built, asked and kept up to date.
// The five scenes are one picture that goes on: each starts where the one before it ended.
// The files, the counts and the answer are those of a small demo shop. The areas are drawn by hand.
(() => {
  const film = window.fruglyFilm(document.querySelector("[data-graph-film]"));
  if (!film) return;
  const { c, part, ease, mix, alpha, round, text, light, at, bends, play } = film;
  const SAFFRON = "#ff8a1f", BLUE = "#6d9bff", GREEN = "#4fd18b", ROSE = "#ff86a5", LILAC = "#b3a4ff";
  const INK = "#f2f4fb", SOFT = "#b4bcd6", DIM = "#8791b3", LINE = "#4a5888";
  const SANS = '"Geist", system-ui, sans-serif', MONO = '"Geist Mono", ui-monospace, monospace';
  const [READ, LINK, GROUP, ASK, FRESH] = [0, 1, 2, 3, 4];

  // [file, what it defines, area, place in the wide picture, place in the tall one]
  const AREAS = [
    { name: "Refunds", colour: ROSE, tint: "#2b1a2a", wide: [178, 52], tall: [94, 24] },
    { name: "Orders", colour: BLUE, tint: "#14234a", wide: [722, 52], tall: [306, 24] },
    { name: "Customers", colour: GREEN, tint: "#112f33", wide: [540, 414], tall: [205, 318] },
    { name: "Used by many", colour: LILAC, tint: "#23224a", wide: [450, 52], tall: [200, 88] },
  ];
  const FILES = [
    ["refunds/page", "RefundPage", 0, [92, 142], [50, 66]], ["orders/total.test", "", 1, [676, 316], [338, 240]], ["money/split", "splitTotal", 3, [532, 296], [232, 262]],
    ["customers/form", "CustomerForm", 2, [486, 462], [150, 352]], ["api/refunds", "POST", 0, [120, 250], [54, 154]], ["orders/list", "OrderList", 1, [712, 112], [280, 52]],
    ["refunds/partial", "partialRefund", 0, [268, 218], [128, 186]], ["customers/save", "saveCustomer", 2, [606, 494], [258, 366]], ["ui/button", "Button", 3, [450, 110], [200, 126]],
    ["orders/page", "OrderPage", 1, [808, 142], [350, 66]], ["refunds/form", "RefundForm", 0, [188, 112], [120, 52]], ["money/index", "", 3, [392, 262], [170, 240]],
    ["api/orders", "GET", 1, [780, 250], [346, 154]], ["customers/page", "CustomerPage", 2, [428, 540], [74, 402]], ["refunds/partial.test", "", 0, [222, 316], [62, 240]],
    ["orders/total", "orderTotal", 1, [632, 218], [272, 186]], ["customers/save.test", "", 2, [700, 540], [322, 402]],
  ].map(([name, defines, area, ...places]) => ({ name, defines, area, places, test: name.endsWith("test") }));
  const of = (name) => FILES.findIndex((f) => f.name === name);
  const SPLIT = of("money/split"), INDEX = of("money/index"), PARTIAL = of("refunds/partial");
  // from, to; a dashed link is a request
  const LINKS = [["refunds/partial", "money/index"], ["money/index", "money/split"], ["orders/total", "money/split"], ["refunds/page", "refunds/form"], ["refunds/form", "ui/button"],
    ["refunds/form", "api/refunds", true], ["api/refunds", "refunds/partial"], ["refunds/partial.test", "refunds/partial"], ["orders/page", "orders/list"], ["orders/list", "ui/button"],
    ["orders/list", "api/orders", true], ["api/orders", "orders/total"], ["orders/total.test", "orders/total"], ["customers/page", "customers/form"], ["customers/form", "ui/button"],
    ["customers/form", "customers/save"], ["customers/save.test", "customers/save"]].map(([a, b, asks]) => [of(a), of(b), asks]);
  // what `frugly graph --affected splitTotal` answers: the step at which each file is reached
  const REACHED = new Map([["money/split", 0], ["money/index", 0.5], ["refunds/partial", 1], ["orders/total", 1], ["api/refunds", 2], ["api/orders", 2],
    ["refunds/partial.test", 2], ["orders/total.test", 2]].map(([name, step]) => [of(name), step]));
  const ANSWER = ["step 1: 2 in the code, 0 in tests", "step 2: 2 in the code, 2 in tests", "text search: finds no other place"];
  const CODE = [
    ["refunds/partial.ts", ['import { share } from "../money";', "share(total, 2)"], PARTIAL],
    ["money/index.ts", ["export { splitTotal as share }", '  from "./split";'], INDEX],
    ["money/split.ts", ["export function splitTotal(", "  total, parts) { … }"], SPLIT],
  ];

  const SCENES = [
    { seconds: 7.6, says: [[0, "frugly reads each file once, on your own computer. No model is asked."], [3.6, "It keeps the names that a file defines, and the names that it takes from other files."]] },
    { seconds: 11, says: [[0, "Here is an import of “share”. But no function has that name."], [2.6, "It passes through another file, where its real name is “splitTotal”."],
      [5.2, "So the link leads to the exact function, and not to a word that looks like it."], [7.4, "The same happens for every import, call and request in the project."]] },
    { seconds: 8.6, says: [[0, "Files that work together move together."], [3.6, "Each area gets its name from what its files are about."],
      [5.8, "A form and its API route share no import. The request between them is the link."]] },
    { seconds: 10.4, says: [[0, "You want to change splitTotal. What uses it?"], [2.9, "First the files that use it, also the one that calls it “share”."],
      [5, "Then what uses those, with the tests to run."], [7, "And it searches for the name as text, to show what the links could have missed."]] },
    { seconds: 7.4, says: [[0, "You edit one file."], [1.8, "Only that file is read again, and its links are drawn anew."], [4.6, "This happens before each answer, so a line number is never old."]] },
  ];

  const wide = { w: 900, h: 600, kind: 0, dot: 11, font: 13, big: 19, code: 13.5, panel: [24, 456, 296, 118], ask: [24, 18, 330, 40],
    loose: (i) => [96 + (i % 5) * 177, 60 + Math.floor(i / 5) * 124], card: [118, 62], boxes: [[34, 386, 300, 100], [300, 224, 276, 100], [600, 62, 262, 100]] };
  const tall = { w: 400, h: 540, kind: 1, dot: 8, font: 10.5, big: 14, code: 12.5, panel: [10, 446, 380, 84], ask: [10, 8, 290, 32],
    loose: (i) => [54 + (i % 4) * 97, 72 + Math.floor(i / 4) * 98], card: [78, 44], boxes: [[14, 384, 290, 88], [70, 226, 262, 88], [124, 68, 256, 88]] };

  const line = ([x1, y1], [x2, y2], colour, width, dash) => {
    c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2);
    c.setLineDash(dash || []); c.strokeStyle = colour; c.lineWidth = width; c.stroke(); c.setLineDash([]);
  };
  const dot = ([x, y], r, colour, ring) => {
    c.beginPath(); c.arc(x, y, r, 0, 7);
    if (ring) { c.fillStyle = "#0b1020"; c.fill(); c.strokeStyle = colour; c.lineWidth = 2.6; c.stroke(); } else { c.fillStyle = colour; c.fill(); }
  };
  const label = (value, x, y, font, colour) => { c.font = font; c.textAlign = "center"; c.lineJoin = "round"; c.strokeStyle = "rgba(7,11,24,.85)"; c.lineWidth = 4; c.strokeText(value, x, y); text(value, x, y, font, colour, "center"); };
  const mono = (value, x, y, size, colour) => text(value, x, y, `500 ${size}px ${MONO}`, colour);

  // an area: its files and the space around them, as one soft shape
  const field = (points, colour, room) => {
    const [mx, my] = [0, 1].map((k) => points.reduce((sum, p) => sum + p[k], 0) / points.length);
    const ring = [...points].sort((a, b) => Math.atan2(a[1] - my, a[0] - mx) - Math.atan2(b[1] - my, b[0] - mx));
    c.beginPath(); ring.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y))); c.closePath();
    c.lineJoin = "round"; c.lineWidth = room * 2; c.strokeStyle = c.fillStyle = colour; c.stroke(); c.fill();
  };

  const draw = (index, t, stage, scale) => {
    const { w, h, dot: r, font } = stage, small = stage.kind === 1;
    c.setTransform(scale, 0, 0, scale, 0, 0);
    c.fillStyle = "#070b18"; c.fillRect(0, 0, w, h);
    light(w * 0.1, h * 0.05, w * 0.5, "#0f62fe", 0.2); light(w * 0.95, h, w * 0.5, "#8757f2", 0.2);

    const moved = (i) => (index < GROUP ? 0 : index > GROUP ? 1 : ease(part(t, 0.4 + i * 0.05, 2.4 + i * 0.05)));
    const places = FILES.map((f, i) => { const [a, b] = [stage.loose(i), f.places[stage.kind]], v = moved(i); return [mix(a[0], b[0], v), mix(a[1], b[1], v)]; });
    const grouped = index < GROUP ? 0 : index > GROUP ? 1 : part(t, 2.7, 3.6);
    const beam = index === READ ? mix(-40, w + 40, part(t, 0.7, 4.7)) : 0;
    const asked = index === ASK ? part(t, 1.6, 2.2) : index === FRESH ? 1 - part(t, 0, 0.7) : 0;  // the rest of the picture steps back
    const reach = index === ASK ? mix(0, 1, ease(part(t, 2.4, 3.6))) + ease(part(t, 4.8, 6)) : index === FRESH ? 2 : 0;
    const windows = index === LINK ? part(t, 0, 0.5) * (1 - part(t, 6.4, 7.1)) : 0;
    const again = index === FRESH ? part(t, 1.6, 2) * (1 - part(t, 6.6, 7.2)) : 0;

    if (grouped) alpha(grouped, () => AREAS.forEach((area, n) => {
      const mine = places.filter((_, i) => FILES[i].area === n);
      field(mine, area.tint, small ? 24 : 38);
    }));
    if (asked) alpha(asked * 0.55, () => { c.fillStyle = "#070b18"; c.fillRect(0, 0, w, h); });

    // the links
    LINKS.forEach(([a, b, asks], n) => {
      let grown = index === READ ? 0 : index === LINK ? ease(part(t, 7.2 + n * 0.09, 7.9 + n * 0.09)) : 1;
      if (index === FRESH && a === PARTIAL) grown = 1 - ease(part(t, 1.2, 1.7)) + ease(part(t, 3.4, 4.2));
      if (!grown) return;
      const from = places[a], to = places[b], end = [mix(from[0], to[0], grown), mix(from[1], to[1], grown)];
      const pulse = index === GROUP && asks ? part(t, 5.7, 6.3) * (1 - part(t, 8, 8.5)) : 0;
      const way = REACHED.has(a) && REACHED.has(b) && REACHED.get(a) > REACHED.get(b);
      const lit = way ? part(reach, REACHED.get(b), REACHED.get(a)) * asked : 0;
      alpha((1 - windows * 0.8) * (1 - asked * 0.72) * 0.95, () => line(from, end, asks ? "#7f93d8" : LINE, small ? 1.5 : 2, asks && [6, 5]));
      if (pulse) { alpha(pulse, () => line(from, end, SAFFRON, 3, [6, 5])); const [x, y] = at(bends(from, to), (t * 0.7) % 1); light(x, y, 22, SAFFRON, pulse); }
      if (lit) { alpha(asked, () => line(to, [mix(to[0], from[0], lit), mix(to[1], from[1], lit)], SAFFRON, small ? 2.6 : 3.4)); if (lit < 1) light(mix(to[0], from[0], lit), mix(to[1], from[1], lit), 26, SAFFRON, 0.9); }
      if (index === FRESH && a === PARTIAL && t > 3.4) alpha(1 - part(t, 4.6, 5.6), () => line(from, end, SAFFRON, 3));
    });

    // the files: a card while they are read, then a dot
    FILES.forEach((f, i) => {
      const [x, y] = places[i], step = REACHED.get(i), area = AREAS[f.area];
      const card = index === READ ? 1 - ease(part(t, 5.6 + (i % 5) * 0.06, 6.5 + (i % 5) * 0.06)) : 0;
      const seen = index === READ ? part(beam, x - 20, x + 40) : 1;
      const hit = asked && step !== undefined ? part(reach, step - 0.15, step) * asked : 0;
      const back = (1 - windows * 0.78) * (1 - asked * 0.6 * (1 - hit));
      if (card < 1) alpha((1 - card) * back, () => {
        const own = grouped > 0 ? area.colour : "#8d9bcf";
        dot([x, y], r, "#8d9bcf", f.test); if (grouped) alpha(grouped, () => dot([x, y], r, own, f.test));
      });
      if (hit) {
        light(x, y, r * 4, SAFFRON, hit * 0.6); alpha(hit, () => dot([x, y], r * (step === 0 ? 1.35 : 1.1), SAFFRON, f.test));
        const wave = part(reach, step, step + 0.45); if (wave > 0 && wave < 1) alpha(1 - wave, () => { c.beginPath(); c.arc(x, y, r + wave * 24, 0, 7); c.strokeStyle = SAFFRON; c.lineWidth = 2; c.stroke(); });
      }
      if (again && i === PARTIAL) {
        light(x, y, r * 6, SAFFRON, again * 0.7); alpha(again, () => dot([x, y], r * 1.25, SAFFRON));
        const turn = part(t, 1.9, 3.4); if (turn < 1) { c.beginPath(); c.arc(x, y, r + 8, turn * 12, turn * 12 + 4); c.strokeStyle = SAFFRON; c.lineWidth = 3; c.stroke(); }
      }
      if (card > 0) alpha(card * part(t, 0, 0.5), () => {
        const [cw, ch] = stage.card, left = x - cw / 2, top = y - ch / 2;
        if (seen > 0 && seen < 1) light(x, y, cw * 0.8, SAFFRON, 0.55 * Math.sin(seen * Math.PI));
        c.fillStyle = "#121a34"; round(left, top, cw, ch, 8); c.fill();
        c.strokeStyle = seen ? "#5a6aa6" : "#2c3658"; c.lineWidth = 1.3; c.stroke();
        const lines = small ? 3 : 4, gap = (ch - 14) / lines;
        for (let n = 0; n < lines; n++) { c.fillStyle = n === 1 && f.defines && seen ? SAFFRON : seen ? "#6877ab" : "#303b60"; round(left + 10, top + 10 + n * gap, (cw - 20) * (0.45 + ((i * 7 + n * 5) % 6) / 11), small ? 3 : 4, 2); c.fill(); }
      });
      const under = y + mix(r, stage.card[1] / 2, card) + font * 1.35, name = small ? f.name.replace("customers/", "").replace("partial.test", "test").replace("total.test", "test") : f.name;
      alpha(part(t, 0, 0.5) * back, () => label(name, x, under, `500 ${font}px ${MONO}`, hit ? INK : SOFT));
      if (index === READ && f.defines) alpha(seen * card, () => label(f.defines, x, under + font * 1.3, `600 ${font}px ${MONO}`, SAFFRON));
    });

    if (index === READ && t > 0.7 && t < 4.75) {
      const g = c.createLinearGradient(beam - 70, 0, beam, 0); g.addColorStop(0, "rgba(255,138,31,0)"); g.addColorStop(1, "rgba(255,138,31,.22)");
      c.fillStyle = g; c.fillRect(beam - 70, 0, 70, h); c.fillStyle = SAFFRON; c.fillRect(beam, 0, 2, h);
    }
    if (grouped) AREAS.forEach((area, n) => alpha((index === GROUP ? part(t, 3.5 + n * 0.25, 4 + n * 0.25) : 1) * (1 - asked * 0.65), () => {
      if (index === ASK && small && n < 2 && asked) c.globalAlpha *= 1 - asked;
      label(area.name, ...area[small ? "tall" : "wide"], `600 ${stage.big}px ${SANS}`, area.colour);
    }));

    // one import, followed through three files
    if (windows) {
      const fold = ease(part(t, 6.4, 7.1));
      const anchor = stage.boxes.map(([x, y, bw, bh]) => [x + bw / 2, y + bh / 2]);
      const path = bends(anchor[0], anchor[1], anchor[2]), going = ease(part(t, 1.2, 2.7)) * 0.5 + ease(part(t, 3.4, 4.9)) * 0.5;
      const straight = part(t, 5.2, 6), mine = small ? [[304, 428], [368, 156]] : [[334, 440], [742, 162]];
      alpha(windows * (1 - straight), () => { line(anchor[0], anchor[1], LINE, 2, [5, 5]); line(anchor[1], anchor[2], LINE, 2, [5, 5]); });
      if (straight > 0) alpha(windows * straight, () => {
        const [a, b] = mine; line(a, [mix(a[0], b[0], straight), mix(a[1], b[1], straight)], SAFFRON, 3.5); dot(a, 5, SAFFRON); if (straight === 1) dot(b, 5, SAFFRON);
      });
      CODE.forEach(([file, rows, i], n) => {
        const [bx, by, bw, bh] = stage.boxes[n], [px, py] = places[i], on = part(t, 0.15 + n * 0.12, 0.6 + n * 0.12);
        const lit = n === 0 ? 1 - part(t, 2.4, 3) + straight : n === 1 ? part(t, 2.5, 2.9) * (1 - part(t, 4.6, 5.1)) : part(t, 4.7, 5.1);
        alpha(on * windows, () => {
          c.save(); c.translate(mix(bx, px, fold), mix(by, py, fold)); c.scale(1 - fold * 0.9, 1 - fold * 0.9);
          if (lit > 0) light(bw / 2, bh / 2, bw * 0.6, SAFFRON, Math.min(1, lit) * 0.35);
          c.fillStyle = "#0d1428"; round(0, 0, bw, bh, 12); c.fill();
          c.strokeStyle = "#3a4779"; c.lineWidth = 1.4; c.stroke(); alpha(Math.min(1, lit), () => { c.strokeStyle = SAFFRON; c.lineWidth = 2; c.stroke(); });
          text(file, 14, 24, `600 ${stage.code}px ${SANS}`, DIM);
          rows.forEach((row, k) => {
            const y = 50 + k * stage.code * 1.75, wide1 = stage.code * 0.6;
            for (const word of ["splitTotal", "share"]) { const from = row.indexOf(word); if (from >= 0) { c.fillStyle = "rgba(255,138,31,.24)"; round(14 + from * wide1 - 3, y - stage.code, word.length * wide1 + 6, stage.code * 1.4, 4); c.fill(); } }
            mono(row, 14, y, stage.code, INK);
          });
          c.restore();
        });
      });
      // the name on its way, and its real name from the second file on
      if (t > 1 && t < 5.3) alpha(part(t, 1, 1.25) * (1 - part(t, 4.9, 5.2)), () => {
        const [x, y] = at(path, going), name = t < 3.05 ? "share" : "splitTotal", tw = name.length * 9.6 + 26;
        light(x, y, 60, SAFFRON, 0.7); c.fillStyle = SAFFRON; round(x - tw / 2, y - 16, tw, 32, 16); c.fill();
        text(name, x, y + 5.5, `600 15.5px ${MONO}`, "#1d1003", "center");
      });
    }

    // what was counted
    const count = (value, on) => alpha(on, () => {
      c.font = `600 ${small ? 12.5 : 15}px ${SANS}`; const cw = c.measureText(value).width + 28, ch = small ? 27 : 33, x = small ? (w - cw) / 2 : 24, y = h - ch - (small ? 10 : 18);
      c.fillStyle = "#17203f"; round(x, y, cw, ch, ch / 2); c.fill(); c.strokeStyle = "#3a4779"; c.lineWidth = 1.2; c.stroke();
      text(value, x + 14, y + ch * 0.66, c.font, INK);
    });
    if (index === READ) count(`${FILES.filter((_, i) => beam > stage.loose(i)[0]).length} files read, ${FILES.filter((f, i) => f.defines && beam > stage.loose(i)[0]).length} names defined`, part(t, 0.5, 0.9));
    if (index === FRESH) count("1 of 17 files read again", part(t, 3.2, 3.6) * (1 - part(t, 6.8, 7.3)));

    if (index === ASK) {
      const [x, y, aw, ah] = stage.ask, line1 = "frugly graph --affected splitTotal", size = small ? 12.5 : 14.5, typed = line1.slice(0, Math.round(line1.length * part(t, 0.4, 1.6)));
      alpha(part(t, 0, 0.35), () => {
        c.fillStyle = "#0d1428"; round(x, y, aw, ah, 10); c.fill(); c.strokeStyle = SAFFRON; c.lineWidth = 1.6; c.stroke();
        mono(typed, x + 14, y + ah * 0.64, size, INK);
        if (t < 1.8) { c.fillStyle = SAFFRON; c.fillRect(x + 16 + typed.length * size * 0.6, y + ah * 0.27, size * 0.5, ah * 0.48); }
      });
      const [px, py, pw, ph] = stage.panel, gap = ph / 3.3, from = [3.6, 6, 7];
      alpha(part(t, 3.3, 3.7), () => {
        c.fillStyle = "#0d1428"; round(px, py, pw, ph, 12); c.fill(); c.strokeStyle = "#3a4779"; c.lineWidth = 1.3; c.stroke();
        ANSWER.forEach((row, n) => alpha(part(t, from[n], from[n] + 0.3), () => mono(row, px + 14, py + gap * (n + 0.95), 13, n === 2 ? GREEN : INK)));
      });
    }
    if (index === FRESH) {
      const [x, y] = places[PARTIAL], ew = small ? 196 : 226, eh = 58, left = Math.min(w - ew - 10, x + 26), top = small ? y + 44 : y - 92;
      alpha(part(t, 0.2, 0.6) * (1 - part(t, 2.6, 3.2)), () => {
        c.fillStyle = "#0d1428"; round(left, top, ew, eh, 10); c.fill(); c.strokeStyle = SAFFRON; c.lineWidth = 1.5; c.stroke();
        mono("- share(total, 2)[0]", left + 13, top + 24, small ? 12 : 13.5, "#ff8b8f"); mono("+ share(total, 2)[1]", left + 13, top + 45, small ? 12 : 13.5, "#7fd6a4");
      });
    }
  };

  play({ scenes: SCENES, wide, tall, draw, still: 7.5 });
})();
