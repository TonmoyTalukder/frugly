// What the two films on the home page share: a canvas, small drawing helpers, and playing scenes with buttons.
// Every frame is worked out from the scene and the time alone, so a film can stop, jump and repeat.
window.fruglyFilm = (box) => {
  const c = box?.querySelector("canvas").getContext("2d");
  if (!c) return null;
  const canvas = c.canvas;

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

  /* ------------------------------------------------------------ playback */
  // scenes: { seconds, says: [[from, text]] }; wide and tall: { w, h, … } for the two shapes of the canvas
  const play = ({ scenes, wide, tall, draw, still = 2.6 }) => {
    const tabs = [...box.querySelectorAll("[data-scene]")], says = box.querySelector("[data-says]"), button = box.querySelector("[data-play]");
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let stage = wide, scale = 1, scene = 0, time = calm ? still : 0, playing = !calm, visible = false, last = 0, frame = 0, sharp = 2, pace = 16;

    const show = () => {
      draw(scene, time, stage, scale);
      const line = scenes[scene].says.findLast(([start]) => time >= start)[1];
      if (says.textContent !== line) says.textContent = line;
      tabs.forEach((tab, i) => {
        tab.setAttribute("aria-pressed", i === scene);
        tab.style.setProperty("--done", i === scene ? time / scenes[i].seconds : 0);
      });
    };
    const tick = (now) => {
      frame = 0;
      time += Math.min(0.1, (now - last) / 1000);
      // a device that cannot keep up gets a less sharp picture, and so a smoother one
      pace = mix(pace, Math.min(100, now - last), 0.04);
      if (pace > 30 && sharp > 0.7) { sharp = Math.min(sharp, devicePixelRatio || 1) * 0.75; pace = 16; fit(); }
      last = now;
      if (time >= scenes[scene].seconds) { scene = (scene + 1) % scenes.length; time = 0; }
      show();
      go();
    };
    const go = () => {
      if (playing && visible && !document.hidden) { if (!frame) frame = requestAnimationFrame(tick); } else { cancelAnimationFrame(frame); frame = 0; }
    };
    const run = (on) => {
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

    tabs.forEach((tab, i) => tab.addEventListener("click", () => { scene = i; time = 0; run(true); show(); }));
    button.addEventListener("click", () => run(!playing));
    canvas.addEventListener("click", () => run(!playing));
    document.addEventListener("visibilitychange", () => { last = performance.now(); go(); });
    new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; last = performance.now(); go(); }, { threshold: 0.3 }).observe(canvas);
    fit();
    new ResizeObserver(fit).observe(box);
    document.fonts?.load(`600 16px "Geist"`).then(() => document.fonts.load(`500 13px "Geist Mono"`)).then(show);
    box.film = { seek(i, t) { run(false); scene = i; time = t; show(); }, lengths: scenes.map((s) => s.seconds) };  // for tests
    run(playing);
  };

  return { c, clamp, part, ease, out, mix, alpha, round, text, between, light, curve, bends, at, play };
};
