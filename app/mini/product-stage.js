/* HyperRig for TANK-MINI, product builds: the stage view for two metres, on a tablet on a stand or a computer on a chair.
 *
 * Few large tiles, in two rows, each filled with what the player chose in Rows (at first: the switches above, the bank below):
 * - Switches: what the switches do in the layout of now (the blocks of Stomp, the scenes of Scenes, the actions of Custom and its pairs A+B and
 *   B+C; in Presets, where the switches are the bank's presets, the scenes of the preset);
 * - Bank: its three presets and a tile that steps the banks, ten of them;
 * - Setlist: up to eight presets, in the order chosen; Scenes: every scene of the preset that plays;
 * - My tiles: up to eight actions, chosen as a pair's are, that the footswitches need not have;
 * - Nothing: the other row takes the room.
 * What plays is a tile filled bright with dark letters; names shrink to fit their tile and are never cut. What is for setting up (the double press
 * and the hold of each switch) is shown only in the near view. The tuner covers the whole screen. Quick EQ opens the global EQ and the input's
 * high-pass of Settings as large sliders, live; Save to pedal keeps them as in Settings. Rows, in the near view, sets up the rows; they are kept on
 * the pedal (TILES, in HyperRig's own record), so they follow it from one computer to another; Save to pedal keeps them. Only the editor's commands of the pedal are used; the page's
 * own stage view (stRender, stDo, the lock) does the rest. */
const HR_ST = { bank: null, page: 0, near: false, eq: false, eqWait: [], hpfWait: null,
  rows: null, known: false, asked: false, want: null, sending: false, set: false, setSig: "", was: {}, warned: false, gen: 0 };
const HR_ST_BANKS = 10, HR_ST_HPF = [0, ...Array.from({ length: 21 }, (_, i) => 20 + 5 * i)];

/* --- The rows: what fills each, as the player set it up (TILES, the editor's bytes, which the firmware keeps in own.c and does not read) --- */
const HR_ST_KINDS = [["Switches", 2], ["Bank", 1], ["Setlist", 3], ["Scenes", 4], ["My tiles", 5], ["Nothing", 6]];
const HR_ST_ONCE = [1, 2, 4];            // what a single row may show: the same tiles twice say nothing more
const HR_ST_MAX = 8, HR_ST_ROW_NAMES = ["Upper row", "Lower row"];
const hrStDefault = () => [{ kind: 2, items: [] }, { kind: 1, items: [] }];
const hrStRowsNow = () => HR_ST.rows || hrStDefault();

/* The bytes: 1 (the version), then for each row its kind, a count and its items: a preset (0 to 29) each for a setlist, an action of three bytes
 * each (as a pair's, product-pairs.js) for my tiles. null when they are of another version or not right. */
function hrStRowsParse(hex) {
  if (typeof hex !== "string" || !/^(?:[0-9a-f]{2})+$/.test(hex)) return null;
  const b = hex.match(/../g).map(x => parseInt(x, 16)), rows = [];
  if (b[0] !== 1) return null;
  let i = 1;
  for (let r = 0; r < 2; r++) {
    if (i + 2 > b.length) return null;
    const kind = b[i], n = b[i + 1], size = kind === 3 ? 1 : kind === 5 ? 3 : 0, items = [];
    i += 2;
    if (kind < 1 || kind > 6 || n > HR_ST_MAX || !size && n || i + size * n > b.length) return null;
    for (let k = 0; k < n; k++, i += size) {
      if (kind === 3) { if (b[i] >= PRESET_N) return null; items.push(b[i]); }
      else { const x = b.slice(i, i + 3); if ((x[0] < 1 || x[0] > 10) && x[0] !== 25) return null; items.push(x); }
    }
    rows.push({ kind, items });
  }
  if (i !== b.length || HR_ST_ONCE.includes(rows[0].kind) && rows[0].kind === rows[1].kind) return null;
  return rows;
}
const hrStRowsHex = rows => [1, ...rows.flatMap(r => [r.kind, r.items.length, ...r.items.flat()])].map(v => v.toString(16).padStart(2, "0")).join("");
/* What the pedal is to keep: nothing for the rows of the start. */
const hrStTilesHex = rows => !rows || hrStRowsHex(rows) === hrStRowsHex(hrStDefault()) ? "" : hrStRowsHex(rows);
function hrStTilesParse(lines) {
  const m = Array.isArray(lines) && lines.map(l => /^TILES (none|(?:[0-9a-f]{2})+)$/.exec(l)).find(Boolean);
  return m ? m[1] === "none" ? "" : m[1] : null;
}
/* The rows as a line, for a backup of the pedal's settings and for putting them back when they were not saved. */
const hrTilesLines = () => HR_ST.known ? ["TILES =" + hrStTilesHex(HR_ST.rows)] : [];

/* Read from the pedal once a connection, with the other settings or when the stage view opens. A reading that a change overtook is left. */
async function hrStRowsLoad(again) {
  if (DEMO) { HR_ST.known = true; return; }
  if (HR_ST.asked && !again || HR_ST.sending || !S.connected || typeof hrOther !== "undefined" && hrOther.kind) return;
  HR_ST.asked = true;
  const gen = HR_ST.gen;
  let hex = null;
  try { hex = hrStTilesParse(await Pedal.cmd("TILES", "TILES", 2000)); } catch (e) { hex = null; }
  if (hex == null || gen !== HR_ST.gen) return;
  const rows = hex ? hrStRowsParse(hex) : null;
  if (hex && !rows && !HR_ST.warned) HR_ST.warned = true, toast("The rows kept on the pedal are not of this HyperRig: the stage view shows the switches and the bank.", "warn", { title: "Rows" });
  HR_ST.rows = rows;
  HR_ST.known = true;
  if (typeof stOpen !== "undefined" && stOpen) stRender();
}

/* The rows changed: shown at once, sent to the pedal, the last of several changes once the one before was answered. */
async function hrStRowsSet(rows) {
  HR_ST.gen++;
  HR_ST.rows = rows;
  stRender();
  if (DEMO || !S.connected) return;
  HR_ST.want = rows;
  if (HR_ST.sending) return;
  HR_ST.sending = true;
  let ok = true;
  try {
    while (HR_ST.want) {
      const hex = hrStTilesHex(HR_ST.want);
      HR_ST.want = null;
      Log.act("stage_rows", { hex });
      if (hrStTilesParse(await Pedal.cmd("TILES =" + hex, "TILES", 2000)) !== hex) ok = false;
    }
  } catch (e) { ok = false; }
  HR_ST.sending = false;
  if (!ok) { toast("The pedal did not take the rows.", "err", { title: "Rows" }); await hrStRowsLoad(true); }
  if (typeof stOpen !== "undefined" && stOpen) stRender();
}

/* The layout of the switches, as Footswitches says it (hrSetup): presets (the pedal's own), live (the pedal's live mode), stomp, scenes or custom. */
function hrStLayout() {
  const k = typeof hrSetup === "function" ? hrSetup() : null;
  return { factory: "presets", live: "live", stomps: "stomp", snaps: "scenes", kept: "custom" }[k] || (typeof fsLay !== "undefined" && fsLay === 0 ? "presets" : "custom");
}

/* The bank shown below: the one chosen here, or the one of the preset that plays, or, with none, the pedal's in Presets. From 0. */
function hrStBank() {
  if (HR_ST.bank != null) return HR_ST.bank;
  if (curPreset >= 0) return Math.min(HR_ST_BANKS - 1, Math.floor(curPreset / PRESETS_PER_BANK));
  return hrStLayout() === "presets" && S.fm && S.fm.bank >= 1 ? Math.min(HR_ST_BANKS - 1, S.fm.bank - 1) : 0;
}

const hrStTile = (cls, key, html, label) => `<button class="hrsttile${cls}" type="button" data-hr="${key}" aria-label="${esc(label)}">${html}</button>`;
const hrStName = (text, sub) => `<span class="hrfit" data-noi18n>${esc(text)}</span>${sub ? `<span class="hrsub">${esc(sub)}</span>` : ""}`;

/* Above in Presets: the scenes of the preset that plays, three to a page and a tile for the next page when there are more than four. */
function hrStScenes() {
  const ks = (S.snaps || []).map((v, k) => k).filter(k => S.snaps[k]);
  if (ks.length < 2) return "";
  const pages = ks.length <= 4 ? 1 : Math.ceil(ks.length / 3), page = Math.min(HR_ST.page, pages - 1), shown = pages === 1 ? ks : ks.slice(3 * page, 3 * page + 3);
  let html = shown.map(k => hrStTile(S.snap === k ? " act" : "", "scene:" + k, hrStName(S.snapNames[k] || `Scene ${k + 1}`, `Scene ${k + 1}`),
    `Scene ${k + 1}${S.snapNames[k] ? ": " + S.snapNames[k] : ""}${S.snap === k ? ", playing" : ""}`)).join("");
  if (pages > 1) html += hrStTile(" step", "scenes:next", hrStName("More scenes", `${page + 1} of ${pages}`), "More scenes");
  return html;
}

const hrStSlot = n => `${Math.floor(n / PRESETS_PER_BANK) + 1}${SLOT(n)}`;
/* A preset's tile: its name, and its place below it. */
function hrStPresetTile(n) {
  const p = plist.find(q => q[0] === n), playing = curPreset === n;
  return hrStTile((playing ? " act" : "") + (p ? "" : " empty"), "preset:" + n, hrStName(p ? p[1] : "Empty", hrStSlot(n)),
    `Preset ${hrStSlot(n)}${p ? ": " + p[1] : ", empty"}${playing ? ", playing" : ""}`);
}

/* The bank: its three presets, and the bank's own tile, with the bank before and the next. */
function hrStBankRow() {
  const b = hrStBank();
  let html = [0, 1, 2].map(k => hrStPresetTile(b * PRESETS_PER_BANK + k)).join("");
  html += `<div class="hrstbank" role="group" aria-label="Bank ${b + 1}"><span class="hrstbankn">Bank <b>${b + 1}</b></span>` +
    `<button type="button" class="hrstbk" data-hr="bank:-1" aria-label="The bank before">&#9664;</button>` +
    `<button type="button" class="hrstbk" data-hr="bank:1" aria-label="The next bank">&#9654;</button></div>`;
  return html;
}

/* A tile of my own: what it shows, whether what it does is on now, and its name for a screen reader. A scene is the preset's own scene, not
 * the one of the group that Scenes is on. */
function hrStMineSays(x) {
  const [t, a, b] = x;
  if (t === 1) {
    const there = !!S.snaps[a], nm = there ? S.snapNames[a] : "", on = there && S.snap === a;
    return { big: nm || `Scene ${a + 1}`, sub: nm ? `Scene ${a + 1}` : there ? "" : "Not in this preset", on, empty: !there,
      label: `Scene ${a + 1}${nm ? ": " + nm : there ? "" : ", not in this preset"}${on ? ", playing" : ""}` };
  }
  if (t === 2) {
    const p = plist.find(q => q[0] === a), then = b < 8 ? `, scene ${b + 1}` : "", on = curPreset === a && (b >= 8 || S.snap === b);
    return { big: p ? p[1] : "Empty", sub: `Preset ${hrStSlot(a)}${then}`, on, empty: !p, label: `Preset ${hrStSlot(a)}${then}${p ? ": " + p[1] : ", empty"}${on ? ", playing" : ""}` };
  }
  if (t === 25) {
    const g = typeof hrGtrInUse === "function" ? hrGtrInUse() : null;
    return { big: g && g.name || "No guitar", sub: "Next guitar", on: false, empty: !g || !g.any,
      label: `Next guitar${g && g.name ? ", in use: " + g.name : ""}` };
  }
  const A = stAct(x), blk = t === 8 && typeof fsBlock === "function" ? fsBlock(x) : null;
  const on = t === 9 ? !!tuOpen : t === 8 ? !!(blk && blk.on) : t === 10 ? !!(S.ampPresent && S.amp) : false;
  return { big: A.big, sub: A.sub, on, empty: t === 8 && !blk || t === 10 && !S.ampPresent, label: `${A.big}${A.sub ? ", " + A.sub : ""}` };
}

/* A row of the player's own: a setlist, the scenes of the preset, my tiles. Without presets or tiles chosen, a tile that opens Rows. */
function hrStOwnRow(r, i) {
  const ask = (name, what) => hrStTile(" step", "rows:open", hrStName(name, what), `${name}: ${what}`);
  if (r.kind === 3) return r.items.length ? r.items.map(hrStPresetTile).join("") : ask("Setlist", "Choose its presets in Rows");
  if (r.kind === 5) return r.items.length ? r.items.map((x, k) => { const d = hrStMineSays(x); return hrStTile((d.on ? " act" : "") + (d.empty ? " empty" : ""), `mine:${HR_ST_MAX * i + k}`, hrStName(d.big, d.sub), d.label); }).join("")
    : ask("My tiles", "Choose them in Rows");
  if (r.kind === 4) {
    const ks = (S.snaps || []).map((v, k) => k).filter(k => S.snaps[k]);
    return ks.length ? ks.map(k => hrStTile(S.snap === k ? " act" : "", "scene:" + k, hrStName(S.snapNames[k] || `Scene ${k + 1}`, `Scene ${k + 1}`),
      `Scene ${k + 1}${S.snapNames[k] ? ": " + S.snapNames[k] : ""}${S.snap === k ? ", playing" : ""}`)).join("")
      : hrStTile(" empty", "none:0", hrStName("No scenes", "In this preset"), "This preset has no scenes");
  }
  return "";
}

/* The rows' elements in their order: the upper row's, then the lower row's; what no row shows is hidden after them. */
function hrStOrder(rows) {
  const box = document.querySelector("#stage .hrstrows");
  if (!box) return;
  const of = (r, i) => r.kind === 1 ? ["hrStBank"] : r.kind === 2 ? ["hrStTop", "stFs"] : r.kind === 6 ? [] : ["hrStX" + i];
  const used = rows.flatMap(of), want = [...used, ...["hrStTop", "stFs", "hrStBank", "hrStX0", "hrStX1"].filter(id => !used.includes(id))].map(id => $(id));
  if (want.some((e, k) => box.children[k] !== e)) box.append(...want);
}

/* In Custom: the pairs, A+B and B+C, as one tile of two halves, when they do something. */
function hrStPairs() {
  if (typeof hrPairs === "undefined") return "";
  if (!hrPairs.set) { if (typeof hrPairsLoad === "function") void hrPairsLoad(); return ""; }
  const ab = hrPairs.set[0], bc = hrPairs.set[2];
  if (!ab[0] && !bc[0]) return "";
  const half = (x, key, name) => `<button type="button" class="hrsthalf${x[0] ? "" : " empty"}" data-hr="${key}" aria-label="${name}: ${esc(hrPairName(x))}">` +
    `<span class="hrsub">${name}</span><span class="hrfit">${esc(x[0] ? hrPairName(x) : "Nothing")}</span></button>`;
  return `<div class="hrstpair">${half(ab, "pair:0", "A+B")}${half(bc, "pair:2", "B+C")}</div>`;
}

/* Font sizes that fit: each name as large as its tile allows, never cut; the preset's name in the header as large as the line allows. */
function hrStFit() {
  const name = $("stName");
  if (name) {
    name.style.fontSize = "";
    let size = parseFloat(getComputedStyle(name).fontSize) || 40;
    while (size > 22 && name.scrollWidth > name.clientWidth + 1) { size -= 2; name.style.fontSize = size + "px"; }
  }
  for (const el of document.querySelectorAll("#stage .hrfit, #stFs .sttile .big")) {
    const tile = el.closest(".hrsttile, .sttile, .hrsthalf");
    if (!tile) continue;
    const r = tile.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    let size = Math.max(20, Math.min(128, Math.round(Math.min(r.height * (el.closest(".hrsthalf") ? .34 : .4), r.width * .3))));
    el.style.fontSize = size + "px";
    while (size > 18 && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)) { size = Math.max(18, size - 2); el.style.fontSize = size + "px"; }
  }
}

function hrStageRender() {
  const st = $("stage");
  if (!st || !stOpen) return;
  if (!HR_ST.asked) void hrStRowsLoad();
  const lay = hrStLayout(), top = $("hrStTop"), fs = $("stFs"), bank = $("hrStBank"), rows = hrStRowsNow(), has = k => rows.some(r => r.kind === k);
  st.dataset.hrlay = lay;
  st.classList.toggle("hrnear", HR_ST.near);
  $("hrStNear").setAttribute("aria-pressed", String(HR_ST.near));
  $("hrStNear").querySelector(".tx").textContent = HR_ST.near ? "Near view" : "Far view";
  // the switches
  const scenes = has(2) && lay === "presets" ? hrStScenes() : "", pairs = has(2) && lay === "custom" ? hrStPairs() : "";
  if (top.innerHTML !== scenes) top.innerHTML = scenes;
  top.hidden = !scenes;
  fs.hidden = !has(2) || lay === "presets";
  const old = fs.querySelector(".hrstpair");
  if (old && old.outerHTML !== pairs) old.remove();
  if (pairs && !fs.querySelector(".hrstpair")) fs.insertAdjacentHTML("beforeend", pairs);
  fs.style.setProperty("--hrn", String(fs.querySelectorAll(":scope > .sttile, :scope > .hrstpair").length || 3));
  // the bank
  bank.hidden = !has(1);
  const row = has(1) ? hrStBankRow() : "";
  if (bank.dataset.html !== row) { bank.innerHTML = row; bank.dataset.html = row; }
  // the rows of the player's own: up to eight tiles, on two lines when there are more than five across, or more than two upright
  rows.forEach((r, i) => {
    const x = $("hrStX" + i), html = hrStOwnRow(r, i);
    if (x.dataset.html !== html) { x.innerHTML = html; x.dataset.html = html; }
    x.hidden = !html;
    const n = Math.max(1, x.children.length), wide = n <= 5 ? n : Math.ceil(n / 2), tall = n <= 2 ? n : n <= 4 ? 2 : Math.ceil(n / 2);
    x.style.setProperty("--hrcl", String(wide));
    x.style.setProperty("--hrcp", String(tall));
    x.style.setProperty("--hrgl", String(n <= 5 ? 1 : 2));
  });
  hrStOrder(rows);
  if (HR_ST.eq) hrStEqShow();
  if (HR_ST.set) hrStSetShow();
  requestAnimationFrame(hrStFit);
}

/* A tile of my own, or a pair's half, pressed. A scene and a preset (and its scene) here, and a pair's bank step as the pedal does it (actions.c: the
 * same place in the next bank or in the one before, nothing loaded when that place is empty); the rest as a switch does them (the page's stDo). */
async function hrStMine(x) {
  const [t, a, b] = x;
  if (t === 1) { if (S.snaps[a]) await goSnap(a); else toast(`Scene ${a + 1} is not in this preset.`, "err"); }
  else if (t === 2) {
    if (!plist.some(p => p[0] === a)) { toast(`Preset ${hrStSlot(a)} is empty.`, "err"); return; }
    if (curPreset !== a) { HR_ST.bank = null; await loadPreset(a); }
    if (b < 8 && S.snaps[b] && S.snap !== b) await goSnap(b);
  } else if (t === 25) { if (typeof hrGtrNext === "function") await hrGtrNext(); }
  else if (t === 22 || t === 23) {
    const to = (Math.max(0, curPreset) + (t === 22 ? 1 : -1) * PRESETS_PER_BANK + PRESET_N) % PRESET_N;
    if (plist.some(p => p[0] === to)) { HR_ST.bank = null; await loadPreset(to); } else toast(`Preset ${hrStSlot(to)} is empty.`, "err");
  } else await stDo(x);
}

async function hrStPress(key) {
  const [what, arg] = key.split(":"), n = +arg;
  if (stLocked || !S.connected && !DEMO) return;
  if (what === "bank") { HR_ST.bank = (hrStBank() + n + HR_ST_BANKS) % HR_ST_BANKS; stRender(); return; }
  if (what === "scenes") { HR_ST.page++; const ks = S.snaps.filter(Boolean).length; if (3 * HR_ST.page >= ks) HR_ST.page = 0; stRender(); return; }
  if (what === "rows") { hrStSetOpen(true); return; }
  if (what === "none") return;
  Log.act("stage_tile", { what, n });
  if (what === "scene") { if (S.snaps[n]) await goSnap(n); }
  else if (what === "preset") { if (plist.some(p => p[0] === n)) { HR_ST.bank = null; await loadPreset(n); } else toast(`Preset ${hrStSlot(n)} is empty.`, "err"); }
  else if (what === "pair" && hrPairs.set) await hrStMine(hrPairs.set[n]);
  else if (what === "mine") { const r = hrStRowsNow()[Math.floor(n / HR_ST_MAX)], x = r && r.kind === 5 && r.items[n % HR_ST_MAX]; if (x) await hrStMine(x); }
  stRender();
}

/* --- Quick EQ: the global EQ and the high-pass, large and live --- */

function hrStEqShow() {
  const box = $("hrStEq");
  if (!box) return;
  box.hidden = !HR_ST.eq;
  if (!HR_ST.eq) return;
  const off = typeof HR_EQ !== "undefined" && !!HR_EQ.kept && (S.geq || []).every(v => !v);
  box.classList.toggle("off", off);
  $("hrStEqOff").hidden = !off;
  (S.geq || [0, 0, 0, 0, 0]).forEach((v, b) => {
    const s = $("hrStEq" + b);
    if (s && document.activeElement !== s && !HR_ST.eqWait[b]) s.value = String(off ? HR_EQ.kept[b] : v);
    const o = $("hrStEqV" + b);
    if (o) o.textContent = `${+(s ? s.value : v) > 0 ? "+" : ""}${s ? s.value : v} dB`;
  });
  const h = $("hrStHpf"), hz = S.hpf == null ? 55 : S.hpf;
  if (h && document.activeElement !== h && !HR_ST.hpfWait) h.value = String(Math.max(0, HR_ST_HPF.indexOf(hz)));
  $("hrStHpfV").textContent = (v => v ? v + " Hz" : "Off")(HR_ST_HPF[+h.value] || 0);
  $("hrStEqNote").textContent = gdDirty ? "Changed: Save to pedal keeps it." : "";
}

async function hrStEqBand(b, v) {
  if (!S.connected && !DEMO) return;
  if (typeof HR_EQ !== "undefined" && HR_EQ.kept && S.geq.every(x => !x)) { toast("The global EQ is off in Settings. Turn it on first.", "warn"); hrStEqShow(); return; }
  if (!S.geq[b] && v && typeof hrEqRoom === "function" && !hrEqRoom(1)) { hrEqFull(); hrStEqShow(); return; }
  Log.act("stage_eq", { b, v });
  const ok = await hrEqSend(b, v);
  if (!ok) toast("The pedal did not take the change. Try again.", "err", { title: "Global EQ" });
  if (HR_EQ.knobs[b] && HR_EQ.knobs[b].show) HR_EQ.knobs[b].show(S.geq[b]);
  if (typeof hrEqShow === "function") hrEqShow();
  if (!DEMO && S.connected) await syncGen();
  hrStEqShow();
}

async function hrStHpfSet(hz) {
  if (!S.connected && !DEMO) return;
  Log.act("stage_hpf", { hz });
  if (DEMO) S.hpf = hz;
  else {
    const r = reply(await Pedal.cmd(`HPF ${hz}`, "HPF"), "HPF"), m = r.match(/^HPF hz=(\d+)/);
    if (m) S.hpf = +m[1]; else toast("The pedal did not take the high-pass: " + r, "err");
  }
  if ($("hpf")) $("hpf").value = String(S.hpf);
  if (!DEMO && S.connected) await syncGen();
  hrStEqShow();
}

/* Moving a slider sends as it goes, the last value at most every 120 ms. */
function hrStSoon(slot, fn) {
  if (slot.t) { slot.next = fn; return; }
  slot.t = setTimeout(async () => { slot.t = 0; const f = slot.next; slot.next = null; if (f) await f(); }, 120);
  slot.next = fn;
}

function hrStEqOpen(on) {
  HR_ST.eq = on;
  if (on && HR_ST.set) { HR_ST.set = false; hrStSetShow(); }
  hrStEqShow();
  if (on) { const s = $("hrStEq0"); if (s) s.focus(); } else $("hrStEqBtn").focus();
}

/* --- Rows: what fills each row, set up over the stage view; changes apply at once, Save to pedal keeps them --- */

function hrStSetOpen(on) {
  if (on && (stLocked || !S.connected && !DEMO)) return;
  HR_ST.set = on;
  if (on && HR_ST.eq) { HR_ST.eq = false; hrStEqShow(); }
  hrStSetShow();
  if (on) { const k = $("hrStSetK0"); if (k) k.focus(); } else $("hrStRowsBtn").focus();
}

/* A row with its kind changed. The kinds a single row may show change places with the other row; a setlist and my tiles come back as they were
 * while the editor is open. */
function hrStSetKind(i, kind) {
  const rows = hrStRowsNow().map(r => ({ kind: r.kind, items: r.items.slice() })), other = rows[1 - i];
  if ([3, 5].includes(rows[i].kind) && rows[i].items.length) HR_ST.was[rows[i].kind] = rows[i].items;
  if (HR_ST_ONCE.includes(kind) && other.kind === kind) { other.kind = rows[i].kind; other.items = rows[i].items; }
  rows[i] = { kind, items: [3, 5].includes(kind) ? (HR_ST.was[kind] || []).slice() : [] };
  void hrStRowsSet(rows);
}

/* The items of a row changed: one taken out, moved, added or made another. */
function hrStSetItems(i, fn) {
  const rows = hrStRowsNow().map(r => ({ kind: r.kind, items: r.items.slice() }));
  rows[i].items = fn(rows[i].items).slice(0, HR_ST_MAX);
  void hrStRowsSet(rows);
}

const hrStOpt = (s, list, value) => {
  for (const [lab, v, off] of list) { const o = document.createElement("option"); o.value = String(v); o.textContent = lab; if (off) o.disabled = true; s.appendChild(o); }
  s.value = String(value);
  return s;
};
const hrStSel = (id, aria, list, value, change) => { const s = hrStOpt(document.createElement("select"), list, value); s.id = id; s.setAttribute("aria-label", aria); s.onchange = () => change(s.value); return s; };
const hrStBtn = (id, text, aria, fn, off) => { const b = document.createElement("button"); b.type = "button"; b.className = "stbtn"; b.id = id; b.textContent = text; b.setAttribute("aria-label", aria); b.disabled = !!off; b.onclick = fn; return b; };
const hrStPresetList = () => [...Array(PRESET_N).keys()].map(n => { const q = plist.find(z => z[0] === n); return [`${hrStSlot(n)} ${q ? q[1] : "(empty)"}`, n]; });

/* The selects of a tile's action, as a pair's are chosen (product-pairs.js): what it does, then its scene, its preset and scene, or its block. */
function hrStSetAction(id, aria, x, change) {
  const out = [hrStSel(id, `${aria}: what it does`, HR_PAIR_ACTS.filter(z => z[1]), x[0], v => { const t = +v; change(t === 2 ? [2, Math.max(0, curPreset), 255] : t === 8 ? [8, 0, 0] : [t, 0, 255]); })];
  if (x[0] === 1) out.push(hrStSel(id + "s", `${aria}: scene`, [...Array(8).keys()].map(n => [`Scene ${n + 1}`, n]), x[1], v => change([1, +v, 255])));
  if (x[0] === 2) {
    out.push(hrStSel(id + "p", `${aria}: preset`, hrStPresetList(), x[1], v => change([2, +v, x[2]])));
    out.push(hrStSel(id + "s", `${aria}: scene`, [["no scene", 255], ...[...Array(8).keys()].map(n => [`then scene ${n + 1}`, n])], x[2], v => change([2, x[1], +v])));
  }
  if (x[0] === 8 && typeof fsBlks === "function") {
    const blks = fsBlks(), cur = fsBlock([8, x[1], x[2]]), list = blks.map(q => [fsBlockName(q), q.id]);
    if (!cur) list.unshift([blks.length ? fsBlockGone([8, x[1], x[2]]) : "No blocks in the chain", "-"]);
    out.push(hrStSel(id + "b", `${aria}: block`, list, cur ? cur.id : "-", v => { const q = blks.find(z => String(z.id) === v), w = q && fsIdent(q); if (w) change([8, w[0], w[1]]); }));
  }
  return out;
}

/* The set-up, drawn anew when the rows, the presets or the blocks it names changed (not at every drawing of the stage view, which would close a
 * list that is open); the focus stays on the control that had it. */
function hrStSetShow() {
  const box = $("hrStSet");
  if (!box) return;
  box.hidden = !HR_ST.set;
  $("hrStRowsBtn").setAttribute("aria-expanded", String(HR_ST.set));
  $("hrStSetNote").textContent = gdDirty ? "Changed: Save to pedal keeps it." : "";
  if (!HR_ST.set) { HR_ST.setSig = ""; return; }
  const rows = hrStRowsNow(), blocks = typeof fsBlks === "function" ? fsBlks().map(q => [q.id, fsBlockName(q)]) : [];
  const sig = JSON.stringify([rows, plist, blocks, curPreset]);
  if (sig === HR_ST.setSig) return;
  HR_ST.setSig = sig;
  const had = document.activeElement && box.contains(document.activeElement) ? document.activeElement.id : null, list = $("hrStSetRows");
  list.textContent = "";
  rows.forEach((r, i) => {
    const sec = document.createElement("section"), h = document.createElement("h3"), head = document.createElement("div");
    sec.className = "hrstset";
    sec.setAttribute("aria-labelledby", "hrStSetT" + i);
    h.id = "hrStSetT" + i;
    h.textContent = HR_ST_ROW_NAMES[i];
    head.className = "hrstseth";
    head.append(h, hrStSel("hrStSetK" + i, `${HR_ST_ROW_NAMES[i]}: what it shows`, HR_ST_KINDS, r.kind, v => hrStSetKind(i, +v)));
    sec.appendChild(head);
    if (r.kind === 3 || r.kind === 5) {
      const ol = document.createElement("ol");
      ol.className = "hrstsetl";
      r.items.forEach((it, k) => {
        const li = document.createElement("li"), what = r.kind === 3 ? `${HR_ST_ROW_NAMES[i]}, preset ${k + 1}` : `${HR_ST_ROW_NAMES[i]}, tile ${k + 1}`;
        if (r.kind === 3) { const q = plist.find(z => z[0] === it), s = document.createElement("span"); s.className = "hrstsetn"; s.textContent = `${hrStSlot(it)} ${q ? q[1] : "(empty)"}`; li.appendChild(s); }
        else li.append(...hrStSetAction(`hrStSet${i}a${k}`, what, it, y => hrStSetItems(i, a => a.map((z, j) => j === k ? y : z))));
        const move = by => hrStSetItems(i, a => { const b = a.slice(); [b[k], b[k + by]] = [b[k + by], b[k]]; return b; });
        const keys = document.createElement("span");
        keys.className = "hrstsetb";
        keys.append(hrStBtn(`hrStSet${i}u${k}`, "▲", `${what}: move up`, () => move(-1), k === 0),
          hrStBtn(`hrStSet${i}d${k}`, "▼", `${what}: move down`, () => move(1), k === r.items.length - 1),
          hrStBtn(`hrStSet${i}x${k}`, "✕", `${what}: take out`, () => hrStSetItems(i, a => a.filter((z, j) => j !== k))));
        li.appendChild(keys);
        ol.appendChild(li);
      });
      sec.appendChild(ol);
      const more = document.createElement("p");
      more.className = "hrstsetm";
      if (r.items.length >= HR_ST_MAX) more.textContent = `Eight is the most a row shows.`;
      else if (r.kind === 3) more.appendChild(hrStSel("hrStSetA" + i, `${HR_ST_ROW_NAMES[i]}: add a preset`, [["Add a preset…", "-"], ...hrStPresetList()], "-",
        v => { if (v !== "-") hrStSetItems(i, a => [...a, +v]); }));
      else more.appendChild(hrStBtn("hrStSetA" + i, "Add a tile", `${HR_ST_ROW_NAMES[i]}: add a tile`, () => hrStSetItems(i, a => [...a, [9, 0, 255]])));
      sec.appendChild(more);
    }
    list.appendChild(sec);
  });
  if (had && $(had)) $(had).focus();
}

/* Once the page has made its own stage view: HyperRig's rows, buttons and Quick EQ in it, and its drawing after the page's. */
window.addEventListener("load", () => {
  "use strict";
  const st = document.getElementById("stage");
  if (!st || typeof stRender !== "function") return;
  // the rows: above and below, between the header and the chips of the chain; the player's own two (a setlist, the scenes, my tiles) after them
  const rows = document.createElement("div"), top = document.createElement("div"), bank = document.createElement("div");
  rows.className = "hrstrows"; top.id = "hrStTop"; top.className = "hrstrow"; bank.id = "hrStBank"; bank.className = "hrstrow hrstbankrow";
  top.hidden = true;
  const own = [0, 1].map(i => { const x = document.createElement("div"); x.id = "hrStX" + i; x.className = "hrstrow hrstx"; x.hidden = true; return x; });
  const fs = document.getElementById("stFs");
  fs.before(rows);
  rows.append(top, fs, bank, ...own);
  fs.classList.add("hrstrow");
  // the near view and Quick EQ, beside the page's buttons
  const tuner = document.getElementById("stTuner");
  tuner.insertAdjacentHTML("beforebegin",
    '<button class="stbtn hrnearbtn" id="hrStNear" type="button" aria-pressed="false" title="The double press and the hold of each switch"><span class="tx">Far view</span></button>' +
    '<button class="stbtn" id="hrStEqBtn" type="button" aria-label="Quick EQ"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4v16M12 4v16M19 4v16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><rect x="3" y="13" width="4" height="3" fill="currentColor"/><rect x="10" y="7" width="4" height="3" fill="currentColor"/><rect x="17" y="11" width="4" height="3" fill="currentColor"/></svg><span class="tx">Quick EQ</span></button>' +
    '<button class="stbtn" id="hrStRowsBtn" type="button" aria-label="Rows" aria-expanded="false" title="What fills each row"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="7" rx="1.5" fill="none" stroke="currentColor" stroke-width="2"/><rect x="3" y="13" width="18" height="7" rx="1.5" fill="none" stroke="currentColor" stroke-width="2"/></svg><span class="tx">Rows</span></button>');
  const bands = (typeof GEQ_HZ !== "undefined" ? GEQ_HZ : ["100", "400", "1.2k", "3.2k", "7k"]).map((hz, b) =>
    `<label class="hrsteqb"><output id="hrStEqV${b}">0 dB</output><input type="range" id="hrStEq${b}" min="-12" max="12" step="1" value="0" aria-label="${hz} Hz, dB"><span>${hz} Hz</span></label>`).join("");
  st.insertAdjacentHTML("beforeend",
    `<div class="hrsteq" id="hrStEq" role="dialog" aria-label="Quick EQ" hidden><div class="hrsteqh"><b>Quick EQ</b><span class="hrsteqn" id="hrStEqNote" role="status"></span>` +
    `<span class="grow"></span><button type="button" class="stbtn" id="hrStEqFlat">Flat</button><button type="button" class="stbtn" id="hrStEqSave">Save to pedal</button>` +
    `<button type="button" class="stbtn ico" id="hrStEqX" aria-label="Close Quick EQ"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button></div>` +
    `<p class="hrsteqoff" id="hrStEqOff" hidden>The global EQ is off in Settings. <button type="button" class="stbtn" id="hrStEqOn">Turn it on</button></p>` +
    `<div class="hrsteqbands">${bands}</div><label class="hrsthpf"><span>High-pass</span><input type="range" id="hrStHpf" min="0" max="${HR_ST_HPF.length - 1}" step="1" aria-label="Input high-pass"><output id="hrStHpfV">55 Hz</output></label></div>`);
  st.insertAdjacentHTML("beforeend",
    `<div class="hrsteq hrstsetbox" id="hrStSet" role="dialog" aria-label="Rows" hidden><div class="hrsteqh"><b>Rows</b><span class="hrsteqn" id="hrStSetNote" role="status"></span>` +
    `<span class="grow"></span><button type="button" class="stbtn" id="hrStSetFirst">As at first</button><button type="button" class="stbtn" id="hrStSetSave">Save to pedal</button>` +
    `<button type="button" class="stbtn ico" id="hrStSetX" aria-label="Close Rows"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button></div>` +
    `<p class="hrstsetp">What fills each row of the stage view. Changes show at once; Save to pedal keeps them on the pedal, for every computer.</p>` +
    `<div class="hrstsetrows" id="hrStSetRows"></div></div>`);
  st.addEventListener("click", e => {
    const t = e.target.closest("[data-hr]");
    if (t && st.contains(t)) { e.preventDefault(); void hrStPress(t.dataset.hr); }
  });
  $("hrStNear").onclick = () => { HR_ST.near = !HR_ST.near; stRender(); };
  $("hrStEqBtn").onclick = () => hrStEqOpen(!HR_ST.eq);
  $("hrStEqX").onclick = () => hrStEqOpen(false);
  $("hrStEqOn").onclick = async () => { if (typeof hrEqSwitch === "function") await hrEqSwitch(true); hrStEqShow(); };
  $("hrStEqFlat").onclick = async () => { if (typeof hrEqPut === "function") await hrEqPut([0, 0, 0, 0, 0], null); hrStEqShow(); };
  $("hrStEqSave").onclick = async () => { await gdSave(); hrStEqShow(); };
  $("hrStRowsBtn").onclick = () => hrStSetOpen(!HR_ST.set);
  $("hrStSetX").onclick = () => hrStSetOpen(false);
  $("hrStSetFirst").onclick = () => { HR_ST.was = {}; void hrStRowsSet(hrStDefault()); };
  $("hrStSetSave").onclick = async () => { await gdSave(); hrStSetShow(); };
  for (let b = 0; b < 5; b++) {
    const s = $("hrStEq" + b), slot = {};
    s.oninput = () => { HR_ST.eqWait[b] = true; $("hrStEqV" + b).textContent = `${+s.value > 0 ? "+" : ""}${s.value} dB`; hrStSoon(slot, async () => { await hrStEqBand(b, +s.value); HR_ST.eqWait[b] = false; }); };
  }
  const hp = $("hrStHpf"), hslot = {};
  hp.oninput = () => { HR_ST.hpfWait = true; $("hrStHpfV").textContent = (v => v ? v + " Hz" : "Off")(HR_ST_HPF[+hp.value]); hrStSoon(hslot, async () => { await hrStHpfSet(HR_ST_HPF[+hp.value]); HR_ST.hpfWait = false; }); };
  // Escape closes Quick EQ or Rows before the stage view
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !stOpen || !HR_ST.eq && !HR_ST.set) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (HR_ST.eq) hrStEqOpen(false); else hrStSetOpen(false);
  }, true);
  window.addEventListener("resize", () => { if (stOpen) requestAnimationFrame(hrStFit); });
  const page = stRender, close = stageClose;
  // eslint-disable-next-line no-global-assign
  stRender = function () { const r = page.apply(this, arguments); hrStageRender(); return r; };
  // eslint-disable-next-line no-global-assign
  stageClose = function () { HR_ST.eq = false; HR_ST.set = false; HR_ST.bank = null; hrStEqShow(); hrStSetShow(); return close.apply(this, arguments); };
});

/* Read again after the pedal was away. */
(() => {
  let was = false;
  setInterval(() => {
    const on = !!S.connected;
    if (on === was) return;
    was = on;
    if (!on) { HR_ST.rows = null; HR_ST.known = false; HR_ST.asked = false; HR_ST.want = null; HR_ST.warned = false; }
  }, 500);
})();
