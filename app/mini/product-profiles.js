/* HyperRig for TANK-MINI, product builds: guitar profiles, in a window of their own (firmware: mini/product/profiles.c, console GTR). Four profiles and the
 * one in use, or none: the pedal as it was. A profile is the input as one guitar needs it, for every preset: an offset, a low cut, an input gate.
 * Measure listens to the guitar with CALIB, as the calibration of a capture does, and keeps how loud its loudest chords come in; the offsets
 * then bring each guitar to the first one, the guitar the presets were made with. Changes apply at once, and Save to pedal keeps them (the
 * section 'G' of HyperRig's own record), as with every setting of the pedal. The low cut and the gate take room for blocks: the pedal counts
 * them as it counts the global EQ, and a change that does not fit is not sent, as for the EQ. A firmware without GTR does not answer it, and
 * then the button and the window are not shown. */
const HR_GTR = { is: null, busy: false, measuring: -1, shown: false };
const HR_GTR_CUTS = [0, 40, 60, 80, 100, 150, 200, 300, 400];
const HR_GTR_GATES = [0, -80, -70, -60, -50, -40, -30];
const HR_GTR_NONE = -32768;
/* The ticks a block that the pedal counts for the profile in use (mini/product/profiles.c, hyperrig_profile_cost). */
const hrGtrCost = is => !is || is.active < 0 ? 0 : 16 + (is.profiles[is.active].cut ? 900 : 0) + (is.profiles[is.active].gate ? 650 : 0);

/* The answer GTR <in use> <66 bytes>: {active, profiles: [{name, offset (dB), cut (Hz), gate (dB), level (dB or null)}]}, or null. */
function hrGtrParse(lines) {
  const m = Array.isArray(lines) && lines.length >= 1 && /^GTR (-1|[0-3]) ((?:[0-9a-f]{2}){66})$/.exec(lines[0]);
  if (!m) return null;
  const b = m[2].match(/../g).map(x => parseInt(x, 16)), signed = v => v << 24 >> 24, profiles = [];
  for (let k = 0; k < 4; k++) {
    const q = b.slice(2 + 16 * k, 18 + 16 * k), end = q.indexOf(0), level = (q[14] | q[15] << 8) << 16 >> 16;
    profiles.push({ name: String.fromCharCode(...q.slice(0, end >= 0 && end < 10 ? end : 10)), offset: signed(q[10]) / 2, cut: q[11] * 5,
      gate: signed(q[12]), level: level === HR_GTR_NONE ? null : level / 10 });
  }
  return { active: +m[1], profiles };
}
function hrGtrHex(is) {
  const b = [1, is.active & 255];
  for (const p of is.profiles) {
    const name = [...p.name].map(c => c.charCodeAt(0)).filter(c => c >= 0x20 && c <= 0x7e).slice(0, 10), level = p.level == null ? HR_GTR_NONE : Math.round(p.level * 10);
    b.push(...name, ...Array(10 - name.length).fill(0), Math.round(p.offset * 2) & 255, Math.round(p.cut / 5), p.gate & 255, 0, level & 255, level >> 8 & 255);
  }
  return b.map(v => v.toString(16).padStart(2, "0")).join("");
}
async function hrGtrSay(word, want) {
  const was = HR_GTR.is, more = want && was ? hrGtrCost(want) - hrGtrCost(was) : 0;
  if (more > 0 && !DEMO && S.cpu && S.cpu[1] && S.cpu[0] + more > S.cpu[1]) {
    toast("This preset leaves no room for the low cut and the gate of this guitar. Switch a block off first, or take them away from the guitar.", "err", { title: "No room for the guitar's profile" });
    hrGtrShow();
    return null;
  }
  const is = hrGtrParse(await Pedal.cmd("GTR" + (word ? " " + word : ""), "GTR", 2000));
  if (is) HR_GTR.is = is;
  if (is && was && S.cpu) S.cpu = [S.cpu[0] + hrGtrCost(is) - hrGtrCost(was), S.cpu[1]];      // until the pedal says it
  if (word && (!is || word[0] === "=" && word !== "=" + hrGtrHex(is))) toast("The pedal did not take this change of the guitar profiles.", "err");
  hrGtrShow();
  return is;
}
const hrGtrSet = is => hrGtrSay("=" + hrGtrHex(is), is);
/* The profiles as a line, to put them back when they are not to be saved. */
const hrGtrLines = () => HR_GTR.is ? ["GTR =" + hrGtrHex(HR_GTR.is)] : [];

/* The guitar in use, for the stage view: its name ("" for none), and whether any profile has a name; null before the pedal said. */
function hrGtrInUse() {
  const is = HR_GTR.is;
  if (!is) return null;
  return { name: is.active >= 0 ? is.profiles[is.active].name : "", any: is.profiles.some(p => p.name) };
}

/* The next guitar that has a name, after the one in use, as a pair or MIDI does it on the pedal (actions.c, 25): from a tile of the stage view. */
async function hrGtrNext() {
  const is = HR_GTR.is || await hrGtrSay("");
  if (!is) return;
  const n = [1, 2, 3, 4].map(k => (is.active + k + 4) % 4).find(k => is.profiles[k].name);
  if (n === undefined) { toast("No guitar has a name yet: give one in Guitars, beside Footswitches.", "err"); return; }
  if (n !== is.active) await hrGtrSay(String(n), { ...is, active: n });
}

/* The offsets from the levels: each guitar to the first one, half dB at a time, within what the pedal takes. */
function hrGtrOffsets(is) {
  const ref = is.profiles[0].level;
  if (ref == null) return is;
  const profiles = is.profiles.map((p, k) => k === 0 ? { ...p, offset: 0 } :
    p.level == null ? p : { ...p, offset: Math.max(-12, Math.min(20, Math.round((ref - p.level) * 2) / 2)) });
  return { ...is, profiles };
}

/* Ten seconds of CALIB: the loudest that came in. CALIB needs a preset with an amp capture. */
async function hrGtrMeasure(k) {
  if (!HR_GTR.is || HR_GTR.busy || !S.connected) return;
  HR_GTR.busy = true; HR_GTR.measuring = k; hrGtrShow();
  let loudest = null;
  try {
    const first = reply(await Pedal.cmd("CALIB start", "CALIB", 2000), "CALIB");
    if (!/^CALIB running=1/.test(first)) {
      toast(/not running/.test(first) ? "Choose a preset with an amp capture first: the pedal listens through it." : "The pedal could not listen now. Try again.", "err", { title: "Measure the guitar" });
      return;
    }
    for (let t = 0; t < 10; t++) {
      await new Promise(r => setTimeout(r, 1000));
      const m = /hold=(-?\d+\.\d)/.exec(reply(await Pedal.cmd("CALIB status", "CALIB", 2000), "CALIB"));
      if (m && +m[1] > -60) loudest = Math.max(loudest ?? -99, +m[1]);
    }
  } finally {
    await Pedal.cmd("CALIB stop", "CALIB", 2000).catch(() => null);
    HR_GTR.busy = false; HR_GTR.measuring = -1;
  }
  if (loudest == null) { toast("No sound was heard. Check the cable and the guitar's volume, then try again.", "warn", { title: "Measure the guitar" }); hrGtrShow(); return; }
  const is = { ...HR_GTR.is, profiles: HR_GTR.is.profiles.map((p, i) => i === k ? { ...p, level: loudest } : p) };
  await hrGtrSet(hrGtrOffsets(is));
}

/* The Guitars window, opened from the main screen: GUITAR in the row of Tuner and Footswitches, with the name of the one in use. The four
 * guitars as cards (a name, the offset, a low cut, an input gate, Measure), and which one is in use, or none, a tap away. Changes apply at
 * once; Save to pedal keeps them, and closing with changes that are not saved asks, as Footswitches does (the global settings' own). */
function hrGtrShow() {
  const is = HR_GTR.is, btn = document.getElementById("hrGtrBtn"), box = document.getElementById("hrGtrm");
  if (btn) {
    btn.hidden = !is;
    const name = is && is.active >= 0 ? is.profiles[is.active].name || `Guitar ${is.active + 1}` : "";
    btn.querySelector(".hrgtrbtn-n").textContent = name;
    btn.classList.toggle("on", !!name);
    btn.title = name ? `Guitar in use: ${name}. Open Guitars` : "Guitars: none in use. Open Guitars";
  }
  if (!box || !is) return;
  const on = !!S.connected && !HR_GTR.busy;
  for (const e of box.querySelectorAll(".hrgtrcards button, .hrgtrcards select, .hrgtrcards input, .hrgtruse button")) e.disabled = !on;
  box.querySelectorAll(".hrgtruse button").forEach(b => {
    const k = +b.dataset.k, mine = k === is.active;
    b.textContent = k < 0 ? "None" : is.profiles[k].name || `Guitar ${k + 1}`;
    b.classList.toggle("on", mine);
    b.setAttribute("aria-checked", String(mine));
  });
  is.profiles.forEach((p, k) => {
    const card = box.querySelector(`[data-hrgtr="${k}"]`), name = card.querySelector("input");
    if (document.activeElement !== name) name.value = p.name;
    card.classList.toggle("on", k === is.active);
    card.querySelector(".hrgtrin").hidden = k !== is.active;
    card.querySelector(".hrgtroffv").textContent = (p.offset > 0 ? "+" : "") + p.offset.toFixed(1) + " dB";
    card.querySelector(".hrgtrcut").value = String(p.cut);
    card.querySelector(".hrgtrgate").value = String(p.gate);
    card.querySelector(".hrgtrlvl").textContent = HR_GTR.measuring === k ? "Listening: play your loudest chords" : p.level == null ? "Not measured" : `Loudest ${p.level.toFixed(1)} dB`;
  });
}

(function () {
  "use strict";
  const before = document.getElementById("fswBtn");
  if (!before) return;
  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "tunerBtn hrgtrbtn"; btn.id = "hrGtrBtn"; btn.hidden = true;
  btn.innerHTML = '<span class="hrgtrbtn-k">Guitar</span><span class="hrgtrbtn-n"></span>';
  before.before(btn);

  const options = (list, text) => list.map(v => `<option value="${v}">${text(v)}</option>`).join("");
  const box = document.createElement("div");
  box.className = "modal"; box.id = "hrGtrm"; box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-labelledby", "hrGtrT");
  box.innerHTML = '<div class="box hrgtrbox">' +
    '<div class="hrgtrhead"><div><h2 id="hrGtrT">Guitars</h2><div class="sub">The input as each guitar needs it, for every preset. Measure the guitar your ' +
    'presets were made with first: the others are brought to it.</div></div><span class="grow"></span>' +
    '<button type="button" class="btn ico" id="hrGtrX2" title="Close (Esc)" aria-label="Close">&#x2715;</button></div>' +
    '<div class="hrgtrlbl">In use</div><div class="hrgtruse" role="radiogroup" aria-label="Guitar in use">' +
    [-1, 0, 1, 2, 3].map(k => `<button type="button" role="radio" data-k="${k}"></button>`).join("") + '</div>' +
    '<div class="hrgtrcards">' + [0, 1, 2, 3].map(k => `<div class="hrgtrcard" data-hrgtr="${k}">` +
      `<div class="hrgtrtop"><input type="text" maxlength="10" placeholder="Guitar ${k + 1}" aria-label="Name of guitar ${k + 1}"><span class="hrgtrin" hidden>In use</span></div>` +
      `<div class="hrgtroff"><span class="hrgtroffv"></span><span class="hrgtrsmall">Input offset</span></div>` +
      `<label class="hrgtrf"><span class="hrgtrsmall">Low cut</span><select class="hrgtrcut" aria-label="Low cut of guitar ${k + 1}">${options(HR_GTR_CUTS, v => v ? `${v} Hz` : "Off")}</select></label>` +
      `<label class="hrgtrf"><span class="hrgtrsmall">Input gate</span><select class="hrgtrgate" aria-label="Input gate of guitar ${k + 1}">${options(HR_GTR_GATES, v => v ? `${v} dB` : "Off")}</select></label>` +
      `<div class="hrgtrmeas"><button type="button" class="btn">Measure</button><span class="hrgtrlvl hrsay" role="status"></span></div></div>`).join("") + '</div>' +
    '<div class="hrgtrfoot"><span class="hrsay">Changes apply now. <b>Save to pedal</b> keeps them.</span><span class="gdnote" role="status" hidden></span>' +
    '<span class="grow"></span><button type="button" class="btn" id="hrGtrX">Close</button><button type="button" class="btn primary" id="hrGtrSave">Save to pedal</button></div></div>';
  document.body.append(box);

  const change = (k, what) => { if (HR_GTR.is) void hrGtrSet({ ...HR_GTR.is, profiles: HR_GTR.is.profiles.map((p, i) => i === k ? { ...p, ...what } : p) }); };
  box.querySelectorAll(".hrgtruse button").forEach(b => {
    b.onclick = () => { const k = +b.dataset.k; if (HR_GTR.is && k !== HR_GTR.is.active) void hrGtrSay(String(k), { ...HR_GTR.is, active: k }); };
  });
  box.querySelectorAll("[data-hrgtr]").forEach(card => {
    const k = +card.dataset.hrgtr;
    card.querySelector("input").onchange = e => change(k, { name: e.target.value.replace(/[^\x20-\x7e]/g, "").slice(0, 10) });
    card.querySelector(".hrgtrcut").onchange = e => change(k, { cut: +e.target.value });
    card.querySelector(".hrgtrgate").onchange = e => change(k, { gate: +e.target.value });
    card.querySelector(".hrgtrmeas button").onclick = () => void hrGtrMeasure(k);
  });

  let reading = false;
  const read = async () => {
    if (reading || HR_GTR.busy || !S.connected || DEMO || typeof hrOther !== "undefined" && hrOther.kind || typeof pioBusy !== "undefined" && pioBusy) return;
    reading = true;
    try { await hrGtrSay(""); } catch (e) { /* the next time */ } finally { reading = false; }
  };
  const close = () => { box.classList.remove("on"); btn.focus(); };
  const ask = () => { if (HR_GTR.busy) return; if (typeof gdAskThen === "function") gdAskThen(close); else close(); };
  const open = async () => {
    if (!S.connected && !DEMO) return;
    if (typeof setClose === "function") setClose();
    box.classList.add("on");
    hrGtrShow();
    await read();
    box.querySelector(".hrgtruse button.on, .hrgtruse button")?.focus();
  };
  btn.onclick = () => void open();
  box.querySelector("#hrGtrX").onclick = ask;
  box.querySelector("#hrGtrX2").onclick = ask;
  box.querySelector("#hrGtrSave").onclick = async () => { if (!HR_GTR.busy && typeof gdSave === "function") await gdSave(); };
  box.addEventListener("click", e => { if (e.target === box) ask(); });
  addEventListener("keydown", e => { if (e.key === "Escape" && box.classList.contains("on") && !document.querySelector("dialog[open]")) { e.preventDefault(); ask(); } });
  // The guitar in use can change on the pedal (a pair of switches, MIDI): the name on the button follows, now and then.
  let last = 0;
  setInterval(() => {
    if (!S.connected) { if (HR_GTR.is) { HR_GTR.is = null; box.classList.remove("on"); hrGtrShow(); } return; }
    if (Date.now() - last < 20000 || document.hidden || (typeof Pedal !== "undefined" && Pedal.busy)) return;
    last = Date.now();
    void read();
  }, 1000);
})();

/* For 0.7.0's stage view, footswitch action and MIDI: the profile in use, by its number, or the next one that has a name. */
const hrGtrChoose = k => hrGtrSay(String(k));
