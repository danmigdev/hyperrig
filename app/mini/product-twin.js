/* Guitar and Voice in the desktop program. Two independently connected editors
 * draw the same two rows, in the same order. Only the focused page owns the
 * visible block editor. The other page runs its normal editing commands when
 * a control or block in its row is clicked. Both keep running in solo view. */
(() => {
  /* eslint-disable no-undef */
  if (typeof document === "undefined" || typeof fetch !== "function" || typeof location === "undefined" || location.protocol !== "hyperrig:") return;
  const SEND_MS = 150, WANT_EVERY = 2000, NONE_AFTER = 8000;
  const T = { shown: true, watch: null, asked: 0, mode: "", want: "", noneSince: 0, other: null, sent: "", fresh: true, timer: 0, host: null, root: null, drawn: null, said: false };
  const post = (what, body) => fetch("twin/" + what, { method: "POST", cache: "no-store", body: body === undefined ? undefined : JSON.stringify(body) });
  const lines = () => (typeof hrLinesNow === "function" ? hrLinesNow() : null);
  const linked = () => typeof S !== "undefined" && S.connected && !S.connecting;
  const nameOf = (names, k) => (names && names[k - 1]) || (k === 1 ? "Guitar" : "Voice");
  const el = (tag, props, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
  const has = () => T.mode === "twin" || !!T.want;          // the program has the other page

  /* the page out of view keeps its line live: its events, and so the other page's view of its chain */
  function keepLive() {
    if (typeof pageHidden !== "function" || pageHidden.hrTwin) return;
    const live = () => false;
    live.hrTwin = true;
    pageHidden = live;                                       // eslint-disable-line no-global-assign
  }

  /* Out of view the twin has no size (main.js keeps the window's page in the window itself). It keeps the desktop's layout, which
   * the page would leave below 760 pixels for the phone's (PH, PHQ), and lays its chain out at the width the other page draws it at. */
  function keepDesk() {
    if (typeof PHQ === "undefined" || !PHQ || typeof PH === "undefined" || (typeof APP !== "undefined" && APP)) return;
    try { Object.defineProperty(PHQ, "matches", { configurable: true, get: () => false }); } catch (e) { return; }
    if (!PH) return;
    PH = false;                                              // eslint-disable-line no-global-assign
    document.body.classList.remove("ph");
    if (typeof render === "function") render(true);
  }

  /* --- this page's chain, for the other page --- */
  const QUIET = /^on/i;
  function clean(root) {
    for (const n of root.querySelectorAll("script, iframe, object, embed, link, style, template")) n.remove();
    for (const n of root.querySelectorAll("*")) {
      for (const a of [...n.attributes]) if (QUIET.test(a.name) || a.name === "id" || a.name === "draggable" || /^\s*javascript:/i.test(a.value)) n.removeAttribute(a.name);
      if (n.matches("button, input, select, textarea, a, [tabindex]")) n.setAttribute("tabindex", "-1");
    }
    for (const n of root.querySelectorAll(".sel")) n.classList.remove("sel");
    return root;
  }
  function snapshot() {
    const ch = document.getElementById("chain"), ln = lines();
    if (!ch || !ln || !ln.line) return null;
    const own = ch.clientWidth, there = T.other && T.other.width > 0 ? T.other.width : 0;
    if (!own && there) ch.style.width = there + "px";          // out of view: at the width it is drawn at there
    try { if (typeof layoutChain === "function") layoutChain(); } catch (e) { /* drawn as it is */ }
    const connected = linked() && !!ln.place, html = connected ? clean(ch.cloneNode(true)).innerHTML : "", look = ch.className;
    if (!own && there) ch.style.width = "";
    const on = document.querySelector("#snaps .snap.on, #snaps .snap[aria-pressed='true']");
    const lock = document.getElementById("lockTxt");
    const label = document.getElementById("presetLbl");      // "1A" and the name, in two elements
    const preset = label ? [...label.childNodes].map(n => n.textContent.trim()).filter(Boolean).join(" ") : "";
    return { line: ln.line, linked: connected, name: nameOf(ln.names, ln.line), preset, scene: on ? on.textContent.trim() : "", look, html,
      say: connected ? "" : ((lock && lock.textContent) || "").trim(), width: own, controls: connected ? controls() : null, fresh: T.fresh };
  }
  function send() {
    T.timer = 0;
    draw();
    if (!has()) return;
    /* A phone may have changed active inputs, or the first settings read
     * may have completed after this page asked for the second editor. */
    const ln = lines();
    if (!T.reading && linked() && ln?.place && globalThis.hrPiSetupOk?.() && ln.active !== T.active) {
      T.active = ln.active;
      if (T.shown) post("view", { view: ln.view }).catch(() => {});
    }
    const now = snapshot();
    if (T.watch) T.watch.takeRecords();                        // what the layout of the snapshot changed is no change to send
    if (!now) return;
    const key = JSON.stringify({ ...now, fresh: false });
    if (key === T.sent) return;
    T.sent = key;
    post("chain", now).then(r => { if (r.ok) T.fresh = false; else T.sent = ""; }, () => { T.sent = ""; });
  }
  const later = () => { if (!T.timer) T.timer = setTimeout(send, SEND_MS); };

  /* Each page owns a complete editor. Share the visible bank, actual slot, scene
   * choices and available operations; all edits go back to that editor. */
  const slot = () => curPreset >= 0 ? curPreset : hrSlot;
  function controls() {
    const bar = document.getElementById("saveBar");
    const enabled = id => {
      const b = document.getElementById(id);
      return !!b && bar && !bar.hidden && !b.hidden && !b.disabled;
    };
    const title = presetName() || S.pendName || "New preset";
    const live = document.querySelector(".board > .hr-links-live:not([hidden]) .hr-links-status");
    return {
      slot: slot(), bank, title, scene: S.snap,
      slots: Array.from({ length: 3 }, (_, i) => {
        const n = bank * 3 + i;
        return n === slot() ? title : plist.find(p => p[0] === n)?.[1] || "";
      }),
      scenes: S.snaps.map((on, i) => on ? S.snapNames[i] || "" : i === S.snaps.indexOf(0) ? "+ Add" : null),
      save: enabled("saveGo"), discard: enabled("saveDiscard"), dirty: !!edCount(),
      links: !!globalThis.hrPiActions?.() && globalThis.hrPiBothActive?.() && curPreset >= 0 && !!globalThis.hrLinksButton,
      live: live ? live.textContent.trim() : "",
      warning: document.querySelector(".board > .hr-links-warning")?.textContent || ""
    };
  }
  /* A stale row cannot save, edit or revert a different preset. Use the same
   * controls as the ordinary editor, including confirmation and busy checks. */
  const addButtons = "button.add, button.gplus, button.gfork";
  function act(a) {
    if (!linked() || a.line !== lines()?.line || a.slot !== slot()) return;
    const press = selector => document.querySelector(selector)?.click();
    switch (a.op) {
      case "bank": press('#banks [data-bank="' + a.index + '"]'); break;
      case "preset": press('#pList [data-preset="' + a.index + '"] .n'); break;
      case "scene": press('#snaps [data-snap="' + a.index + '"]'); break;
      case "save": if (controls().save) press("#saveGo"); break;
      case "discard": if (controls().discard) press("#saveDiscard"); break;
      case "links": if (controls().links) globalThis.hrLinksOpen?.(curPreset); break;
      case "keep": case "clear": press(".board > .hr-links-live:not([hidden]) .hr-links-" + a.op); break;
      case "add": document.getElementById("chain").querySelectorAll(addButtons)[a.index]?.click(); break;
      case "library": press("#presetBtn"); break;
      case "details": document.body.classList.toggle("hrtw-details"); break;
    }
    later();
  }
  globalThis.hrTwinAct = act;

  const icons = {
    guitar: "M15 7l2 2 4-4 1-3-3 1-4 4zM16 8l-6 6M10 8c-2-1-3 0-3 2-1 2-4 1-5 4-1 4 4 9 8 8 3-1 2-4 4-5 2 0 3-1 2-3l-2-2M6 16l2 2",
    voice: "M8 5a4 4 0 1 1 8 0v6a4 4 0 1 1-8 0zM5 10v1a7 7 0 0 0 14 0M12 18v4M8 22h8",
    prev: "M15 5l-7 7 7 7", next: "M9 5l7 7-7 7", save: "M4 3h13l4 4v14H3V3zM7 3v6h9V3M7 21v-8h10v8",
    mute: "M3 9h4l5-4v14l-5-4H3zM16 9l6 6m-6 0 6-6", undo: "M3 10a9 9 0 1 1 1 7M3 3v7h7",
    links: "M10 13a5 5 0 0 1 0-7l2-2a5 5 0 0 1 7 7l-2 2M14 11a5 5 0 0 1 0 7l-2 2a5 5 0 0 1-7-7l2-2"
  };
  function icon(key) {
    const span = el("span", { className: "hrtw-icon" });
    span.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="' + icons[key] + '"/></svg>';
    return span;
  }
  const btn = (cls, title, onclick, ...children) => el("button", { className: cls, type: "button", title, ariaLabel: title, onclick }, ...children);
  const option = (n, text) => el("option", { value: String(n), textContent: text });
  const label = text => el("span", { className: "hrtw-text" }, text);
  function paint(row, line, ln, c, own) {
    const name = nameOf(ln.names, line), guitar = line === 1;
    row.classList.add("hrtw-row");
    row.dataset.line = line;
    row.setAttribute("aria-label", name);
    const send = (op, index) => {
      const action = { op, line, slot: c.slot, index };
      if (own) act(action);
      else post("go", { action }).catch(() => {});
    };
    const right = (ln.input === "right") === guitar;
    const input = ln.input === "stereo" ? "Stereo" : "Input " + (right ? "R" : "L");
    mixer(row, name, line, ln);
    const key = JSON.stringify([name, line, input, c]);
    if (row.hrDrawn === key) return;
    row.hrDrawn = key;

    const library = el("div", { className: "hrtw-library" });
    const picker = el("select", { ariaLabel: name + " bank" },
      ...Array.from({ length: 10 }, (_, n) => option(n, "Bank " + (n + 1))));
    picker.value = c.bank;
    picker.onchange = () => send("bank", +picker.value);
    const prev = btn("hrtw-prev", name + " previous bank", () => send("bank", c.bank - 1), icon("prev"));
    const next = btn("hrtw-next", name + " next bank", () => send("bank", c.bank + 1), icon("next"));
    prev.disabled = c.bank === 0;
    next.disabled = c.bank === 9;
    library.append(el("div", { className: "hrtw-name" }, icon(guitar ? "guitar" : "voice"), label(name), el("span", {}, input)),
      el("div", { className: "hrtw-bank" }, guitar ? "Rigs" : "Presets", picker, prev, next));
    const slots = el("div", { className: "hrtw-slots" });
    c.slots.forEach((text, i) => {
      const n = 3 * c.bank + i, number = slotTxt(n), current = n === c.slot;
      const b = btn("hrtw-slot", name + " " + number + " " + (text || "empty"), () => send("preset", n),
        el("strong", {}, number), label(text || "Empty"));
      b.dataset.preset = n;
      b.setAttribute("aria-pressed", current);
      if (current && c.dirty) b.append(el("span", { className: "hrtw-dot", title: "Unsaved changes" }));
      slots.append(b);
    });
    library.append(slots);

    const title = btn("hrtw-title", "Open " + name + " library", () => send("library"),
      el("strong", {}, c.slot >= 0 ? slotTxt(c.slot) : ""), label(c.title));
    if (c.dirty) title.append(el("span", { className: "hrtw-dot", title: "Unsaved changes" }));
    const scene = el("select", { className: "hrtw-scene", ariaLabel: name + " scene" });
    if (c.scene < 0) scene.append(option(-1, "Choose"));
    c.scenes.forEach((text, k) => {
      if (text !== null) scene.append(option(k, String(k + 1) + (text ? " · " + text : "")));
    });
    scene.value = c.scene;
    scene.onchange = () => {
      const k = +scene.value;
      scene.value = c.scene; // keep the real value if a confirmation is cancelled
      if (k >= 0) send("scene", k);
    };
    const header = el("div", { className: "hrtw-header" }, title, el("label", {}, el("span", {}, "Scene"), scene));
    if (c.links) {
      const link = hrLinksButton();
      if (link) {
        const b = own ? link : link.cloneNode(true);
        if (!own) b.onclick = () => send("links");
        b.prepend(icon("links"));
        header.append(b);
      }
    }
    if (c.discard) header.append(btn("hrtw-discard", "Discard " + name + " changes", () => send("discard"), icon("undo")));
    const text = guitar ? "Save rig" : "Save preset";
    const save = btn("hrtw-save", text + " · " + name, () => send("save"), icon("save"), label(text));
    save.disabled = !c.save;
    header.append(save, btn("hrtw-more", name + " scene and save options, tempo and tools", () => send("details"), "…"));
    for (const n of row.querySelectorAll(":scope > .hrtw-library, :scope > .hrtw-header, :scope > .hrtw-live")) n.remove();
    row.prepend(library, header);
    if (!own && c.live) row.append(el("div", { className: "hrtw-live" }, label(c.live),
      btn("", "Keep in scene", () => send("keep"), "Keep in scene"), btn("", "Clear", () => send("clear"), "Clear")));
    if (!own && c.warning) row.append(el("div", { className: "hrtw-live", role: "alert" }, label(c.warning)));
    if (own) {
      const selected = c.scene >= 0 ? c.scenes[c.scene] || ("Scene " + (c.scene + 1)) : "";
      document.getElementById("editor").dataset.hrtwTitle = [name, c.slot >= 0 ? slotTxt(c.slot) : "", selected].filter(Boolean).join(" · ");
    }
  }
  function mixer(row, name, line, ln) {
    let box = row.querySelector(".hrtw-mixer");
    const level = globalThis.hrPiSetupOk?.() && ln.levels?.[line - 1];
    if (!level) { box?.remove(); return; }
    if (!box) {
      box = el("div", { className: "hrtw-mixer" }, el("strong", {}), el("output", {}),
        el("input", { type: "range", min: -30, max: 0, step: 1 }), btn("", "Mute", null, icon("mute"), label("Mute")));
      row.append(box);
    }
    const [out, db, range, mute] = box.children;
    if (box.busy || box.drag) return;
    const update = async (value, muted) => {
      box.busy = true;
      range.disabled = mute.disabled = true;
      try { await hrPiLevel(line, value, muted); }
      catch (e) { if (typeof toast === "function") toast(e.message); }
      finally { box.busy = false; range.disabled = mute.disabled = false; draw(); }
    };
    out.textContent = ln.out === "split" ? line === 1 ? "Out L" : "Out R" : "Mix";
    range.value = level.db;
    range.ariaLabel = name + " output level in dB";
    db.textContent = level.db + " dB";
    range.oninput = () => { box.drag = true; db.textContent = range.value + " dB"; };
    range.onchange = () => { box.drag = false; void update(+range.value, level.mute); };
    range.onblur = () => { if (box.drag) { box.drag = false; draw(); } };
    mute.setAttribute("aria-pressed", level.mute);
    mute.ariaLabel = mute.title = "Mute " + name;
    mute.onclick = () => void update(level.db, !level.mute);
  }

  /* The remote chain lives in a shadow root so native editor queries only
   * ever touch their own blocks. Its controls are built locally from data. */
  function hostMake() {
    if (T.host) return;
    T.host = el("section", { className: "hrtw", hidden: true });
    T.host.setAttribute("role", "region");
    T.root = T.host.attachShadow({ mode: "open" });
    for (const s of document.querySelectorAll("style, link[rel='stylesheet']")) T.root.append(s.cloneNode(true));
    T.row = el("div", { className: "board" });
    T.root.append(T.row);
    const stop = e => { e.preventDefault(); e.stopPropagation(); };
    for (const kind of ["mousedown", "pointerdown", "dblclick", "contextmenu", "dragstart"]) {
      T.root.addEventListener(kind, e => { if (e.target.closest(".hrtw-chain")) stop(e); }, true);
    }
    function select(e) {
      if (!e.target.closest(".hrtw-chain")) return;
      stop(e);
      const button = e.target.closest(addButtons);
      if (button) {
        const index = [...T.row.querySelector(".hrtw-chain").querySelectorAll(addButtons)].indexOf(button);
        post("go", { action: { op: "add", line: T.other.line, slot: T.other.controls.slot, index } }).catch(() => {});
        return;
      }
      const id = e.target.closest(".blk[data-id], .amp[data-id], .hr-input[data-id]")?.dataset.id;
      go(id === "amp" || id === "input" ? id : Number.isInteger(+id) ? +id : null);
    }
    T.root.addEventListener("click", select, true);
    T.root.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") select(e); }, true);
  }
  function ready() {
    const ln = lines(), o = T.other;
    return !!(has() && o && o.linked && o.controls && ln && ln.lines > 1 && o.line !== ln.line && linked());
  }
  function draw() {
    const o = T.other, ln = lines();
    const board = document.querySelector(".mainc > .board"), head = document.getElementById("bhead");
    if (!board || !head) return;
    const desk = !!(T.mode && linked() && ln?.place && !PH && ln.active !== "shared" && (ln.lines > 1 || globalThis.hrPiSetupOk?.()));
    document.body.classList.toggle("hrtw-desk", desk);
    if (desk) {
      paint(board, ln.line, ln, controls(), true);
      document.body.dataset.hrtwLine = ln.line;
    } else if (board.classList.contains("hrtw-row")) {
      board.classList.remove("hrtw-row");
      document.body.classList.remove("hrtw-details");
      board.removeAttribute("aria-label");
      delete document.body.dataset.hrtwLine;
      delete document.getElementById("editor").dataset.hrtwTitle;
      delete board.dataset.line;
      delete board.hrDrawn;
      for (const child of board.querySelectorAll(":scope > .hrtw-library, :scope > .hrtw-header, :scope > .hrtw-mixer")) child.remove();
    }
    const show = desk && ready() && ln.view === "both";
    if (!show) {
      if (T.host) T.host.hidden = true;
      tell(false);
      return;
    }
    hostMake();
    if (o.line < ln.line) { if (T.host.nextElementSibling !== head) head.before(T.host); }
    else if (T.host.previousElementSibling !== board) board.after(T.host);
    T.host.hidden = false;
    T.host.setAttribute("aria-label", o.name);
    paint(T.row, o.line, ln, o.controls, false);
    if (o.look !== T.drawn?.look || o.html !== T.drawn?.html) {
      const chain = el("div", { className: String(o.look || "chain").replace(/[^A-Za-z0-9 _-]/g, "") + " hrtw-chain" });
      const parsed = document.createElement("template");
      parsed.innerHTML = o.html;
      chain.append(clean(parsed.content));
      for (const b of chain.querySelectorAll(".blk[data-id], .amp[data-id], .hr-input[data-id], " + addButtons)) {
        b.tabIndex = 0;
        b.setAttribute("role", "button");
      }
      const old = T.row.querySelector(".hrtw-chain");
      if (old) { const x = old.scrollLeft; old.replaceWith(chain); chain.scrollLeft = x; }
      else T.row.append(chain);
      T.drawn = o;
    }
    tell(true);
  }
  function tell(live) {
    if (T.said === live) return;
    T.said = live;
    if (typeof hrLinesShow === "function") hrLinesShow();
  }
  globalThis.hrTwinRedraw = () => { draw(); later(); };
  globalThis.hrTwinShown = () => T.shown;
  globalThis.hrTwinFocus = shown => {
    T.shown = shown;
    if (shown) void globalThis.hrPiSyncSetup?.();
  };
  globalThis.hrTwinReady = ready;
  globalThis.hrTwinView = view => {
    T.active = lines()?.active;
    post("view", { view }).catch(() => {});
    draw();
  };
  globalThis.hrTwinReceiveView = async view => {
    globalThis.hrLinesView?.(view);
    const read = T.reading = globalThis.hrPiSoundRead?.();
    await read;
    if (T.reading !== read) return;
    T.reading = null;
    T.active = lines()?.active;
    draw();
  };

  /* --- to the other page, and back --- */
  function go(id) {
    if (!has()) return false;
    post("go", { id: id === undefined ? null : id }).catch(() => {});
    return true;
  }
  globalThis.hrTwinGo = go;
  /* Only the window page can change the stored port if the Pi needs to close line 2. */
  globalThis.hrTwinSingle = () => {
    if (T.mode !== "twin") return false;
    post("go", { single: true }).catch(() => {});
    return true;
  };
  globalThis.hrTwinLive = () => !!(T.host && !T.host.hidden);
  /* the program hands this page the other one's chain */
  globalThis.hrTwinTake = said => {
    if (!said || typeof said !== "object") return;
    T.other = said;
    if (said.fresh) { T.sent = ""; later(); }               // the other page has just started: it has not seen this one yet
    draw();
  };
  /* this page comes into view because a block of its chain was clicked in the other page */
  globalThis.hrTwinPick = id => {
    if (id === null || id === undefined || typeof S === "undefined") return;
    const d = document.querySelector(`#chain [data-id="${id}"]`);
    if (!d) return;
    S.sel = id;
    if (typeof render === "function") render(true);
    const now = document.querySelector(`#chain [data-id="${id}"]`);
    try { if (now && now.focus) now.focus({ preventScroll: true }); if (now && now.scrollIntoView) now.scrollIntoView({ block: "nearest", inline: "nearest" }); } catch (e) { /* in view enough */ }
  };

  /* --- the window's page asks for the twin while it is on a Pi with two lines, and lets it go when it is not --- */
  function want() {
    if (T.mode !== "page") return;
    const ln = lines(), two = !!ln && ln.lines > 1 && !!ln.place && linked();
    if (two) {
      T.noneSince = 0;
      const key = ln.place + "/" + ln.line;
      if (key === T.want) {
        /* now and then: the program still has the twin (it lets it go when its page stops, or for the installer) */
        if (++T.asked % 5 === 0) post("status").then(r => (r.ok ? r.json() : null)).then(st => { if (st && !st.other && T.want === key) { T.want = ""; T.other = null; draw(); } }, () => {});
        return;
      }
      T.want = key; T.fresh = true; T.sent = ""; T.active = ln.active;
      keepLive();
      post("want", { line: ln.line, view: ln.view }).then(r => { if (!r.ok) T.want = ""; else later(); }, () => { T.want = ""; });
      return;
    }
    if (!T.want) return;
    if (!T.noneSince) { T.noneSince = Date.now(); return; }
    if (Date.now() - T.noneSince < NONE_AFTER) return;
    T.want = ""; T.noneSince = 0; T.other = null;
    draw();
    post("none").catch(() => {});
  }

  function begin() {
    post("status").then(r => (r.ok ? r.json() : null)).then(st => {
      if (!st) return;
      T.shown = st.shown;
      T.mode = st.twin ? "twin" : "page";
      if (T.mode === "twin") { keepLive(); keepDesk(); }
      if (st.twin && st.view) globalThis.hrLinesView?.(st.view);
      T.watch = new MutationObserver(later);
      for (const id of ["chain", "presetLbl", "snaps", "saveBar", "pList"]) { const n = document.getElementById(id); if (n) T.watch.observe(n, { subtree: true, childList: true, attributes: true, attributeFilter: ["class", "style", "aria-pressed", "data-hr"], characterData: true }); }
      const board = document.querySelector(".mainc > .board");
      if (board) T.watch.observe(board, { childList: true });
      setInterval(() => { want(); later(); }, WANT_EVERY);
      later();
    }, () => {});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
