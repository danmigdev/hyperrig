/* HyperRig for TANK-MINI, product builds: HyperRig's own settings for every preset (firmware: mini/product/options.c, console HRSET; kept
 * in HyperRig's own record by Save to pedal, as the other settings are).
 * - pre-filter input trim on the pedal. The Pi service applies trim once before its virtual pedals;
 * - the input's low-pass (firmware: mini/product/lowpass.c), in the settings beside the high-pass: off, or 3 to 12 kHz;
 * - a preset at the press (firmware: mini/product/pairs.c), in Footswitches for the Presets layout.
 * A change applies at once. The page counts it among the unsaved settings (the builder adds HRSET
 * to those, and hrSetLines to what a discard puts back). */
const HR_SET = { is: null, busy: false };
const HR_LPF_STEPS = [0, ...Array.from({ length: 19 }, (_, i) => 3000 + 500 * i)];
const HR_LPF_TICKS = 760;                       // what the firmware counts for the low-pass while it is on (lowpass.c)
const HR_INPUT_TICKS = 1400;                    // hyperrig_input_cost, for nonzero trim
const HR_PRESS_SAYS = ["A preset comes when its switch is let go, because holding the switch for a second saves there.",
  "A preset comes as its switch is pressed, 45 ms later: press two switches within that time for the bank. Holding the switch of another preset no longer saves what plays into it: " +
  "hold the switch of the preset that plays or of an empty place, or use Save as."];

/* Older builds still answer without trim. Its presence enables the two peak readings. */
function hrSetParse(lines) {
  const m = Array.isArray(lines) && lines.length === 1 && /^HRSET press=([01]) lpf=(\d+)(?: trim=(0|-?[1-9]\d?))?$/.exec(lines[0]);
  if (!m || !HR_LPF_STEPS.includes(+m[2])) return null;
  const value = { press: +m[1], lpf: +m[2] };
  if (m[3] != null && !globalThis.hrPiPlace?.()) {
    if (+m[3] < -30 || +m[3] > 12) return null;
    value.trim = +m[3];
  }
  return value;
}
async function hrSetSay(word) {
  const is = hrSetParse(await Pedal.cmd("HRSET" + (word ? " " + word : ""), l => /^HRSET |^ERR/.test(l), 2000));
  if (is) HR_SET.is = is; else if (!word) HR_SET.is = null;
  hrSetShow();
  return is;
}
/* The settings as the lines that set them: for what is unsaved, and for a backup of the pedal's settings. */
function hrSetLines() {
  const value = HR_SET.is;
  if (!value) return [];
  const lines = ["HRSET press=" + value.press, "HRSET lpf=" + value.lpf];
  if (value.trim != null) lines.push("HRSET trim=" + value.trim);
  return lines;
}
const hrLpfText = hz => hz ? `${hz / 1000} kHz` : "Off";
/* Whether the low-pass still fits: the firmware counts its ticks in the room for blocks and takes it also without room, as a band of the
 * global EQ; then a block is let by. The page looks first. */
const hrInputRoom = ticks => DEMO || !S.connected || !S.cpu || !S.cpu[1] || S.cpu[0] + ticks <= S.cpu[1];

function hrSetShow() {
  const is = HR_SET.is, label = document.getElementById("hrLpfL"), sel = document.getElementById("hrLpf"), box = document.getElementById("hrPress");
  if (label) label.hidden = !is;
  if (sel) { sel.disabled = !S.connected || HR_SET.busy; if (is && document.activeElement !== sel) sel.value = String(is.lpf); }
  if (box && is) {
    box.checked = !!is.press; box.disabled = !S.connected || HR_SET.busy;
    const say = document.getElementById("hrPressSay");
    if (say && say.textContent !== HR_PRESS_SAYS[is.press]) say.textContent = HR_PRESS_SAYS[is.press];
  }
}
/* Show the value confirmed by the pedal. Return true when it accepted the change. */
async function hrSetPut(key, value, title) {
  if (!S.connected || HR_SET.busy || !HR_SET.is) return false;
  HR_SET.busy = true;
  let took = false;
  try {
    const is = await hrSetSay(`${key}=${value}`).catch(() => null);
    took = !!is && is[key] === value;
    if (!took) { if (!is) await hrSetSay("").catch(() => null); toast("The pedal did not take the change. Try again.", "err", { title }); }
  } finally { HR_SET.busy = false; hrSetShow(); }
  return took;
}
async function hrLpfTurn(hz) {
  const is = HR_SET.is;
  if (!is) return;
  if (hz && !is.lpf && !hrInputRoom(HR_LPF_TICKS)) {
    hrSetShow();
    toast("This preset leaves no room for it. Switch a block off first, or take one away.", "err", { title: "No room for the low-pass" });
    return;
  }
  Log.act("lowpass", { hz });
  if (await hrSetPut("lpf", hz, "Low-pass") && !DEMO && S.connected && !!hz !== !!is.lpf && typeof syncGen === "function") await syncGen();
}
async function hrInputTrimTurn(db) {
  const is = HR_SET.is;
  if (is?.trim == null) return false;
  if (db && !is.trim && !hrInputRoom(HR_INPUT_TICKS)) {
    toast("Switch a block off to make room for input trim.", "err", { title: "Not enough CPU" });
    return false;
  }
  if (!await hrSetPut("trim", db, "Input trim")) return false;
  if (!!db !== !!is.trim && typeof syncGen === "function") await syncGen();
  return true;
}
async function hrPressTurn(on) {
  Log.act("press", { on });
  await hrSetPut("press", on ? 1 : 0, "Footswitches");
}
/* In Footswitches, the Presets layout (hrFactory in product-ui.js draws it anew each time): the preset at the press, not in live mode. */
function hrPressRow(el) {
  const at = el && el.querySelector(".fsfac");
  if (!at || !HR_SET.is || S.fm && S.fm.live) return;
  const box = document.createElement("div");
  box.className = "hrpress";
  box.innerHTML = '<label class="spill"><input type="checkbox" id="hrPress"> Change the preset when the switch is pressed</label><p class="fsfx"><span id="hrPressSay" role="status"></span></p>';
  at.append(box);
  box.querySelector("input").onchange = e => void hrPressTurn(e.target.checked);
  hrSetShow();
}

(function () {
  "use strict";
  const high = document.getElementById("hpf"), at = high && high.closest("label");
  if (at) {
    const label = document.createElement("label");
    label.className = "spill";
    label.id = "hrLpfL";
    label.hidden = true;
    label.title = "Takes away what is above this frequency at the input, before the amp: hiss, and the harshness of a pick. Off at first.";
    label.innerHTML = '<span>Low-pass</span> <select id="hrLpf"></select>';
    at.after(label);
    const sel = label.querySelector("select");
    for (const hz of HR_LPF_STEPS) { const o = document.createElement("option"); o.value = hz; o.textContent = hrLpfText(hz); sel.appendChild(o); }
    sel.onchange = () => void hrLpfTurn(+sel.value);
  }
  let was = false;
  setInterval(() => {
    const on = !!S.connected;
    if (on === was) return;
    was = on;
    if (!on) { HR_SET.is = null; hrSetShow(); }
  }, 500);
})();
