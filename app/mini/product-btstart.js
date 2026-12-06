/* HyperRig for TANK-MINI, product builds: Bluetooth left out of the pedal's start (firmware: mini/product/features.c, console HRFEAT,
 * bit 2). In the settings, with the connections. A pedal that starts without Bluetooth does not take the memory Bluetooth needs, so the
 * sound has it: more room for effects and more free memory. Nothing reaches it over Bluetooth then, neither the editor nor the app on a
 * phone, a MIDI switch or music. It is turned off and on here over the cable, and the pedal restarts each time; on the pedal itself,
 * holding A and B for three seconds and letting go turns it on again, with a restart too, once the switches are up. A firmware without HRFEAT, or one that does not know the
 * bit, does not show the section; over Bluetooth it is not shown either, since the word is the cable's. */
const HR_BTS = { is: null, busy: false, was: false, asked: "" };
const HR_BTS_OFF = 2;
const hrBtsCable = () => typeof SerialTransport !== "undefined" && Pedal.tr === SerialTransport;

/* What the section says of "HRFEAT want=<bits> now=<bits> can=<bits> kept=<n>" as hrFeatParse (product-usbaudio.js) reads it. */
function hrBtsText(is) {
  const off = !!(is.now & HR_BTS_OFF), wish = !!(is.want & HR_BTS_OFF);
  if (off && wish) return "Off since the pedal's start: the memory Bluetooth takes is with the sound. To have Bluetooth again, choose On here, or hold A and B on the pedal for three seconds and let go; the pedal restarts with it.";
  if (off) return "Off now, and on again from the pedal's next start.";
  if (wish) return "On now, and off from the pedal's next start.";
  return "On. A pedal used only on the cable can start without Bluetooth: the memory it takes, about 30 KB, then goes to the sound.";
}
async function hrBtsRead() {
  if (typeof hrFeatParse !== "function" || !hrBtsCable()) { HR_BTS.is = null; hrBtsShow(); return null; }
  const is = hrFeatParse(await Pedal.cmd("HRFEAT", l => /^HRFEAT |^ERR/.test(l), 2000));
  HR_BTS.is = is && (is.can & HR_BTS_OFF) ? is : null;
  hrBtsShow();
  return HR_BTS.is;
}
function hrBtsShow() {
  const box = document.getElementById("hrBtStart"), is = HR_BTS.is;
  if (!box) return;
  box.hidden = !is;
  if (!is) return;
  const off = !!(is.want & HR_BTS_OFF);
  for (const b of box.querySelectorAll("[data-hrbts]")) {
    const me = (b.dataset.hrbts === "off") === off;
    b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); b.disabled = !S.connected || HR_BTS.busy || !!HR_BTS.asked || !hrBtsCable();
  }
  const say = box.querySelector("#hrBtStartSay"), text = HR_BTS.asked ? "The pedal is restarting. The editor finds it again by itself." : hrBtsText(is);
  if (say.textContent !== text) say.textContent = text;
}
/* The wish kept on the pedal, and the pedal restarted so that it is so: the editor finds the pedal again by itself. */
async function hrBtsSet(off) {
  if (!S.connected || HR_BTS.busy || HR_BTS.asked || !HR_BTS.is || !hrBtsCable()) return;
  if (!await uiConfirm(off ? { title: "Start the pedal without Bluetooth?", okLabel: "Turn off and restart",
    body: "The pedal restarts, which takes a few seconds and stops the sound meanwhile. Without Bluetooth nothing reaches the pedal over it: not the editor or the app on a phone, " +
      "not a Bluetooth MIDI switch, not music from a phone. The memory it takes, about 30 KB, goes to the sound instead. To have Bluetooth again, turn it on here over the cable, " +
      "or hold A and B on the pedal for three seconds and let go: the pedal restarts with it." } :
    { title: "Start the pedal with Bluetooth again?", okLabel: "Turn on and restart",
      body: "The pedal restarts, which takes a few seconds and stops the sound meanwhile. Bluetooth takes about 30 KB of the pedal's memory back: a preset that was made without it can lose an effect." })) return;
  Log.act("bluetooth_start", { off });
  HR_BTS.busy = true; hrBtsShow();
  try {
    const was = hrFeatParse(await Pedal.cmd("HRFEAT", l => /^HRFEAT |^ERR/.test(l), 4000).catch(() => []));
    if (!was) { toast("The pedal did not answer.", "err", { title: "Bluetooth" }); return; }
    const is = hrFeatParse(await Pedal.cmd("HRFEAT " + (off ? (was.want | HR_BTS_OFF) & 3 : was.want & 1), l => /^HRFEAT |^ERR/.test(l), 4000).catch(() => []));
    if (!is || !!(is.want & HR_BTS_OFF) !== off) { toast("The pedal did not take it.", "err", { title: "Bluetooth" }); return; }
    if (is.kept) { toast("The pedal has not kept its settings yet: press Save to pedal, then try again.", "err", { title: "Bluetooth" }); return; }
    HR_BTS.is = is;
    HR_BTS.asked = off ? "off" : "on";
    await Pedal.cmd("HRFEAT go", "HRFEAT", 3000).catch(() => []);
  } finally { HR_BTS.busy = false; hrBtsShow(); }
}
/* Once more connected after that restart: what the pedal says now. */
async function hrBtsBack() {
  const asked = HR_BTS.asked;
  if (!asked) return;
  for (let k = 0; k < 20 && S.connected && (Pedal.busy || txn || refreshing); k++) await new Promise(r => setTimeout(r, 250));
  if (!S.connected) return;
  const is = await hrBtsRead().catch(() => null);
  HR_BTS.asked = "";
  hrBtsShow();
  if (!is) return;
  const off = !!(is.now & HR_BTS_OFF);
  if (off !== (asked === "off")) toast(off ? "The pedal still started without Bluetooth." : "The pedal still started with Bluetooth.", "err", { title: "Bluetooth" });
  else toast(off ? "The pedal started without Bluetooth: its memory is with the sound." : "The pedal started with Bluetooth again.", "ok", { title: off ? "Bluetooth is off" : "Bluetooth is on" });
}

(function () {
  "use strict";
  const drawer = document.getElementById("settings");
  if (!drawer) return;
  const section = document.createElement("section");
  section.id = "hrBtStart";
  section.hidden = true;
  section.innerHTML = '<h3>Bluetooth <span class="qhelp" tabindex="0" title="Bluetooth brings the editor, the app on a phone, MIDI switches and music to the pedal, and takes about 30 KB of its memory for that from the start. ' +
    'A pedal that is only used on the cable can start without it and have that memory for the sound. It is changed here over the USB cable, and the pedal restarts.">?</span></h3>' +
    '<div class="row wrap hrmport"><span id="hrBtStartL">When the pedal starts</span><span class="fseg" role="group" aria-labelledby="hrBtStartL">' +
    '<button type="button" data-hrbts="off">Off</button><button type="button" data-hrbts="on">On</button></span></div><p class="hrmsay" id="hrBtStartSay" role="status"></p>';
  const uac = document.getElementById("hrUac"), help = [...drawer.querySelectorAll(".dbox > section")].find(s => /^Help/.test((s.querySelector("h3") || {}).textContent || ""));
  if (uac) uac.after(section); else if (help) help.before(section); else drawer.querySelector(".dbox").append(section);
  for (const b of section.querySelectorAll("[data-hrbts]")) b.onclick = () => { if (b.getAttribute("aria-pressed") !== "true") void hrBtsSet(b.dataset.hrbts === "off"); };
  let reading = false;
  const read = async () => {
    if (reading || HR_BTS.busy || HR_BTS.asked || !S.connected || DEMO || typeof hrOther !== "undefined" && hrOther.kind || typeof pioBusy !== "undefined" && pioBusy) return;
    reading = true;
    try { await hrBtsRead(); } catch (e) { /* the next time */ } finally { reading = false; }
  };
  new MutationObserver(() => { if (drawer.classList.contains("on")) void read(); }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
  // The pedal back while the settings are open: read once the page is quiet, so that the section does not stay away.
  const again = async () => {
    for (let k = 0; k < 20 && S.connected && (Pedal.busy || txn || refreshing); k++) await new Promise(r => setTimeout(r, 250));
    if (S.connected && drawer.classList.contains("on")) void read();
  };
  setInterval(() => {
    const on = !!S.connected;
    if (on !== HR_BTS.was) {
      HR_BTS.was = on;
      if (!on && !HR_BTS.asked) HR_BTS.is = null;
      else if (on && HR_BTS.asked) void hrBtsBack();
      else if (on) void again();
      hrBtsShow();
    }
  }, 500);
})();
