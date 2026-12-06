/* HyperRig for TANK-MINI, product builds: the speed of the pedal's processor (firmware: the application's own test of its clock, console
 * CLKTEST, CLKSTATE and CLKSTATE RESET). In the settings, with the maintenance. The pedal starts at 360 MHz; its test tries 372, 384 and
 * 396 MHz with the sound's own work, keeps what each step gave with its settings, and goes on at the fastest that passed. A faster clock
 * leaves more time for effects beside a capture, and for music with Bluetooth audio. The test runs only when it is asked for here, over
 * the cable: the pedal is silent meanwhile and leaves the computer, and the editor connects again when it is back. A firmware without
 * CLKSTATE does not answer it, and then the section is not shown. */
const HR_CLOCK = { is: null, asked: "", was: false, busy: false, seconds: 15 };

/* CLKSTATE mhz=396 state=ok why=test target=396 hi=396 ... best=396 steps=360:ok,372:ok,384:ok,396:ok crash_step=0 ..., or null. */
function hrClockParse(lines) {
  const line = Array.isArray(lines) ? lines.find(l => /^CLKSTATE /.test(l)) : typeof lines === "string" ? lines : null;
  const m = line && /^CLKSTATE mhz=(\d{3}) state=([a-z_]+) .*\bbest=(\d{3}) steps=((?:\d{3}:[a-z_]+,?)+) crash_step=(\d+)\b/.exec(line);
  if (!m) return null;
  const steps = m[4].split(",").filter(Boolean).map(s => ({ mhz: +s.slice(0, 3), result: s.slice(4) }));
  return { mhz: +m[1], state: m[2], best: +m[3], steps, crash: +m[5], tested: steps.some(s => s.mhz > 360 && s.result !== "untested") };
}
function hrClockText(is) {
  const failed = is.steps.filter(s => s.mhz > 360 && s.result !== "ok" && s.result !== "untested").map(s => s.mhz);
  const tail = (is.crash ? ` The pedal stopped once at ${is.crash} MHz and does not use that speed.` : "") +
    (failed.length && is.mhz > 360 ? ` It did not pass ${failed.join(" and ")} MHz.` : "");
  if (is.mhz > 360) return `Faster: ${is.mhz} MHz, the fastest speed this pedal passed in its test.${tail}`;
  if (is.tested) return `Standard: 360 MHz. The test found no faster speed that this pedal passes.${tail}`;
  return "Standard: 360 MHz. This pedal has not been tested for more." + tail;
}
const hrClockCable = () => typeof SerialTransport !== "undefined" && Pedal.tr === SerialTransport;
async function hrClockRead() {
  const is = hrClockParse(await Pedal.cmd("CLKSTATE", l => /^CLKSTATE |^ERR/.test(l), 1500));
  if (is) HR_CLOCK.is = is;
  hrClockShow();
  return is;
}
function hrClockShow() {
  const box = document.getElementById("hrClock"), is = HR_CLOCK.is;
  if (!box) return;
  box.hidden = !is;
  if (!is) return;
  const cable = hrClockCable(), off = !S.connected || HR_CLOCK.busy || !!HR_CLOCK.asked || !cable;
  const test = box.querySelector("#hrClockTest"), back = box.querySelector("#hrClockBack"), say = box.querySelector("#hrClockSay");
  test.disabled = off; back.disabled = off; back.hidden = !(is.mhz > 360 || is.tested || is.crash);
  const text = HR_CLOCK.asked === "test" ? "The pedal is testing its speeds. It comes back by itself in about a minute." :
    hrClockText(is) + (cable ? "" : " The test needs the USB cable.");
  if (say.textContent !== text) say.textContent = text;
}
async function hrClockTest() {
  if (!S.connected || HR_CLOCK.busy || HR_CLOCK.asked || !HR_CLOCK.is || !hrClockCable()) return;
  if (!await uiConfirm({ title: "Test this pedal's processor speed?", okLabel: "Test",
    body: `The pedal tries three faster speeds, about ${HR_CLOCK.seconds} seconds each, with the sound of the preset that is loaded. It is silent meanwhile and leaves the computer; ` +
      "after about a minute it comes back by itself and the editor connects again. A speed that does not pass is not used. Leave the cable in until then." })) return;
  Log.act("clock_test", { seconds: HR_CLOCK.seconds });
  HR_CLOCK.busy = true; hrClockShow();
  try {
    const got = await Pedal.cmd("CLKTEST " + HR_CLOCK.seconds, l => /^CLKTEST |^ERR/.test(l), 4000).catch(() => []);
    const said = (Array.isArray(got) ? got : []).find(l => /^CLKTEST |^ERR/.test(l)) || "";
    if (/^ERR/.test(said)) { toast(/still starting/.test(said) ? "Bluetooth is still starting on the pedal. Try again in a few seconds." : "The pedal did not start the test.", "err", { title: "Processor speed" }); return; }
    HR_CLOCK.asked = "test";      // an answer, or the port already gone: the test runs
  } finally { HR_CLOCK.busy = false; hrClockShow(); }
}
async function hrClockBackToStandard() {
  if (!S.connected || HR_CLOCK.busy || HR_CLOCK.asked || !HR_CLOCK.is || !hrClockCable()) return;
  if (!await uiConfirm({ title: "Go back to the standard speed?", okLabel: "Standard speed",
    body: "The pedal forgets what its test found and runs at 360 MHz again. It may leave the computer for a moment. A preset that needs the faster speed can lose an effect." })) return;
  Log.act("clock_reset", {});
  HR_CLOCK.busy = true; hrClockShow();
  try {
    HR_CLOCK.asked = "reset";
    await Pedal.cmd("CLKSTATE RESET", l => /^CLKSTATE |^OK|^ERR/.test(l), 3000).catch(() => []);
    // The pedal that changes its speed leaves the computer: hrClockBack reads it when it is back. One that stays answers the reading here.
    await new Promise(r => setTimeout(r, 1500));
    if (S.connected && HR_CLOCK.asked === "reset") { HR_CLOCK.busy = false; await hrClockBack(); }
  } finally { HR_CLOCK.busy = false; hrClockShow(); }
}

/* Once more connected after a test or a reset: what the pedal says now. */
async function hrClockBack() {
  const asked = HR_CLOCK.asked;
  if (!asked) return;
  for (let k = 0; k < 20 && S.connected && (Pedal.busy || txn || refreshing); k++) await new Promise(r => setTimeout(r, 250));
  if (!S.connected) return;
  const is = await hrClockRead().catch(() => null);
  if (!is) return;
  HR_CLOCK.asked = "";
  hrClockShow();
  if (asked === "reset") toast(is.mhz === 360 ? "The pedal runs at 360 MHz again." : `The pedal still runs at ${is.mhz} MHz.`, is.mhz === 360 ? "ok" : "err", { title: "Processor speed" });
  else if (!is.tested) toast("The pedal did not finish the test. You can run it again.", "err", { title: "Processor speed" });
  else toast(is.mhz > 360 ? `This pedal runs at ${is.mhz} MHz now: more room for effects beside a capture.` : "No faster speed passed. The pedal stays at 360 MHz.",
    "ok", { title: "Processor speed" });
}

(function () {
  "use strict";
  const drawer = document.getElementById("settings");
  if (!drawer) return;
  const section = document.createElement("section");
  section.id = "hrClock";
  section.hidden = true;
  section.innerHTML = '<h3>Processor speed <span class="qhelp" tabindex="0" title="The pedal\'s processor starts at 360 MHz. Most can run faster, which leaves more time for effects beside a capture and for music with Bluetooth audio. The test tries faster speeds on this pedal with its own sound and keeps the fastest that passes.">?</span></h3>' +
    '<p class="hrmsay" id="hrClockSay" role="status"></p>' +
    '<div class="row wrap"><button type="button" class="btn" id="hrClockTest">Test this pedal…</button>' +
    '<button type="button" class="btn" id="hrClockBack" hidden>Standard speed</button></div>';
  const firmware = document.getElementById("hrFirmware"), help = [...drawer.querySelectorAll(".dbox > section")].find(s => /^Help/.test((s.querySelector("h3") || {}).textContent || ""));
  if (firmware) firmware.after(section); else if (help) help.before(section); else drawer.querySelector(".dbox").append(section);
  section.querySelector("#hrClockTest").onclick = () => void hrClockTest();
  section.querySelector("#hrClockBack").onclick = () => void hrClockBackToStandard();
  let reading = false;
  const read = async () => {
    if (reading || HR_CLOCK.busy || HR_CLOCK.asked || !S.connected || DEMO || typeof hrOther !== "undefined" && hrOther.kind || typeof pioBusy !== "undefined" && pioBusy) return;
    reading = true;
    try { await hrClockRead(); } catch (e) { /* the next time */ } finally { reading = false; }
  };
  new MutationObserver(() => { if (drawer.classList.contains("on")) void read(); }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
  // The pedal back while the settings are open: read once the page is quiet, so that the section does not stay away.
  const again = async () => {
    for (let k = 0; k < 20 && S.connected && (Pedal.busy || txn || refreshing); k++) await new Promise(r => setTimeout(r, 250));
    if (S.connected && drawer.classList.contains("on")) void read();
  };
  setInterval(() => {
    const on = !!S.connected;
    if (on !== HR_CLOCK.was) {
      HR_CLOCK.was = on;
      if (!on && !HR_CLOCK.asked) HR_CLOCK.is = null;
      else if (on && HR_CLOCK.asked) void hrClockBack();
      else if (on) void again();
      hrClockShow();
    }
  }, 500);
})();
