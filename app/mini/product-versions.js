/* HyperRig for TANK-MINI, product builds: copies of the presets on this computer, and their earlier versions (firmware: mini/product/records.c, PREC).
 * A preset's record is read whole, as the pedal stores it (its scenes and names with it); nothing is loaded and nothing is heard. When the pedal comes
 * over the cable, each of the thirty that changed since its last copy is copied, one after another while the editor is idle; after each save, that
 * preset. The last five versions of each are kept here, in the program's storage. Settings, "Earlier versions..." puts one back into its slot, or into a
 * free one. */
const HR_VERSIONS = { key: "hrPresetVersions.v1", most: 5, slots: 30 };
const hrCopies = { queue: [], busy: false, done: false, was: false };

function hrVersionsAll() {
  try { return JSON.parse(localStorage.getItem(HR_VERSIONS.key) || "{}") || {}; } catch (e) { return {}; }
}
function hrVersionsKeep(all) {
  try { localStorage.setItem(HR_VERSIONS.key, JSON.stringify(all)); return true; } catch (e) { return false; }
}
const hrVersionsOf = n => (hrVersionsAll()[n] || []);
const hrRecordName = hex => { let s = ""; for (let k = 16; k < 40; k++) { const c = parseInt(hex.slice(2 * k, 2 * k + 2), 16); if (!c) break; s += c >= 32 && c < 127 ? String.fromCharCode(c) : "?"; } return s; };

/* The head of preset n: its length and checksum; null when the pedal does not say. */
async function hrRecordHead(n) {
  const lines = await Pedal.cmd(`PREC ${n} head`, `PREC ${n} `, 2000), m = Array.isArray(lines) && lines.map(l => /^PREC (\d+) (\d+) ([0-9a-f]{8})$/.exec(l)).find(Boolean);
  return m && +m[1] === n ? { len: +m[2], sum: m[3] } : null;
}
/* The whole record of preset n, as hex; "" for none, null when the pedal does not say. */
async function hrRecordRead(n) {
  const lines = await Pedal.cmd(`PREC ${n}`, "PREC end", 6000);
  if (!Array.isArray(lines) || lines[lines.length - 1] !== "PREC end") return null;
  const head = lines.map(l => /^PREC (\d+) (\d+) ([0-9a-f]{8})$/.exec(l)).find(Boolean);
  if (!head || +head[1] !== n) return null;
  const hex = lines.map(l => (/^PREC \d+ \+([0-9a-f]*)$/.exec(l) || [])[1] || "").join("");
  return { len: +head[2], sum: head[3], hex: +head[2] ? hex : "" };
}
/* A record written whole into preset n: true when the pedal took it. */
async function hrRecordWrite(n, v) {
  const begun = await Pedal.cmd(`PREC ${n} begin ${v.len} ${v.sum}`, `PREC ${n} `, 2000);
  if (!Array.isArray(begun) || !begun.includes(`PREC ${n} begin`)) return false;
  for (let k = 0; k < v.hex.length; k += 128) {
    const r = await Pedal.cmd(`PREC ${n} +${v.hex.slice(k, k + 128)}`, `PREC ${n} `, 2000);
    if (!Array.isArray(r) || !r.some(l => /^PREC \d+ \d+$/.test(l))) return false;
  }
  const end = await Pedal.cmd(`PREC ${n} end`, `PREC ${n} `, 6000);
  return Array.isArray(end) && end.includes(`PREC ${n} ok`);
}

/* Preset n copied here when it differs from its last copy. */
async function hrVersionsCopy(n) {
  const head = await hrRecordHead(n);
  if (!head || !head.len) return;
  const list = hrVersionsOf(n);
  if (list.length && list[0].sum === head.sum && list[0].len === head.len) return;
  const r = await hrRecordRead(n);
  if (!r || !r.len || r.sum !== head.sum) return;
  const all = hrVersionsAll();
  all[n] = [{ t: Date.now(), len: r.len, sum: r.sum, name: hrRecordName(r.hex), hex: r.hex }, ...(all[n] || []).filter(x => x.sum !== r.sum)].slice(0, HR_VERSIONS.most);
  hrVersionsKeep(all);
}

const hrVersionsIdle = () => S.connected && !hrOther.kind && !Pedal.busy && !(typeof txn !== "undefined" && txn) && !(typeof refreshing !== "undefined" && refreshing)
  && !(typeof pioBusy !== "undefined" && pioBusy) && !(typeof hrTry !== "undefined" && hrTry.on);
const hrVersionsCable = () => typeof SerialTransport !== "undefined" && Pedal.tr === SerialTransport;

async function hrVersionsRun() {
  if (hrCopies.busy) return;
  hrCopies.busy = true;
  try {
    while (hrCopies.queue.length && S.connected) {
      if (!hrVersionsIdle()) { await new Promise(r => setTimeout(r, 400)); continue; }
      const n = hrCopies.queue.shift();
      try { await hrVersionsCopy(n); } catch (e) { /* the next time */ }
      await new Promise(r => setTimeout(r, 150));
    }
  } finally { hrCopies.busy = false; }
}
function hrVersionsAsk(...slots) {
  for (const n of slots) if (n >= 0 && n < HR_VERSIONS.slots && !hrCopies.queue.includes(n)) hrCopies.queue.push(n);
  void hrVersionsRun();
}

async function hrVersionsShow() {
  const mk = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
  const all = hrVersionsAll(), slots = Object.keys(all).map(Number).filter(n => all[n] && all[n].length).sort((a, b) => a - b);
  if (!slots.length) { toast("No copies yet: they are made while the pedal is connected by the cable.", "info"); return; }
  let pick = null;
  const made = await uiForm({
    title: "Earlier versions", okLabel: "Put back",
    body: "Copies of your presets kept on this computer, as the pedal stored them. Choose one to put back, into its slot or into a free one.",
    build: box => {
      const slot = mk("select"), which = mk("select"), where = mk("select");
      slot.setAttribute("aria-label", "Preset"); which.setAttribute("aria-label", "Version"); where.setAttribute("aria-label", "Into");
      for (const n of slots) { const o = mk("option", "", `${slotTxt(n)} ${all[n][0].name}`); o.value = String(n); slot.append(o); }
      const fill = () => {
        const n = +slot.value, free = [...Array(HR_VERSIONS.slots).keys()].filter(k => !plist.some(p => p[0] === k));
        which.replaceChildren(...all[n].map((v, i) => { const o = mk("option", "", `${new Date(v.t).toLocaleString()} · ${v.name}${i === 0 ? " (the newest copy)" : ""}`); o.value = String(i); return o; }));
        where.replaceChildren(...[[n, `Into ${slotTxt(n)}, in place of what is there`], ...free.map(k => [k, `Into ${slotTxt(k)}, which is free`])].map(([k, t]) => { const o = mk("option", "", t); o.value = String(k); return o; }));
      };
      slot.onchange = fill; fill();
      for (const [label, e] of [["Preset", slot], ["Version", which], ["Into", where]]) { const l = mk("label", "mdlg-fld"); l.append(mk("span", "", label), e); box.append(l); }
      pick = () => ({ n: +slot.value, v: all[+slot.value][+which.value], to: +where.value });
      return { first: slot };
    },
    submit: async () => pick(),
  });
  if (!made) return;
  if (made.to === curPreset && typeof edCount === "function" && edCount() && !await uiConfirm({ title: "Put it back?", okLabel: "Put back", danger: true,
    body: `${slotTxt(made.to)} has changes that are not saved: they are lost.` })) return;
  hrVersionsAsk(made.to);                                // what is there now is kept as a version first
  while (hrCopies.busy || hrCopies.queue.length) await new Promise(r => setTimeout(r, 200));
  Log.act("version_back", { from: made.n, to: made.to });
  const ok = await hrRecordWrite(made.to, made.v).catch(() => false);
  if (!ok) { toast("The pedal did not take this version.", "err"); return; }
  if (typeof loadPresets === "function") await loadPresets();
  if (made.to === curPreset && typeof loadPreset === "function") await loadPreset(made.to);
  toast(`${slotTxt(made.to)} is "${made.v.name}" again.`, "ok", { title: "Put back" });
}

(function () {
  "use strict";
  // Each save copies its preset: PSAVE and PNAME of a slot, and what writes the preset that plays (SNAPSAVE, the save of a preset with scenes; SNAPNAME,
  // PCOLOR). A copy is made only when the stored preset changed (hrVersionsCopy). A deleted or another preset changes nothing here.
  window.addEventListener("load", () => {
    if (typeof Pedal === "undefined" || typeof Pedal.cmd !== "function") return;
    const send = Pedal.cmd.bind(Pedal), WRITES = /^(PSAVE|PNAME|SNAPSAVE|SNAPNAME|PCOLOR) /;
    Pedal.cmd = function (line, until, timeout) {
      const p = send(line, until, timeout), text = String(line), w = WRITES.exec(text);
      if (w) p.then(r => {
        const said = Array.isArray(r) && r.find(l => l.startsWith(w[1] + " ok"));
        if (!said) return;
        const slot = /^(?:PSAVE|PNAME) (\d+)\b/.exec(text) || / preset=(\d+)/.exec(said), n = slot ? +slot[1] : typeof curPreset === "number" ? curPreset : -1;
        if (n >= 0) setTimeout(() => hrVersionsAsk(n), 500);
      }, () => {});
      return p;
    };
  });
  const drawer = document.getElementById("settings");
  if (drawer) {
    const section = document.createElement("section");
    section.id = "hrCopies";
    section.innerHTML = '<h3>Copies of your presets</h3><p class="hrmsay" id="hrVersionsSay"></p><div class="row wrap"><button type="button" class="btn mini" id="hrVersionsGo">Earlier versions…</button></div>';
    const help = [...drawer.querySelectorAll(".dbox > section")].find(s => /^Help/.test((s.querySelector("h3") || {}).textContent || ""));
    if (help) help.before(section); else (drawer.querySelector(".dbox") || drawer).append(section);
    section.querySelector("#hrVersionsGo").onclick = () => void hrVersionsShow();
    new MutationObserver(() => {
      if (!drawer.classList.contains("on")) return;
      const all = hrVersionsAll(), n = Object.values(all).filter(x => x && x.length).length;
      section.querySelector("#hrVersionsSay").textContent = n ? `${n} presets have copies on this computer, up to ${HR_VERSIONS.most} versions each.` : "No copies yet: they are made while the pedal is connected by the cable.";
    }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
  }
  // When the pedal comes over the cable: the presets that changed since their last copy, once a connection.
  setInterval(() => {
    const on = !!S.connected;
    if (on !== hrCopies.was) { hrCopies.was = on; hrCopies.done = false; if (!on) hrCopies.queue = []; }
    if (on && !hrCopies.done && hrVersionsCable() && Array.isArray(plist) && plist.length && hrVersionsIdle()) {
      hrCopies.done = true;
      setTimeout(() => hrVersionsAsk(...plist.map(p => p[0]).filter(n => n < HR_VERSIONS.slots)), 3000);
    }
  }, 1000);
})();
