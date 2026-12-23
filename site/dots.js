// The field of dots behind the dark sections: large at one edge, smaller toward the text, as in the logo.
// They shrink under the pointer. Still for people who ask for less motion; asleep when off the screen.
(() => {
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const STOPS = [[255, 138, 31], [255, 90, 95], [135, 87, 242], [15, 98, 254]], SHADES = 40;
  const shade = (t) => {
    const at = Math.min(0.9999, Math.max(0, t)) * 3, i = Math.floor(at), k = at - i;
    return `rgb(${STOPS[i].map((v, n) => Math.round(v + (STOPS[i + 1][n] - v) * k))})`;
  };
  const colours = Array.from({ length: SHADES }, (_, i) => shade(i / (SHADES - 1)));
  const ease = (a, b, x) => { const k = Math.min(1, Math.max(0, (x - a) / (b - a))); return k * k * (3 - 2 * k); };
  // where the dots are large: x and y go from 0 to 1
  const FIELDS = {
    corner: (x, y) => x * 0.72 + y * 0.72 - 0.42,
    floor: (x, y) => y * 1.5 - 0.72 + Math.abs(x - 0.5) * 0.5,
    sides: (x, y) => Math.abs(x - 0.5) * 1.7 - 0.34 + y * 0.3,
  };

  for (const canvas of document.querySelectorAll("canvas[data-dots]")) {
    const box = canvas.parentElement, c = canvas.getContext("2d"), field = FIELDS[canvas.dataset.dots];
    let w = 0, h = 0, gap = 22, cells = [], seen = false, last = 0, frame = 0;
    const hand = { x: -999, y: -999, near: 0, over: false };

    const measure = () => {
      const r = box.getBoundingClientRect(), dpr = Math.min(1.75, devicePixelRatio || 1);
      if (!r.width) return;
      w = r.width; h = r.height; gap = w < 700 ? 17 : 22;
      canvas.width = w * dpr; canvas.height = h * dpr;
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      // no dots under the words
      const clear = [...box.querySelectorAll("[data-clear]")].map((el) => el.getBoundingClientRect())
        .filter((q) => q.width).map((q) => [q.left - r.left, q.top - r.top, q.right - r.left, q.bottom - r.top]);
      cells = [];
      for (let y = gap / 2; y < h + gap; y += gap) for (let x = gap / 2; x < w + gap; x += gap) {
        let free = 1;
        for (const [l, t, rr, b] of clear) {
          const dx = Math.max(l - x, 0, x - rr), dy = Math.max(t - y, 0, y - b);
          free = Math.min(free, ease(12, 130, Math.hypot(dx, dy)));
        }
        const base = field(x / w, y / h);
        if (free > 0.02 && base > -0.3) cells.push([x, y, base, free, Math.min(SHADES - 1, Math.max(0,
          Math.floor((x / w * 0.85 + (1 - y / h) * 0.15) * SHADES)))]);
      }
      draw(last || 900);
    };

    const draw = (ms) => {
      const t = ms / 1000, paths = colours.map(() => null), most = gap * 0.47;
      hand.near += ((hand.over ? 1 : 0) - hand.near) * 0.12;
      c.clearRect(0, 0, w, h);
      for (const [x, y, base, free, tint] of cells) {
        const wave = Math.sin(x * 0.0062 + t * 0.55) * 0.13 + Math.sin(y * 0.009 - x * 0.004 - t * 0.4) * 0.12;
        let r = ease(0, 0.95, base + wave) * most * free;
        if (hand.near > 0.02) r *= 1 - 0.85 * hand.near * (1 - ease(30, 170, Math.hypot(x - hand.x, y - hand.y)));
        if (r < 0.45) continue;
        const p = paths[tint] || (paths[tint] = new Path2D());
        p.moveTo(x + r, y); p.arc(x, y, r, 0, 6.2832);
      }
      paths.forEach((p, i) => { if (p) { c.fillStyle = colours[i]; c.fill(p); } });
    };

    const tick = (ms) => {
      frame = 0;
      if (!seen || still.matches || document.hidden) return;
      if (ms - last > 32) { last = ms; draw(ms); }
      frame = requestAnimationFrame(tick);
    };
    const wake = () => { if (!frame) frame = requestAnimationFrame(tick); };

    box.addEventListener("pointermove", (e) => {
      if (e.pointerType === "touch") return;
      const r = box.getBoundingClientRect();
      hand.x = e.clientX - r.left; hand.y = e.clientY - r.top; hand.over = true;
    }, { passive: true });
    box.addEventListener("pointerleave", () => { hand.over = false; });
    new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); }).observe(box);
    document.addEventListener("visibilitychange", wake);
    still.addEventListener("change", wake);
    new ResizeObserver(measure).observe(box);
    document.fonts?.ready.then(measure);
  }

  // The header takes the colours of the first screen for as long as it lies on it.
  const bar = document.querySelector(".top.over"), hero = document.querySelector(".hero");
  if (bar && hero) new IntersectionObserver(([e]) => {
    bar.classList.toggle("over", e.isIntersecting); bar.classList.toggle("night", e.isIntersecting);
  }, { rootMargin: "-64px 0px 0px 0px" }).observe(hero);
})();
