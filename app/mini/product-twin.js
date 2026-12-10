/* On a Raspberry Pi with two lines, in the desktop program (app/desktop/main.js, "the twin"): both lines' chains in view, and both
 * edited without switching. The program has a second editor page, a whole editor on the other line with its own connection, and
 * one of the two pages is in view. Each page sends the chain it draws to the program, which hands it to the other page: that page
 * draws it beside its own, in the order of the lines (line 1 on top), as the editor draws a chain, with the line's name and preset
 * over it. A click on it brings the other page into view with the block that was clicked selected there; that page's state, its
 * changes not saved and its connection are there already. The header's switch of the lines and the settings' "Edit line 2" do the
 * same (product-lines.js, product-pi.js). Where the other line is not drawn (the phone holds it, or it is still connecting) the
 * strip of product-lines.js stays. In a browser and in the app there is no program to ask, and none of this exists. */
(() => {
  /* eslint-disable no-undef */
  if (typeof document === "undefined" || typeof fetch !== "function" || typeof location === "undefined" || location.protocol !== "hyperrig:") return;
  const SEND_MS = 150, WANT_EVERY = 2000, NONE_AFTER = 8000;
  const T = { watch: null, asked: 0, mode: "", want: "", noneSince: 0, other: null, sent: "", fresh: true, timer: 0, host: null, root: null, drawn: null, said: false };
  const post = (what, body) => fetch("twin/" + what, { method: "POST", cache: "no-store", body: body === undefined ? undefined : JSON.stringify(body) });
  const lines = () => (typeof hrLinesNow === "function" ? hrLinesNow() : null);
  const linked = () => typeof S !== "undefined" && S.connected && !S.connecting;
  const nameOf = (names, k) => (names && names[k - 1]) || "Line " + k;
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
    const html = linked() ? clean(ch.cloneNode(true)).innerHTML : "", look = ch.className;
    if (!own && there) ch.style.width = "";
    const on = document.querySelector("#snaps .snap.on, #snaps .snap[aria-pressed='true']");
    const lock = document.getElementById("lockTxt");
    const label = document.getElementById("presetLbl");      // "1A" and the name, in two elements
    const preset = label ? [...label.childNodes].map(n => n.textContent.trim()).filter(Boolean).join(" ") : "";
    return { line: ln.line, linked: linked(), name: nameOf(ln.names, ln.line), preset, scene: on ? on.textContent.trim() : "", look, html,
      say: linked() ? "" : ((lock && lock.textContent) || "").trim(), width: own, fresh: T.fresh };
  }
  function send() {
    T.timer = 0;
    if (!has()) return;
    const now = snapshot();
    if (T.watch) T.watch.takeRecords();                        // what the layout of the snapshot changed is no change to send
    if (!now) return;
    const key = JSON.stringify({ ...now, fresh: false });
    if (key === T.sent) return;
    T.sent = key;
    post("chain", now).then(r => { if (r.ok) T.fresh = false; else T.sent = ""; }, () => { T.sent = ""; });
  }
  const later = () => { if (!T.timer) T.timer = setTimeout(send, SEND_MS); };

  /* --- the other page's chain, beside this one --- */
  function hostMake() {
    if (T.host) return;
    T.host = el("section", { className: "hrtw", hidden: true });
    T.host.setAttribute("role", "region");
    T.root = T.host.attachShadow({ mode: "open" });
    /* the editor's own look: its styles, in the shadow root, where the page's code that looks for blocks does not see these */
    for (const s of document.querySelectorAll("style, link[rel='stylesheet']")) T.root.append(s.cloneNode(true));
    const stop = e => { e.preventDefault(); e.stopPropagation(); };
    for (const kind of ["mousedown", "pointerdown", "dblclick", "contextmenu", "dragstart"]) T.root.addEventListener(kind, stop, true);
    T.root.addEventListener("click", e => {
      stop(e);
      if (e.composedPath().some(n => n.classList && n.classList.contains("hrtw-go"))) { go(null); return; }
      const b = e.composedPath().find(n => n.dataset && n.dataset.id !== undefined && n.classList && (n.classList.contains("blk") || n.classList.contains("amp")));
      go(b ? (b.dataset.id === "amp" ? "amp" : Number.isInteger(+b.dataset.id) ? +b.dataset.id : null) : null);
    }, true);
  }
  function ownTag(ln, on) {
    const head = document.getElementById("bhead");
    let tag = document.getElementById("hrTwinOwn");
    if (!on) { if (tag) tag.remove(); return; }
    if (!head) return;
    if (!tag) { tag = el("span", { id: "hrTwinOwn", className: "hrtw-own" }); }
    if (head.firstChild !== tag) head.prepend(tag);
    tag.replaceChildren(el("b", {}, String(ln.line)), el("span", {}, nameOf(ln.names, ln.line)));
    tag.title = "This editor edits " + nameOf(ln.names, ln.line) + " (line " + ln.line + ")";
  }
  function draw() {
    const o = T.other, ln = lines();
    const live = has() && !!o && o.linked && !!o.html && !!ln && ln.lines > 1 && o.line !== ln.line && linked();
    hostMake();
    ownTag(ln, live);
    if (!live) { T.host.hidden = true; T.drawn = null; tell(); return; }
    const head = document.getElementById("bhead"), board = document.querySelector(".mainc > .board") || document.querySelector(".board");
    if (o.line < ln.line) { if (head && T.host.nextElementSibling !== head) head.before(T.host); }      // line 1 on top
    else if (board && T.host.previousElementSibling !== board) board.after(T.host);
    T.host.hidden = false;
    T.host.setAttribute("aria-label", `${o.name} (line ${o.line}) of the Raspberry Pi: click a block to edit it`);
    if (T.drawn === o) { tell(); return; }
    T.drawn = o;
    const chain = el("div", { className: String(o.look || "chain").replace(/[^A-Za-z0-9 _-]/g, "") + " hrtw-chain" });
    const parsed = document.createElement("template");
    parsed.innerHTML = o.html;
    chain.append(clean(parsed.content));
    const card = el("div", { className: "hrtw-card" },
      el("div", { className: "hrtw-hd" },
        el("span", { className: "hrtw-tag" }, el("b", {}, String(o.line)), el("span", {}, o.name)),
        el("span", { className: "hrtw-pre" }, o.preset),
        o.scene ? el("span", { className: "hrtw-scene" }, o.scene) : "",
        el("span", { className: "grow" }),
        el("button", { type: "button", className: "btn mini hrtw-go", title: "Edit " + o.name + ": a click on a block edits that block" }, "Edit " + o.name)),
      el("div", { className: "board hrtw-board" }, chain));
    [...T.root.children].filter(n => !n.matches("style, link")).forEach(n => n.remove());
    T.root.append(card);
    tell();
  }
  /* the strip of product-lines.js is for when this is not drawn */
  function tell() {
    const live = !T.host.hidden;
    if (T.said === live) return;
    T.said = live;
    if (typeof hrLinesShow === "function") hrLinesShow();
  }

  /* --- to the other page, and back --- */
  function go(id) {
    if (!has()) return false;
    post("go", { id: id === undefined ? null : id }).catch(() => {});
    return true;
  }
  globalThis.hrTwinGo = go;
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
      T.want = key; T.fresh = true; T.sent = "";
      keepLive();
      post("want", { line: ln.line }).then(r => { if (!r.ok) T.want = ""; else later(); }, () => { T.want = ""; });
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
      T.mode = st.twin ? "twin" : "page";
      if (T.mode === "twin") { keepLive(); keepDesk(); }
      T.watch = new MutationObserver(later);
      for (const id of ["chain", "presetLbl", "snaps"]) { const n = document.getElementById(id); if (n) T.watch.observe(n, { subtree: true, childList: true, attributes: true, characterData: true }); }
      setInterval(() => { want(); later(); draw(); }, WANT_EVERY);
      later();
    }, () => {});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
