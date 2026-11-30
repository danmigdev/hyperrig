/* HyperRig for TANK-MINI, product builds: the USB port as a sound card, the pedal's output as an input of the computer and what the
 * computer plays into the pedal's output (firmware: mini/product/uac.c, console UAC). In the settings, beside MIDI. Turning it on restarts the USB connection of the pedal, as MIDI's does, and the
 * pedal turns it off again by itself when the editor does not find it again. A firmware without UAC does not answer it, and then the section is not
 * shown. */
const HR_UAC = { is: null, busy: false, was: false };
const HR_UAC_SAY = {
  0: "Off. Turn it on to record the pedal on a computer or a phone over the USB cable, and to hear what it plays through the pedal.",
  1: "On, and waiting for a computer.",
  2: "On. The computer lists it as an input and an output of two channels, 48 kHz.",
  3: "The computer did not take it, so the pedal goes on without. Unplug the cable for a few seconds and plug it in again to try once more.",
};

/* UAC <port> <streaming> <packets> <frames> <starts> <silent> [<playing> <packets> <frames> <starts>], or null. */
function hrUacParse(lines) {
  const m = Array.isArray(lines) && lines.length >= 1 && /^UAC ([0-3]) ([01]) (\d+) (\d+) (\d+) (\d+)(?: ([01]) (\d+) (\d+) (\d+))?$/.exec(lines[0]);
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
    b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); b.disabled = !S.connected || HR_UAC.busy;
  }
  const now = [is.streaming && "recording", is.playing && "playing"].filter(Boolean).join(" and ");
  const say = box.querySelector("#hrUacSay"), text = HR_UAC_SAY[is.port] + (now ? ` ${now[0].toUpperCase()}${now.slice(1)} now.` : "");
  if (say.textContent !== text) say.textContent = text;
}
async function hrUacPort(on) {
  if (!S.connected || HR_UAC.busy || !HR_UAC.is) return;
  HR_UAC.busy = true; hrUacShow();
  try { await hrUacSay(on ? "on" : "off"); } finally { HR_UAC.busy = false; hrUacShow(); }
  toast(on ? "The pedal leaves the computer for a moment and comes back as a sound card too." : "The pedal leaves the computer for a moment and comes back without it.", "ok",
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
  setInterval(() => {
    if (S.connected !== HR_UAC.was) { HR_UAC.was = !!S.connected; if (!S.connected) HR_UAC.is = null; hrUacShow(); }
  }, 500);
})();
