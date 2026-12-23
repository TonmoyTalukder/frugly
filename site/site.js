// frugly site: theme, tabs, copy buttons, menu, docs helpers.
(() => {
  const root = document.documentElement;

  // Theme: light by default; the toggle switches to dark and remembers the choice.
  document.querySelector(".theme-toggle")?.addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("frugly-theme", next); } catch {}
  });

  // Tabs (WAI-ARIA: click, arrow keys, Home/End).
  for (const group of document.querySelectorAll("[data-tabs], [data-skills]")) {
    const tabs = [...group.querySelectorAll('[role="tab"]')];
    const select = (tab, focus) => {
      for (const t of tabs) {
        const on = t === tab;
        t.setAttribute("aria-selected", on);
        t.tabIndex = on ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
      }
      if (focus) tab.focus();
    };
    // The skills page: each skill has its own address, so it can be linked and found by the search.
    if ("skills" in group.dataset) {
      const fromHash = () => {
        const tab = document.getElementById("tab-" + decodeURIComponent(location.hash.slice(1)));
        if (!tab) return;
        select(tab, false);
        group.scrollIntoView({ behavior: "instant" });
      };
      group.addEventListener("click", (e) => {
        const tab = e.target.closest('[role="tab"]');
        if (tab) history.replaceState(null, "", "#" + tab.getAttribute("aria-controls"));
      });
      addEventListener("hashchange", fromHash);
      fromHash();
    }
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => select(tab, false));
      tab.addEventListener("keydown", (e) => {
        const n = tabs.length;
        const next = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: n - 1 }[e.key];
        if (next === undefined) return;
        e.preventDefault();
        select(tabs[(next + n) % n], true);
        if ("skills" in group.dataset) history.replaceState(null, "", "#" + tabs[(next + n) % n].getAttribute("aria-controls"));
      });
    });
  }

  // On phones the docs menu starts folded, so the page itself comes first.
  const docsMenu = document.querySelector(".docs-nav details");
  if (docsMenu && matchMedia("(max-width: 820px)").matches) docsMenu.open = false;

  // Docs code blocks get the same command-and-copy layout as the landing page.
  const copyButton = () => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "copy";
    b.innerHTML = '<svg class="icon copy-icon" aria-hidden="true"><use href="#i-copy"/></svg>' +
      '<svg class="icon done-icon" aria-hidden="true"><use href="#i-check"/></svg><span>Copy</span>';
    return b;
  };
  // every code block in the docs, also those inside lists and tables, gets the frame and copy button
  for (const pre of document.querySelectorAll(".doc pre")) {
    if (pre.closest(".cmd, .window")) continue;
    const wrap = document.createElement("div");
    wrap.className = "cmd";
    pre.replaceWith(wrap);
    wrap.append(pre, copyButton());
  }

  // Long commands wrap only after a "/" (never inside a word); copying is unaffected.
  for (const el of document.querySelectorAll(".cmd pre, .doc :not(pre) > code")) {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (!node.data.includes("/")) continue;
      const frag = document.createDocumentFragment();
      node.data.split(/(?<=\/)/).forEach((part, i) => {
        if (i) frag.append(document.createElement("wbr"));
        frag.append(part);
      });
      node.replaceWith(frag);
    }
  }

  document.addEventListener("click", async (e) => {
    const btn = e.target.closest(".copy");
    if (!btn) return;
    const pre = btn.parentElement.querySelector("pre");
    const text = (pre.querySelector("code") || pre).innerText.replace(/\n$/, "");
    const label = btn.querySelector("span");
    try {
      await navigator.clipboard.writeText(text);
      label.textContent = "Copied";
    } catch {
      const r = document.createRange();
      r.selectNodeContents(pre);
      const s = getSelection();
      s.removeAllRanges();
      s.addRange(r);
      label.textContent = "Selected";
    }
    btn.classList.add("done");
    clearTimeout(btn._t);
    btn._t = setTimeout(() => { label.textContent = "Copy"; btn.classList.remove("done"); }, 1800);
  });

  // The stairs of "why" build up once, when they come into view.
  const why = document.querySelector(".why");
  if (why) new IntersectionObserver(([e], me) => { if (e.isIntersecting) { why.classList.add("build"); me.disconnect(); } }, { threshold: 0.35 }).observe(why);

  // Header rule once the page scrolls; the mobile menu.
  const top = document.querySelector(".top");
  const onScroll = () => top?.classList.toggle("scrolled", scrollY > 8);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();
  const menu = document.querySelector(".menu-toggle");
  const nav = document.getElementById("topnav");
  menu?.addEventListener("click", () => menu.setAttribute("aria-expanded", nav.classList.toggle("open")));
  nav?.addEventListener("click", (e) => {
    if (e.target.closest("a")) { nav.classList.remove("open"); menu?.setAttribute("aria-expanded", false); }
  });

  // The hero: the real output of a test run, then the one line that the agent gets. It folds once
  // after the page opened. Without JavaScript or with reduced motion it shows the result only.
  let fold = () => {};
  const typed = document.querySelector("[data-type]");
  const typing = typed && root.classList.contains("typing");
  const trim = document.querySelector("[data-trim]");
  if (trim) {
    const buttons = [...document.querySelectorAll("[data-side]")];
    const show = (side) => {
      trim.classList.toggle("trimmed", side === "trimmed");
      for (const b of buttons) b.setAttribute("aria-pressed", b.dataset.side === side);
    };
    let chosen = false;
    for (const b of buttons) b.addEventListener("click", () => {
      chosen = true;
      trim.classList.add("moving");
      show(b.dataset.side);
    });
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      show("raw");
      fold = () => { if (!chosen) { trim.classList.add("moving"); show("trimmed"); } };
      if (!typing) setTimeout(fold, 1500);
    }
  }

  // The engineers: choose a kind of project, and its team lights up. It goes through the kinds once when it comes
  // into view, and stops as soon as somebody points at it or uses it.
  const board = document.querySelector("[data-team]");
  if (board) {
    const picks = [...board.querySelectorAll("[data-crew]")], crew = [...board.querySelectorAll("[data-in]")];
    const count = board.querySelector("[data-count]"), files = board.querySelector(".team-says [data-files]");
    const says = board.querySelector(".team-says");
    let tour = 0;
    const pick = (button) => {
      for (const p of picks) p.setAttribute("aria-pressed", p === button);
      let n = 0;
      for (const c of crew) {
        const on = c.dataset.in.split(" ").includes(button.dataset.crew);
        c.classList.toggle("on", on);
        n += on;
      }
      count.textContent = n;
      files.textContent = button.dataset.files;
    };
    const stop = () => { clearInterval(tour); says.setAttribute("aria-live", "polite"); };
    says.removeAttribute("aria-live");
    for (const p of picks) p.addEventListener("click", () => { stop(); pick(p); });
    for (const type of ["pointerenter", "focusin", "touchstart"]) board.addEventListener(type, stop, { passive: true });
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const seen = new IntersectionObserver(([entry]) => {
        if (!entry.isIntersecting) return;
        seen.disconnect();
        let i = 0;
        tour = setInterval(() => { i += 1; pick(picks[i % picks.length]); if (i >= picks.length) stop(); }, 1700);
      }, { threshold: 0.45 });
      seen.observe(board);
    }
  }

  // The headline types "... sessions huge", selects the last word and writes "small" over it. The
  // output next to it folds at the same moment. The whole text keeps its place from the start, so
  // no line moves; a screen reader gets the finished sentence.
  if (typing) (async () => {
    const wait = (ms) => new Promise((done) => setTimeout(done, ms));
    const word = typed.querySelector(".word"), live = word.querySelector(".live");
    const text = typed.firstChild.data;
    const done = document.createElement("span"), caret = document.createElement("i"), rest = document.createElement("span");
    caret.className = "caret";
    rest.className = "ghost";
    rest.textContent = text;
    typed.firstChild.replaceWith(done, caret, rest);
    word.classList.remove("on");
    live.textContent = "";
    root.classList.remove("typing");
    const write = async (value, ms) => {
      const letters = document.createTextNode("");
      live.replaceChildren(letters, caret);
      for (const letter of value) { letters.data += letter; await wait(ms); }
    };
    await wait(250);
    for (let i = 1; i <= text.length; i++) {
      done.textContent = text.slice(0, i);
      rest.textContent = text.slice(i);
      await wait(text[i - 1] === " " ? 70 : 34);
    }
    await write("huge", 75);
    await wait(520);
    word.classList.add("on");
    await wait(420);
    fold();
    await write("small", 85);
    caret.classList.add("blink");
  })();

  // The data flow drawing: show one part of frugly and the files that it touches.
  for (const map of document.querySelectorAll("[data-flow]")) {
    map.querySelector("form").addEventListener("input", (e) => {
      const part = e.target.value;
      map.classList.toggle("picked", part !== "");
      for (const el of map.querySelectorAll("[data-uses]")) el.classList.toggle("on", el.dataset.uses.split(" ").includes(part));
      for (const p of map.querySelectorAll("[data-part]")) p.hidden = p.dataset.part !== part;
    });
  }

  // The architecture article: the five questions of the gate, as in src/frugly/gate.py.
  for (const sim of document.querySelectorAll("[data-sim]")) {
    const form = sim.querySelector("form");
    const steps = [...sim.querySelectorAll(".ladder li")];
    const verdict = sim.querySelector(".sim-verdict");
    const update = () => {
      const f = new FormData(form);
      const size = Number(f.get("window"));
      form.context.max = size === 200 ? 190 : 990;
      const context = Number(form.context.value);
      const failed = f.get("check") === "fail", hold = f.has("hold");
      const ceiling = Math.min(700, size * 0.92);
      sim.querySelector("[data-out=context]").textContent = `${context}k tokens`;
      const stop = f.get("by") === "user" ? 0 : !failed && !hold ? 1 : context >= ceiling ? 2 : f.has("again") ? 3 : -1;
      steps.forEach((li, i) => { li.className = stop < 0 || i < stop ? "yes" : i === stop ? "no" : ""; });
      const reason = failed ? "the latest test, build or lint run in this session failed" : "hold: last step of the task";
      verdict.classList.toggle("runs", stop >= 0);
      verdict.firstElementChild.textContent = stop < 0 ? "Compaction waits" : "Compaction runs";
      verdict.lastElementChild.textContent = stop < 0
        ? `frugly: compaction postponed; ${reason}. It runs by ${ceiling}k tokens at the latest.`
        : ["You asked for it, so nothing holds it back.", "Nothing is failing and no last step is open.",
          `The context has reached the ceiling of ${ceiling}k tokens.`,
          "It already waited once for this call. A second request can mean that the context is full."][stop];
    };
    form.addEventListener("input", update);
    form.addEventListener("submit", (e) => e.preventDefault());
    update();
  }

  // The architecture page: a link to a folded topic opens it, and the menu folds on a small screen.
  const rail = document.querySelector(".rail details");
  if (rail) {
    const narrow = matchMedia("(max-width: 1000px)");
    const fold = () => { rail.open = !narrow.matches; };
    fold();
    narrow.addEventListener("change", fold);
    rail.addEventListener("click", (e) => { if (narrow.matches && e.target.closest("a")) rail.open = false; });
    const topics = [...document.querySelectorAll(".low > details")], all = document.querySelector("[data-open-all]");
    const reveal = () => {
      const target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      const topic = target && target.closest(".low > details");
      if (!topic) return;
      topic.open = true;
      target.scrollIntoView({ behavior: "instant" });
    };
    addEventListener("hashchange", reveal);
    // a second click on the same link does not change the address
    document.addEventListener("click", (e) => { if (e.target.closest(`a[href="${location.hash || "#-"}"]`)) reveal(); });
    addEventListener("beforeprint", () => topics.forEach((t) => { t.open = true; }));
    all.hidden = false;
    all.addEventListener("click", () => {
      const open = topics.some((t) => !t.open);
      topics.forEach((t) => { t.open = open; });
    });
    topics.forEach((t) => t.addEventListener("toggle", () => { all.textContent = topics.every((x) => x.open) ? "Close all" : "Open all"; }));
    reveal();

    // the menu marks the last chapter or topic whose start is above the reading line
    const stops = [...rail.querySelectorAll("a")].map((a) => [a, document.getElementById(a.hash.slice(1))]);
    const here = rail.querySelector("[data-here]");
    let current = null, waiting = false;
    const mark = () => {
      waiting = false;
      const line = Math.min(220, innerHeight / 3);
      const now = stops.filter(([, el]) => el.getBoundingClientRect().top <= line).pop()?.[0] || null;
      if (now === current) return;
      if (current) { current.classList.remove("active"); current.removeAttribute("aria-current"); }
      if (now) { now.classList.add("active"); now.setAttribute("aria-current", "true"); }
      here.textContent = now ? now.textContent : "";
      if (now && !narrow.matches) { // on a low screen the menu scrolls by itself
        const at = now.getBoundingClientRect(), box = rail.getBoundingClientRect();
        if (at.top < box.top || at.bottom > box.bottom) rail.scrollTop += at.top - box.top - box.height / 2;
      }
      current = now;
    };
    const soon = () => { if (!waiting) { waiting = true; requestAnimationFrame(mark); } };
    addEventListener("scroll", soon, { passive: true });
    addEventListener("resize", soon);
    document.addEventListener("toggle", soon, true);
    mark();
  }

  // Docs: mark the section in view in the table of contents.
  const links = [...document.querySelectorAll(".toc a")];
  const targets = new Map(links.map((a) => [document.getElementById(decodeURIComponent(a.hash.slice(1))), a]).filter(([el]) => el));
  if (targets.size) {
    const io = new IntersectionObserver((entries) => {
      for (const en of entries) {
        if (!en.isIntersecting) continue;
        links.forEach((l) => l.classList.remove("active"));
        targets.get(en.target)?.classList.add("active");
      }
    }, { rootMargin: "-20% 0px -70% 0px" });
    targets.forEach((_, el) => io.observe(el));
  }
})();

// Search: every section of the site, and the docs (search.json, made by
// scripts/build_site.py). Loaded on first use; "/" or Ctrl/⌘+K opens it from anywhere.
(() => {
  const btn = document.querySelector(".search-btn");
  if (!btn) return;
  const base = new URL(".", document.currentScript?.src || location.href.replace(/docs\/[^/]*$/, ""));
  const mac = /Mac|iPhone|iPad/.test(navigator.platform);
  let entries = null, loading = null, results = [], active = -1;

  const dlg = document.createElement("dialog");
  dlg.className = "search";
  dlg.setAttribute("aria-label", "Search");
  dlg.innerHTML = `
    <div class="search-box">
      <svg class="icon" aria-hidden="true"><use href="#i-search"/></svg>
      <input type="search" role="combobox" aria-expanded="true" aria-controls="search-results" aria-autocomplete="list"
        placeholder="Search the docs, commands and settings…" autocomplete="off" spellcheck="false" enterkeyhint="go">
      <button type="button" class="search-close" aria-label="Close search"><kbd>Esc</kbd></button>
    </div>
    <ul class="search-results" id="search-results" role="listbox" aria-label="Results"></ul>
    <p class="search-foot" aria-hidden="true"><span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span></p>`;
  document.body.append(dlg);
  const input = dlg.querySelector("input");
  const list = dlg.querySelector(".search-results");
  const status = document.createElement("p");
  status.className = "search-status";
  status.setAttribute("role", "status");
  list.before(status);
  btn.querySelector(".search-key")?.replaceChildren(mac ? "⌘K" : "/");

  const norm = (s) => s.toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "");
  const load = () => loading ||= fetch(new URL("search.json", base))
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { entries = d.map((e) => ({ ...e, ns: norm(e.s || ""), np: norm(e.p), nx: norm(e.x) })); render(); })
    .catch(() => { loading = null; status.textContent = "Search couldn't load. Check your connection and try again."; });

  const open = () => {
    if (!dlg.open) dlg.showModal();
    input.select();
    load();
    render();
  };
  const close = () => dlg.open && dlg.close();
  btn.addEventListener("click", open);
  btn.addEventListener("pointerenter", load, { once: true });
  dlg.querySelector(".search-close").addEventListener("click", close);
  dlg.addEventListener("click", (e) => { if (e.target === dlg) close(); }); // the backdrop
  document.addEventListener("keydown", (e) => {
    const ae = document.activeElement;
    // typing in a field of the page, or in the open search box (a closed one may keep focus)
    const typing = dlg.contains(ae) ? dlg.open : /^(INPUT|TEXTAREA|SELECT)$/.test(ae?.tagName) || ae?.isContentEditable;
    if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey && !e.altKey)) {
      e.preventDefault();
      open();
    }
  });

  // Every word must appear; a heading counts far more than the text under it, a whole phrase
  // more than its words apart, a word's start more than its middle.
  const score = (e, terms, phrase) => {
    let s = 0;
    for (const t of terms) {
      const inS = e.ns.indexOf(t), inP = e.np.indexOf(t), inX = e.nx.indexOf(t);
      if (inS < 0 && inP < 0 && inX < 0) return 0;
      if (inS >= 0) s += 12 + (inS === 0 || /\W/.test(e.ns[inS - 1]) ? 6 : 0);
      if (inP >= 0) s += 4;
      if (inX >= 0) {
        let n = 0;
        for (let i = inX; i >= 0 && n < 6; i = e.nx.indexOf(t, i + t.length)) n++;
        s += n + (inX === 0 || /\W/.test(e.nx[inX - 1]) ? 2 : 0);
      }
    }
    if (terms.length > 1) {
      if (e.ns.includes(phrase)) s += 25;
      else if (e.nx.includes(phrase)) s += 10;
    }
    if (!e.s) s -= 1; // a page's top only when nothing more precise matches as well
    return s;
  };

  // mark puts the query's words in <mark>, building nodes (the text is never parsed as HTML).
  const mark = (el, text, terms) => {
    const nt = norm(text);
    const hits = [];
    for (const t of terms) for (let i = nt.indexOf(t); i >= 0; i = nt.indexOf(t, i + t.length)) hits.push([i, i + t.length]);
    hits.sort((a, b) => a[0] - b[0]);
    let at = 0;
    for (const [a, b] of hits) {
      if (a < at) continue;
      el.append(text.slice(at, a));
      const m = document.createElement("mark");
      m.textContent = text.slice(a, b);
      el.append(m);
      at = b;
    }
    el.append(text.slice(at));
  };

  const snippet = (e, terms) => {
    const first = Math.min(...terms.map((t) => e.nx.indexOf(t)).filter((i) => i >= 0));
    if (!isFinite(first)) return e.x.slice(0, 150) + (e.x.length > 150 ? "…" : "");
    let a = Math.max(0, first - 50);
    if (a > 0) a = e.x.indexOf(" ", a) + 1 || a;
    const b = Math.min(e.x.length, a + 160);
    return (a > 0 ? "…" : "") + e.x.slice(a, b) + (b < e.x.length ? "…" : "");
  };

  const go = (r) => {
    const url = new URL(r.u, base);
    close();
    if (url.pathname === location.pathname && url.hash && !url.hash.includes(":~:")) {
      location.hash = url.hash;
      document.getElementById(decodeURIComponent(url.hash.slice(1)))?.scrollIntoView({ block: "start" });
    } else location.href = url.href;
  };

  const setActive = (i) => {
    const items = list.children;
    if (!items.length) { active = -1; input.removeAttribute("aria-activedescendant"); return; }
    active = (i + items.length) % items.length;
    for (const [n, li] of [...items].entries()) li.setAttribute("aria-selected", String(n === active));
    input.setAttribute("aria-activedescendant", items[active].id);
    items[active].scrollIntoView({ block: "nearest" });
  };

  function render() {
    const q = input.value.trim();
    list.replaceChildren();
    results = [];
    if (!q) {
      status.textContent = entries ? "Type to search everything on the site: docs, commands, settings." : "Loading…";
      return;
    }
    if (!entries) { status.textContent = "Loading…"; return; }
    const phrase = norm(q).replace(/\s+/g, " ");
    const terms = [...new Set(phrase.split(" ").filter(Boolean))];
    results = entries.map((e) => [score(e, terms, phrase), e]).filter(([s]) => s > 0)
      .sort((a, b) => b[0] - a[0]).slice(0, 20).map(([, e]) => e);
    status.textContent = results.length ? `${results.length === 20 ? "Top 20" : results.length} result${results.length === 1 ? "" : "s"}`
      : `Nothing found for “${q}”. Try fewer or different words.`;
    results.forEach((r, i) => {
      const li = document.createElement("li");
      li.id = "sr-" + i;
      li.setAttribute("role", "option");
      const a = document.createElement("a");
      a.href = new URL(r.u, base).href;
      a.tabIndex = -1;
      const where = document.createElement("small");
      where.className = "sr-page";
      where.textContent = r.p;
      const head = document.createElement("b");
      mark(head, r.s || r.p, terms);
      const text = document.createElement("span");
      mark(text, snippet(r, terms), terms);
      a.append(where, head, text);
      a.addEventListener("click", (e) => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); go(r); } });
      li.append(a);
      li.addEventListener("pointermove", () => active !== i && setActive(i));
      list.append(li);
    });
    setActive(0);
  }

  input.addEventListener("input", render);
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(active + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(active - 1); }
    else if (e.key === "Enter" && results[active]) {
      e.preventDefault();
      if (e.metaKey || e.ctrlKey) window.open(new URL(results[active].u, base).href, "_blank", "noopener");
      else go(results[active]);
    }
  });
})();
