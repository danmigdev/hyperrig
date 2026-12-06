/* HyperRig for TANK-MINI, product builds: two switches together in Custom (firmware: mini/product/pairs.c and actions.c; kept in HyperRig's own
 * record, own.c). In Footswitches, when the switches have actions of their own (Custom, neither Stomp nor Scenes), A+B and B+C each have a
 * tap and a hold, chosen as a switch's are. With none chosen the pairs do nothing, as before, and no press waits for its neighbour. Stomp and
 * Scenes keep their own pairs. Changes apply at once; Save to pedal keeps them, with the other settings of the footswitches. */
const HR_PAIR_ACTS = [["None", 0], ["Scene…", 1], ["Preset…", 2], ["Next preset", 3], ["Previous preset", 4], ["Next scene", 5], ["Previous scene", 6],
  ["Tap tempo", 7], ["Toggle block…", 8], ["Tuner", 9], ["Toggle amp", 10], ["Next guitar", 25]];
/* The bank steps are the pairs' alone (firmware: actions.c, the kinds 22 and 23): the same place in the next bank, or in the one before, and
 * nothing when no preset is there. The stage view's own tiles choose from HR_PAIR_ACTS and have no bank step: the stage view has its bank. */
const HR_PAIR_BANKS = [["Next bank", 22], ["Previous bank", 23]];
const HR_PAIR_CHOICES = [...HR_PAIR_ACTS.slice(0, 5), ...HR_PAIR_BANKS, ...HR_PAIR_ACTS.slice(5)];
const HR_PAIR_NAMES = ["A+B", "B+C"], HR_PAIR_GESTURES = ["Tap", "Held one second"];
const hrPairs = { set: null, asked: false, busy: false };

/* What the pedal says of the pairs: A+B tap, A+B hold, B+C tap, B+C hold, each [kind, a, b]. null when it does not say them. */
function hrPairsParse(lines) {
  const m = Array.isArray(lines) && lines.length === 1 && /^PAIRS ([0-9a-f]{24})$/.exec(lines[0]);
  if (!m) return null;
  const b = m[1].match(/../g).map(x => parseInt(x, 16));
  return [0, 1, 2, 3].map(k => b.slice(3 * k, 3 * k + 3));
}
const hrPairsHex = set => set.flat().map(v => v.toString(16).padStart(2, "0")).join("");
async function hrPairsSay(word) {
  const set = hrPairsParse(await Pedal.cmd("PAIRS" + (word ? " " + word : ""), "PAIRS", 2000));
  if (set) hrPairs.set = set;
  if (word && (!set || word !== "=" + hrPairsHex(set))) toast("The pedal did not take this pair.", "err");
  return set;
}
/* The pairs as a line, for a backup of the pedal's settings. */
const hrPairsLines = () => hrPairs.set ? ["PAIRS =" + hrPairsHex(hrPairs.set)] : [];

/* Custom: the switches have actions, and they are not the editor's Stomp (a block on every tap) or Scenes (scene 1, 2, 3 on the taps). */
function hrPairsCustom() {
  if (typeof fsLay === "undefined" || typeof fsTab === "undefined" || !fsTab || fsLay === 0) return false;
  const taps = [0, 1, 2].map(f => fsTab[f] && fsTab[f][0] || [0, 0, 0]);
  return !taps.every((x, f) => x[0] === 1 && x[1] === f) && !taps.every(x => x[0] === 8);
}

async function hrPairsLoad() {
  if (hrPairs.asked || !S.connected || typeof hrOther !== "undefined" && hrOther.kind) return;
  hrPairs.asked = true;
  try { await hrPairsSay(""); } catch (e) { hrPairs.asked = false; }
  hrPairsRender();
}

async function hrPairsSet(k, action) {
  if (!hrPairs.set || hrPairs.busy || !S.connected) return;
  const set = hrPairs.set.map((x, i) => i === k ? action : x);
  hrPairs.busy = true;
  try { await hrPairsSay("=" + hrPairsHex(set)); } catch (e) { toast("The pedal did not take this pair.", "err"); }
  hrPairs.busy = false;
  hrPairsRender();
}

/* A pair's action in words, for the summary. */
function hrPairName(x) {
  const [t, a, b] = x || [0, 0, 0];
  if (t === 1) return `Scene ${a + 1}`;
  if (t === 2) return `Preset ${Math.floor(a / PRESETS_PER_BANK) + 1}${SLOT(a)}` + (b < 8 ? `, scene ${b + 1}` : "");
  if (t === 8) return typeof fsBlockLabel === "function" ? fsBlockLabel([8, a, b]) : "Toggle block";
  return (HR_PAIR_CHOICES.find(z => z[1] === t) || ["None"])[0];
}

/* The section under the switches' columns. */
function hrPairsRender() {
  const cols = typeof $ === "function" && $("fsCols");
  if (!cols) return;
  const old = document.getElementById("hrPairs");
  if (old) old.remove();
  if (!hrPairsCustom()) {
    // Custom chosen, with taps that are still those of Scenes or of Stomp: the pedal then does with A+B and B+C what that choice
    // does. Said where the pairs will be, so that the part is not looked for in vain.
    if (typeof hrSetup === "function" && hrSetup() === "kept" && typeof fsLay !== "undefined" && fsLay !== 0 && fsTab) {
      const box = document.createElement("section"), h = document.createElement("h3"), note = document.createElement("p");
      box.id = "hrPairs"; box.className = "hrpairs"; box.setAttribute("aria-labelledby", "hrPairsT");
      h.id = "hrPairsT"; h.textContent = "Two switches together";
      note.className = "hrpairsn";
      note.textContent = "The short presses above are still those of " + ([0, 1, 2].every(f => fsTab[f] && fsTab[f][0][0] === 8) ? "Stomp" : "Scenes") +
        ", so A+B and B+C do what that choice does. Change one short press to something else, and what A+B and B+C do can be chosen here.";
      box.append(h, note); cols.appendChild(box);
    }
    return;
  }
  if (!hrPairs.set) { void hrPairsLoad(); return; }
  const box = document.createElement("section");
  box.id = "hrPairs";
  box.className = "hrpairs";
  box.setAttribute("aria-labelledby", "hrPairsT");
  const h = document.createElement("h3");
  h.id = "hrPairsT";
  h.textContent = "Two switches together";
  const note = document.createElement("p");
  note.className = "hrpairsn";
  note.textContent = "Pressed together, A+B and B+C do what you choose here. With a pair chosen, a switch alone waits 45 ms for its neighbour.";
  box.append(h, note);
  for (let p = 0; p < 2; p++) for (let g = 0; g < 2; g++) {
    const k = 2 * p + g, x = hrPairs.set[k], row = document.createElement("div");
    row.className = "hrpair";
    const label = document.createElement("span");
    label.className = "hrpairl";
    label.textContent = `${HR_PAIR_NAMES[p]} · ${HR_PAIR_GESTURES[g]}`;
    const what = document.createElement("select");
    what.id = `hrPair${k}`;
    what.setAttribute("aria-label", `${HR_PAIR_NAMES[p]}, ${HR_PAIR_GESTURES[g].toLowerCase()}`);
    for (const [lab, v] of HR_PAIR_CHOICES) { const o = document.createElement("option"); o.value = v; o.textContent = lab; what.appendChild(o); }
    what.value = String(x[0]);
    what.onchange = () => { const t = +what.value; void hrPairsSet(k, t === 2 ? [2, 0, 255] : t === 8 ? [8, 0, 0] : [t, 0, 255]); };
    row.append(label, what);
    const pick = (opts, value, i, aria) => {
      const s = document.createElement("select");
      s.id = `hrPair${k}x${i}`;
      s.setAttribute("aria-label", `${HR_PAIR_NAMES[p]}, ${HR_PAIR_GESTURES[g].toLowerCase()}: ${aria}`);
      for (const [lab, v] of opts) { const o = document.createElement("option"); o.value = v; o.textContent = lab; s.appendChild(o); }
      s.value = String(value);
      s.onchange = () => { const y = x.slice(); y[i] = +s.value; void hrPairsSet(k, y); };
      row.appendChild(s);
    };
    if (x[0] === 1) pick([...Array(8).keys()].map(n => [`Scene ${n + 1}`, n]), x[1], 1, "scene");
    if (x[0] === 2) {
      pick([...Array(PRESET_N).keys()].map(n => { const q = plist.find(z => z[0] === n); return [`${Math.floor(n / PRESETS_PER_BANK) + 1}${SLOT(n)} ${q ? q[1] : "(empty)"}`, n]; }), x[1], 1, "preset");
      pick([["no scene", 255], ...[...Array(8).keys()].map(n => [`then scene ${n + 1}`, n])], x[2], 2, "scene");
    }
    if (x[0] === 8 && typeof fsBlks === "function") {
      const blks = fsBlks(), cur = fsBlock([8, x[1], x[2]]), s = document.createElement("select");
      s.id = `hrPair${k}x1`;
      s.setAttribute("aria-label", `${HR_PAIR_NAMES[p]}, ${HR_PAIR_GESTURES[g].toLowerCase()}: block`);
      if (!cur) { const o = document.createElement("option"); o.value = "-"; o.textContent = blks.length ? fsBlockGone([8, x[1], x[2]]) : "No blocks in the chain"; s.appendChild(o); }
      for (const q of blks) { const o = document.createElement("option"); o.value = q.id; o.textContent = fsBlockName(q); s.appendChild(o); }
      s.value = cur ? String(cur.id) : "-";
      s.onchange = () => { const q = blks.find(z => String(z.id) === s.value), id = q && fsIdent(q); if (id) void hrPairsSet(k, [8, id[0], id[1]]); };
      row.appendChild(s);
    }
    box.appendChild(row);
  }
  cols.appendChild(box);
}

/* After the switches' columns are drawn, the pairs under them: the page's own function is wrapped once the page has defined it. */
window.addEventListener("load", () => {
  if (typeof fsActRender !== "function") return;
  const hrFsActRender = fsActRender;
  // eslint-disable-next-line no-global-assign
  fsActRender = function () { const r = hrFsActRender.apply(this, arguments); hrPairsRender(); return r; };
});

/* Read again after the pedal was away. */
(() => {
  let was = false;
  setInterval(() => {
    const on = !!S.connected;
    if (on === was) return;
    was = on;
    if (!on) { hrPairs.set = null; hrPairs.asked = false; }
  }, 500);
})();
