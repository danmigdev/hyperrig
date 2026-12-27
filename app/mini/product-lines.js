/* On a Raspberry Pi that runs two lines (platform/rpi/tools/hr_service.c, "Two lines": a guitar and a microphone, say, each with its
 * own chain and presets) both chains are in view. The line this editor edits is the page as always; the other one is a strip under
 * the chain: its name, its preset, its blocks in their order with their splits, each lit or dark as it is on or off. It is read
 * every two seconds with "HRPI look" (hr_service.c, "a line's chain at a glance"), a line of the service's own beside the console,
 * so the other line's console stays with its own editor (a phone, say). A click on the strip edits that line (product-pi.js,
 * hrPiOtherLine); a click on one of its blocks also selects that block once the line's chain is in the page. The header has a
 * switch of the two lines beside the device. The lines' names are the Pi's ("HRPI names"), set in the Pi's settings. With one line,
 * or a pedal, none of this shows. In the desktop program the other line is a whole editor of its own beside this one
 * (product-twin.js): its chain is drawn as this one is, and the switch and a click bring it into view at once; the strip is then
 * only for when that one is not drawn (the phone holds the line, say). */
(() => {
  /* eslint-disable no-undef */
  if (typeof document === "undefined") return;
  const EVERY = 2000, LINES_EVERY = 5, PICK_MS = 20000;
  const L = { lines: 1, line: 1, names: ["", ""], look: null, place: "", ticks: 0, asking: false, busy: false, again: false, failed: "", old: false, pick: null, drawn: "" };
  const say = line => (typeof hrPiService === "function" ? hrPiService(line) : Promise.reject(new Error("no Raspberry Pi")));
  const where = () => (typeof hrPiPlace === "function" ? hrPiPlace() : "");
  const linked = () => typeof S !== "undefined" && S.connected && !S.connecting;
  const nameOf = k => L.names[k - 1] || (k === 1 ? "Guitar" : "Voice");
  function routing() {
    if (typeof hrPiRouting === "function" && (hrPiSetupOk() || (L.lines > 1 && hrPiBothActive()))) return hrPiRouting();
    return { active: L.lines > 1 ? "both" : "guitar", view: L.lines > 1 ? "both" : "guitar", levels: [] };
  }
  const slotName = n => (n >= 0 ? Math.floor(n / 3) + 1 + "ABC"[n % 3] : "");
  const el = (tag, props, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };

  /* "HRPI look K on=1 p=PRESET b=ITEMS pn='NAME'": an item is TYPE[-]@ID, or a split (BRANCH|BRANCH...) whose branches are blocks
   * joined by "+"; "~" at the end when not all of them fit. */
  function blockOf(text) {
    const m = /^([a-z0-9_]+)(-?)@(amp|\d+)$/.exec(text);
    return m ? { type: m[1], on: !m[2], id: m[3] === "amp" ? "amp" : +m[3] } : null;
  }
  function itemsOf(text) {
    const items = [];
    let more = false;
    for (const one of text ? text.split(",") : []) {
      if (one === "~") { more = true; continue; }
      const split = /^\((.*)\)$/.exec(one);
      if (split) {
        const branches = split[1].split("|").map(br => br.split("+").map(blockOf).filter(Boolean)).filter(br => br.length);
        if (branches.length) items.push({ branches });
      } else {
        const b = blockOf(one);
        if (b) items.push(b);
      }
    }
    return { items, more };
  }
  function lookParse(answer) {
    const m = /^HRPI look ([12]) on=([01])(?: p=(-?\d+) b=(\S*) pn='(.*)')?$/.exec(answer || "");
    if (!m || (m[2] === "1" && m[3] === undefined)) return null;
    if (m[2] === "0") return { line: +m[1], on: false };
    return { line: +m[1], on: true, preset: +m[3], name: m[5], ...itemsOf(m[4]) };
  }
  globalThis.hrLinesLook = lookParse;

  /* --- the header's switch and the strip --- */
  let sw = null, strip = null;
  function switchMake() {
    const conn = document.querySelector(".connw");
    if (sw || !conn) return;
    sw = el("div", { className: "hrlsw", role: "group", hidden: true });
    sw.setAttribute("aria-label", "The line of the Raspberry Pi this editor edits");
    for (const k of [1, 2]) {
      const b = el("button", { type: "button" });
      b.dataset.line = String(k);
      b.onclick = () => { if (k !== L.line) void go(null); };
      sw.append(b);
    }
    conn.before(sw);
  }
  function stripMake() {
    const board = document.querySelector(".board");
    if (strip || !board) return;
    strip = el("section", { className: "hrls", id: "hrLineStrip", hidden: true });
    board.after(strip);
  }
  function chip(b, line) {
    const look = b.type === "amp" ? { name: "AMP", c: "#d9b26a" } : typeof lookOf === "function" ? lookOf(b.type) : { name: b.type, c: "#888" };
    const x = el("button", { type: "button", className: "hrls-b" + (b.on ? "" : " off") + (b.type === "amp" ? " hrls-amp" : ""), disabled: L.busy });
    x.style.setProperty("--c", look.c || "#888");
    x.textContent = look.name;
    x.title = look.name + (b.on ? "" : ", off") + ". Click to edit " + nameOf(line) + " with this block selected.";
    x.onclick = e => { e.stopPropagation(); void go(b.id); };
    return x;
  }
  function stripDraw() {
    const other = 3 - L.line, look = L.look;
    const key = JSON.stringify([other, L.names, look, L.failed, L.busy]);
    if (key === L.drawn) return;
    L.drawn = key;
    const head = el("div", { className: "hrls-hd" },
      el("span", { className: "hrls-ln" }, el("b", {}, String(other)), " ", nameOf(other)),
      el("span", { className: "hrls-pre" }, look ? [slotName(look.preset), look.name].filter(Boolean).join(" ") : ""),
      el("span", { className: "grow" }),
      el("button", { type: "button", className: "btn mini hrls-go", disabled: L.busy, onclick: () => void go(null) }, L.busy ? "Switching…" : "Edit " + nameOf(other)));
    const chain = el("div", { className: "hrls-chain" });
    if (look) {
      look.items.forEach((it, i) => {
        if (i) chain.append(el("span", { className: "hrls-to", ariaHidden: "true" }, "›"));
        chain.append(it.branches ? el("span", { className: "hrls-split" }, ...it.branches.map(br => el("span", { className: "hrls-br" }, ...br.map(b => chip(b, other))))) : chip(it, other));
      });
      if (!look.items.length) chain.append(el("span", { className: "hrls-say" }, "No blocks."));
      if (look.more) chain.append(el("span", { className: "hrls-say" }, "and more"));
    } else chain.append(el("span", { className: "hrls-say" }, L.failed ? nameOf(other) + " cannot be read now: " + L.failed + "." : "Reading " + nameOf(other) + "…"));
    strip.replaceChildren(head, chain);
    strip.setAttribute("aria-label", nameOf(other) + " of the Raspberry Pi, not edited here");
    strip.setAttribute("aria-busy", String(L.busy));
  }
  function show() {
    switchMake(); stripMake();
    const config = routing();
    const two = !!where() && linked() && L.lines > 1 && L.place === where() && config.active === "both";
    const live = typeof hrTwinLive === "function" && hrTwinLive();
    if (sw) {
      sw.hidden = !two || live || config.view !== "both";
      for (const b of sw.querySelectorAll("button")) {
        const k = +b.dataset.line, me = k === L.line;
        b.replaceChildren(el("b", {}, String(k)), el("span", {}, nameOf(k)));
        b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); b.disabled = L.busy;
        b.title = me ? "This editor edits " + nameOf(k) : "Edit " + nameOf(k);
      }
    }
    if (strip) {
      strip.hidden = !two || L.old || live || config.view !== "both";
      if (!strip.hidden) stripDraw();
    }
  }

  /* --- to the other line, and the block that was clicked selected there --- */
  async function go(id) {
    if (L.busy || L.lines < 2) return;
    if (typeof hrTwinGo === "function" && hrTwinGo(id)) return;      // the other line's editor is beside this one: into view
    if (typeof hrPiOtherLine !== "function") return;
    const gen = typeof Pedal !== "undefined" ? Pedal.gen : 0;
    L.busy = true; show();
    try {
      if (!await hrPiOtherLine(L.line, L.names)) return;
      L.line = 3 - L.line; L.look = null; L.failed = ""; L.place = ""; L.drawn = "";
      L.pick = id != null ? { id, gen, until: Date.now() + PICK_MS, seen: 0 } : null;
    } catch (e) { if (typeof toast === "function") toast(e.message, "err"); } finally { L.busy = false; show(); }
  }
  /* once the line's chain is read (a new link, no line on its way, the block in the chain twice in a row), the block is selected */
  setInterval(() => {
    const p = L.pick;
    if (!p) return;
    if (Date.now() > p.until) { L.pick = null; return; }
    const ready = typeof Pedal !== "undefined" && Pedal.gen !== p.gen && linked() && !Pedal.busy;
    const d = ready && document.querySelector(`#chain [data-id="${p.id}"]`);
    p.seen = d ? p.seen + 1 : 0;
    if (p.seen < 2) return;
    L.pick = null;
    S.sel = p.id;
    if (typeof render === "function") render(true);
    const now = document.querySelector(`#chain [data-id="${p.id}"]`);
    try { if (now && now.focus) now.focus({ preventScroll: true }); if (now && now.scrollIntoView) now.scrollIntoView({ block: "nearest", inline: "nearest" }); } catch (e) {}
  }, 250);

  /* --- what the Pi says: its lines and their names now and then, the other line's look every two seconds --- */
  async function tick() {
    if (L.asking) return;
    const at = where();
    if (!at || !linked()) {
      if (L.place) { L.place = ""; L.look = null; L.old = false; L.drawn = ""; }
      show();
      return;
    }
    if (document.hidden || L.busy) return;
    L.asking = true;
    try {
      if (at !== L.place || L.again || L.ticks % LINES_EVERY === 0) {
        L.again = false;
        const m = /^HRPI lines ([12]) out=\S+ line=([12])/.exec(await say("HRPI lines"));
        L.lines = m ? +m[1] : 1; L.line = m ? +m[2] : 1;
        const n = L.lines > 1 ? /^HRPI names '([^']*)' '([^']*)'$/.exec(await say("HRPI names").catch(() => "")) : null;
        L.names = n ? [n[1], n[2]] : ["", ""];
        if (at !== L.place) { L.look = null; L.old = false; L.failed = ""; }
        L.place = at;
      }
      L.ticks++;
      if (typeof hrPiSyncSetup === "function") await hrPiSyncSetup();
      if (L.lines > 1 && !L.old && routing().active === "both" && !(typeof hrTwinLive === "function" && hrTwinLive())) {
        let look = null;
        try { look = lookParse(await say("HRPI look " + (3 - L.line))); } catch (e) {
          if (/does not take/.test(e.message || "")) L.old = true;      // a Pi of before the look: the switch only
          else throw e;
        }
        if (look && !look.on) L.lines = 1;
        L.look = look && look.on ? look : L.old ? null : L.look;
        L.failed = look || L.old ? "" : "no answer";
      }
    } catch (e) { L.failed = String(e.message || "no answer").replace(/\.$/, "").toLowerCase(); }
    finally { L.asking = false; show(); }
  }
  setInterval(() => void tick(), EVERY);
  /* the lines or their names changed in the settings (product-pi.js) */
  globalThis.hrLinesAgain = () => { L.again = true; L.drawn = ""; void tick(); };
  /* for product-twin.js: what this page knows of the lines, and the strip and the switch drawn again */
  globalThis.hrLinesNow = () => ({ lines: L.lines, line: L.line, names: L.names.slice(), place: L.place, ...routing() });
  globalThis.hrLinesShow = () => show();
})();
