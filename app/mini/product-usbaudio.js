/* HyperRig for TANK-MINI, product builds: the USB port as a sound card, the pedal's output as an input of the computer and what the
 * computer plays into the pedal's output (firmware: mini/product/uac.c, console UAC). In the settings, beside MIDI. Turning it on restarts the USB connection of the pedal, as MIDI's does, and the
 * pedal turns it off again by itself when the editor does not find it again. A firmware without UAC does not answer it, and then the section is not
 * shown.
 * Since 1.3.0 the pedal keeps the memory of USB audio (10 KB) for the sound unless USB audio is turned on for its start (firmware:
 * mini/product/features.c, console HRFEAT): the answer UAC 4 says that it is not. Turning it on then keeps the wish on the pedal and
 * restarts it, and turning it off gives the memory back at the next start. */
const HR_UAC = { is: null, busy: false, was: false, asked: "" };
const HR_UAC_SAY = {
  0: "Off. Turn it on to record the pedal on a computer or a phone over the USB cable, and to hear what it plays through the pedal.",
  1: "On, and waiting for a computer.",
  2: "On. The computer lists it as an input and an output of two channels, 48 kHz.",
  3: "The computer did not take it, so the pedal goes on without. Unplug the cable for a few seconds and plug it in again to try once more.",
  4: "Off, and its memory is with the sound. Turning it on restarts the pedal, which takes a few seconds.",
};

/* UAC <port> <streaming> <packets> <frames> <starts> <silent> [<playing> <packets> <frames> <starts>], or null. */
function hrUacParse(lines) {
  const m = Array.isArray(lines) && lines.length >= 1 && /^UAC ([0-4]) ([01]) (\d+) (\d+) (\d+) (\d+)(?: ([01]) (\d+) (\d+) (\d+))?$/.exec(lines[0]);
  return m ? { port: +m[1], streaming: m[2] === "1", packets: +m[3], playing: m[7] === "1" } : null;
}
async function hrUacSay(word) {
  const is = hrUacParse(await Pedal.cmd("UAC" + (word ? " " + word : ""), "UAC", 2000));
  if (is) HR_UAC.is = is;
  hrUacShow();
  return is;
}
function hrUacShow() {
  const box = document.getElementById("hrUac"), is = HR_UAC.is;
  if (!box) return;
  box.hidden = !is;
  if (!is) return;
  for (const b of box.querySelectorAll("[data-hruac]")) {
    const me = (b.dataset.hruac === "on") === (is.port === 1 || is.port === 2);
    b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); b.disabled = !S.connected || HR_UAC.busy || !!HR_UAC.asked;
  }
  const now = [is.streaming && "recording", is.playing && "playing"].filter(Boolean).join(" and ");
  const say = box.querySelector("#hrUacSay"), text = HR_UAC_SAY[is.port] + (now ? ` ${now[0].toUpperCase()}${now.slice(1)} now.` : "");
  if (say.textContent !== text) say.textContent = text;
}
/* HRFEAT want=<bits> now=<bits> can=<bits> kept=<0 or the store's answer>, or null. Bit 1 is USB audio; the other bits are other parts'
 * (2: Bluetooth), which this section leaves as they are. */
function hrFeatParse(lines) {
  const m = Array.isArray(lines) && lines.length >= 1 && /^HRFEAT want=(\d+) now=(\d+) can=(\d+) kept=(-?\d+)$/.exec(lines[0]);
  return m ? { want: +m[1], now: +m[2], can: +m[3], kept: +m[4] } : null;
}
/* USB audio turned on for the pedal's next start, and the pedal restarted so that it is: the editor finds the pedal again by itself. */
async function hrUacStart() {
  if (!await uiConfirm({ title: "Turn on USB audio?", okLabel: "Turn on and restart",
    body: "The pedal restarts, which takes a few seconds and stops the sound meanwhile, and comes back as a sound card too. While USB audio is on, the pedal keeps 10 KB of its memory for it." })) return;
  HR_UAC.busy = true; hrUacShow();
  try {
    const was = hrFeatParse(await Pedal.cmd("HRFEAT", l => /^HRFEAT |^ERR/.test(l), 4000).catch(() => []));
    if (!was) { toast("The pedal did not answer.", "err", { title: "USB audio" }); return; }
    const is = hrFeatParse(await Pedal.cmd("HRFEAT " + ((was.want | 1) & 3), "HRFEAT", 4000).catch(() => []));
    if (!is || !(is.want & 1)) { toast("The pedal did not take it.", "err", { title: "USB audio" }); return; }
    if (is.kept) { toast("The pedal has not kept its settings yet: press Save to pedal, then turn USB audio on again.", "err", { title: "USB audio" }); return; }
    HR_UAC.asked = "on";
    await Pedal.cmd("HRFEAT go", "HRFEAT", 3000).catch(() => []);
  } finally { HR_UAC.busy = false; hrUacShow(); }
}
/* Once more connected after that restart: what the pedal says of its port now. */
async function hrUacBack() {
  HR_UAC.asked = "";
  for (let k = 0; k < 20 && S.connected && (Pedal.busy || txn || refreshing); k++) await new Promise(r => setTimeout(r, 250));
  if (!S.connected) return;
  const is = await hrUacSay("").catch(() => null);
  if (!is) return;
  if (is.port === 4) toast("The pedal found no memory for USB audio at its start. Load a lighter preset and try again.", "err", { title: "USB audio is off" });
  else toast("The pedal is a sound card too now.", "ok", { title: "USB audio is on" });
}
async function hrUacPort(on) {
  if (!S.connected || HR_UAC.busy || !HR_UAC.is) return;
  if (on && HR_UAC.is.port === 4) return hrUacStart();
  HR_UAC.busy = true; hrUacShow();
  let kept = true;
  try {
    // Off also for the next start, so that the pedal gives the memory back to the sound: asked first, since the port's change takes the
    // pedal away from the computer for a moment. A firmware before 1.3.0 does not know the word, and has nothing to give back.
    if (!on) {
      const was = hrFeatParse(await Pedal.cmd("HRFEAT", l => /^HRFEAT |^ERR/.test(l), 4000).catch(() => []));
      const is = was && hrFeatParse(await Pedal.cmd("HRFEAT " + (was.want & 2), l => /^HRFEAT |^ERR/.test(l), 4000).catch(() => []));
      kept = !!is && !is.kept && !(is.want & 1);
    }
    await hrUacSay(on ? "on" : "off");
  } finally { HR_UAC.busy = false; hrUacShow(); }
  toast(on ? "The pedal leaves the computer for a moment and comes back as a sound card too." :
    "The pedal leaves the computer for a moment and comes back without it." + (kept ? " At its next start its memory is with the sound again." : ""), "ok",
    { title: "USB audio" });
}

(function () {
  "use strict";
  const drawer = document.getElementById("settings");
  if (!drawer) return;
  const section = document.createElement("section");
  section.id = "hrUac";
  section.hidden = true;
  section.innerHTML = '<h3>USB audio <span class="qhelp" tabindex="0" title="The pedal as a sound card: its output as an input of the computer or the phone, to record it, and what the computer plays heard through the pedal, beside its sound. The recording has the pedal\'s sound alone.">?</span></h3>' +
    '<div class="row wrap hrmport"><span id="hrUacL">Over USB</span><span class="fseg" role="group" aria-labelledby="hrUacL">' +
    '<button type="button" data-hruac="off">Off</button><button type="button" data-hruac="on">On</button></span></div><p class="hrmsay" id="hrUacSay" role="status"></p>';
  const midi = document.getElementById("hrMidi"), help = [...drawer.querySelectorAll(".dbox > section")].find(s => /^Help/.test((s.querySelector("h3") || {}).textContent || ""));
  if (midi) midi.after(section); else if (help) help.before(section); else drawer.querySelector(".dbox").append(section);
  for (const b of section.querySelectorAll("[data-hruac]")) b.onclick = () => { if (b.getAttribute("aria-pressed") !== "true") void hrUacPort(b.dataset.hruac === "on"); };
  let reading = false;
  const read = async () => {
    if (reading || HR_UAC.busy || !S.connected || DEMO || typeof hrOther !== "undefined" && hrOther.kind || typeof pioBusy !== "undefined" && pioBusy) return;
    reading = true;
    try { await hrUacSay(""); } catch (e) { /* the next time */ } finally { reading = false; }
  };
  new MutationObserver(() => { if (drawer.classList.contains("on")) void read(); }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
  // The pedal back while the settings are open: read once the page is quiet, so that the section does not stay away.
  const again = async () => {
    for (let k = 0; k < 20 && S.connected && (Pedal.busy || txn || refreshing); k++) await new Promise(r => setTimeout(r, 250));
    if (S.connected && drawer.classList.contains("on")) void read();
  };
  setInterval(() => {
    if (S.connected !== HR_UAC.was) {
      HR_UAC.was = !!S.connected;
      if (!S.connected) HR_UAC.is = null; else if (HR_UAC.asked) void hrUacBack(); else void again();
      hrUacShow();
    }
  }, 500);
})();
