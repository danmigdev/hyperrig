/* HyperRig for TANK-MINI, product builds: the stage view for two metres, on a tablet on a stand or a computer on a chair.
 *
 * Few large tiles, in two rows: above, what the switches do in the layout of now (the blocks of Stomp, the scenes of Scenes, the actions of
 * Custom and its pairs A+B and B+C; in Presets, where the switches are the bank's presets, the scenes of the preset); below, the bank: its three
 * presets and a tile that steps the banks, ten of them. What plays is a tile filled bright with dark letters; names shrink to fit their tile and
 * are never cut. What is for setting up (the double press and the hold of each switch) is shown only in the near view. The tuner covers the
 * whole screen. Quick EQ opens the global EQ and the input's high-pass of Settings as large sliders, live; Save to pedal keeps them as in
 * Settings. Only the editor's commands of the pedal are used; the page's own stage view (stRender, stDo, the lock) does the rest. */
const HR_ST = { bank: null, page: 0, near: false, eq: false, eqWait: [], hpfWait: null };
const HR_ST_BANKS = 10, HR_ST_HPF = [0, ...Array.from({ length: 21 }, (_, i) => 20 + 5 * i)];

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

/* Below: the three presets of the bank, and the bank's own tile, with the bank before and the next. */
function hrStBankRow() {
  const b = hrStBank(), slot = n => `${Math.floor(n / PRESETS_PER_BANK) + 1}${SLOT(n)}`;
  let html = [0, 1, 2].map(k => {
    const n = b * PRESETS_PER_BANK + k, p = plist.find(q => q[0] === n), playing = curPreset === n;
    return hrStTile((playing ? " act" : "") + (p ? "" : " empty"), "preset:" + n, hrStName(p ? p[1] : "Empty", slot(n)),
      `Preset ${slot(n)}${p ? ": " + p[1] : ", empty"}${playing ? ", playing" : ""}`);
  }).join("");
  html += `<div class="hrstbank" role="group" aria-label="Bank ${b + 1}"><span class="hrstbankn">Bank <b>${b + 1}</b></span>` +
    `<button type="button" class="hrstbk" data-hr="bank:-1" aria-label="The bank before">&#9664;</button>` +
    `<button type="button" class="hrstbk" data-hr="bank:1" aria-label="The next bank">&#9654;</button></div>`;
  return html;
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
    while (size > 18 && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)) { size -= 2; el.style.fontSize = size + "px"; }
  }
}

function hrStageRender() {
  const st = $("stage");
  if (!st || !stOpen) return;
  const lay = hrStLayout(), top = $("hrStTop"), fs = $("stFs"), bank = $("hrStBank");
  st.dataset.hrlay = lay;
  st.classList.toggle("hrnear", HR_ST.near);
  $("hrStNear").setAttribute("aria-pressed", String(HR_ST.near));
  $("hrStNear").querySelector(".tx").textContent = HR_ST.near ? "Near view" : "Far view";
  const scenes = lay === "presets" ? hrStScenes() : "", pairs = lay === "custom" ? hrStPairs() : "";
  if (top.innerHTML !== scenes) top.innerHTML = scenes;
  top.hidden = !scenes;
  fs.hidden = lay === "presets";
  const old = fs.querySelector(".hrstpair");
  if (old && old.outerHTML !== pairs) old.remove();
  if (pairs && !fs.querySelector(".hrstpair")) fs.insertAdjacentHTML("beforeend", pairs);
  fs.style.setProperty("--hrn", String(fs.querySelectorAll(":scope > .sttile, :scope > .hrstpair").length || 3));
  const row = hrStBankRow();
  if (bank.dataset.html !== row) { bank.innerHTML = row; bank.dataset.html = row; }
  if (HR_ST.eq) hrStEqShow();
  requestAnimationFrame(hrStFit);
}

async function hrStPress(key) {
  const [what, arg] = key.split(":"), n = +arg;
  if (stLocked || !S.connected && !DEMO) return;
  if (what === "bank") { HR_ST.bank = (hrStBank() + n + HR_ST_BANKS) % HR_ST_BANKS; stRender(); return; }
  if (what === "scenes") { HR_ST.page++; const ks = S.snaps.filter(Boolean).length; if (3 * HR_ST.page >= ks) HR_ST.page = 0; stRender(); return; }
  Log.act("stage_tile", { what, n });
  if (what === "scene") { if (S.snaps[n]) await goSnap(n); }
  else if (what === "preset") { if (plist.some(p => p[0] === n)) { HR_ST.bank = null; await loadPreset(n); } else toast(`Preset ${Math.floor(n / PRESETS_PER_BANK) + 1}${SLOT(n)} is empty.`, "err"); }
  else if (what === "pair" && hrPairs.set) await stDo(hrPairs.set[n]);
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
  hrStEqShow();
  if (on) { const s = $("hrStEq0"); if (s) s.focus(); } else $("hrStEqBtn").focus();
}

/* Once the page has made its own stage view: HyperRig's rows, buttons and Quick EQ in it, and its drawing after the page's. */
window.addEventListener("load", () => {
  "use strict";
  const st = document.getElementById("stage");
  if (!st || typeof stRender !== "function") return;
  // the rows: above and below, between the header and the chips of the chain
  const rows = document.createElement("div"), top = document.createElement("div"), bank = document.createElement("div");
  rows.className = "hrstrows"; top.id = "hrStTop"; top.className = "hrstrow"; bank.id = "hrStBank"; bank.className = "hrstrow hrstbankrow";
  top.hidden = true;
  const fs = document.getElementById("stFs");
  fs.before(rows);
  rows.append(top, fs, bank);
  fs.classList.add("hrstrow");
  // the near view and Quick EQ, beside the page's buttons
  const tuner = document.getElementById("stTuner");
  tuner.insertAdjacentHTML("beforebegin",
    '<button class="stbtn hrnearbtn" id="hrStNear" type="button" aria-pressed="false" title="The double press and the hold of each switch"><span class="tx">Far view</span></button>' +
    '<button class="stbtn" id="hrStEqBtn" type="button" aria-label="Quick EQ"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4v16M12 4v16M19 4v16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><rect x="3" y="13" width="4" height="3" fill="currentColor"/><rect x="10" y="7" width="4" height="3" fill="currentColor"/><rect x="17" y="11" width="4" height="3" fill="currentColor"/></svg><span class="tx">Quick EQ</span></button>');
  const bands = (typeof GEQ_HZ !== "undefined" ? GEQ_HZ : ["100", "400", "1.2k", "3.2k", "7k"]).map((hz, b) =>
    `<label class="hrsteqb"><output id="hrStEqV${b}">0 dB</output><input type="range" id="hrStEq${b}" min="-12" max="12" step="1" value="0" aria-label="${hz} Hz, dB"><span>${hz} Hz</span></label>`).join("");
  st.insertAdjacentHTML("beforeend",
    `<div class="hrsteq" id="hrStEq" role="dialog" aria-label="Quick EQ" hidden><div class="hrsteqh"><b>Quick EQ</b><span class="hrsteqn" id="hrStEqNote" role="status"></span>` +
    `<span class="grow"></span><button type="button" class="stbtn" id="hrStEqFlat">Flat</button><button type="button" class="stbtn" id="hrStEqSave">Save to pedal</button>` +
    `<button type="button" class="stbtn ico" id="hrStEqX" aria-label="Close Quick EQ"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button></div>` +
    `<p class="hrsteqoff" id="hrStEqOff" hidden>The global EQ is off in Settings. <button type="button" class="stbtn" id="hrStEqOn">Turn it on</button></p>` +
    `<div class="hrsteqbands">${bands}</div><label class="hrsthpf"><span>High-pass</span><input type="range" id="hrStHpf" min="0" max="${HR_ST_HPF.length - 1}" step="1" aria-label="Input high-pass"><output id="hrStHpfV">55 Hz</output></label></div>`);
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
  for (let b = 0; b < 5; b++) {
    const s = $("hrStEq" + b), slot = {};
    s.oninput = () => { HR_ST.eqWait[b] = true; $("hrStEqV" + b).textContent = `${+s.value > 0 ? "+" : ""}${s.value} dB`; hrStSoon(slot, async () => { await hrStEqBand(b, +s.value); HR_ST.eqWait[b] = false; }); };
  }
  const hp = $("hrStHpf"), hslot = {};
  hp.oninput = () => { HR_ST.hpfWait = true; $("hrStHpfV").textContent = (v => v ? v + " Hz" : "Off")(HR_ST_HPF[+hp.value]); hrStSoon(hslot, async () => { await hrStHpfSet(HR_ST_HPF[+hp.value]); HR_ST.hpfWait = false; }); };
  // Escape closes Quick EQ before the stage view
  document.addEventListener("keydown", e => { if (e.key === "Escape" && HR_ST.eq && stOpen) { e.preventDefault(); e.stopImmediatePropagation(); hrStEqOpen(false); } }, true);
  window.addEventListener("resize", () => { if (stOpen) requestAnimationFrame(hrStFit); });
  const page = stRender, close = stageClose;
  // eslint-disable-next-line no-global-assign
  stRender = function () { const r = page.apply(this, arguments); hrStageRender(); return r; };
  // eslint-disable-next-line no-global-assign
  stageClose = function () { HR_ST.eq = false; HR_ST.bank = null; hrStEqShow(); return close.apply(this, arguments); };
});
