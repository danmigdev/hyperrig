/* A HyperRig on a Raspberry Pi as the editor's port, in the desktop program.
 *
 * The page has no network. The desktop program holds the connection to the Pi and gives the page requests to its own origin:
 * pi/open, pi/write, pi/read and pi/close carry the pedal's lines; pi/status says which Pi is the port, if any; pi/choose takes a
 * name and, where the Pi asks for it, its key, and keeps them when HyperRig answers there; pi/forget goes back to a pedal;
 * pi/find lists the HyperRigs that answer on the networks the computer is in; pi/install puts HyperRig on a Pi; pi/service
 * asks the Pi's service itself, beside the pedal's lines: its sound card and its MIDI input.
 *
 * Here the first four are made into what the editor's serial transport wants of a port: open, a stream to read, a stream to
 * write, close. When a Pi is chosen, that port is the one the page is given when it asks for the pedal's, and the editor goes on
 * as with a pedal on a cable: the same lines, the same answers. The choice is made in the box that asks to connect. When no Pi
 * is chosen, or outside the desktop program, nothing changes. */
(() => {
  if (typeof navigator === "undefined" || !navigator.serial || typeof fetch !== "function") return;
  const post = (what, body) => fetch("pi/" + what, { method: "POST", cache: "no-store", body });
  const is = { here: false, place: "", keyed: false, fixed: false, carries: "" };       // here: the desktop program answers; place: the Pi that is the port, or ""
  const asked = post("status").then(r => (r.ok ? r.json() : null)).then(s => {
    if (s) { is.here = true; is.place = typeof s.place === "string" ? s.place : ""; is.keyed = !!s.keyed; is.fixed = !!s.fixed; is.carries = typeof s.carries === "string" ? s.carries : ""; }
  }).catch(() => {});
  const sentence = text => (text ? text.charAt(0).toUpperCase() + text.slice(1) + "." : "");
  const failure = async (r, text) => {
    let said = "";
    try { said = (await r.json()).error || ""; } catch (e) {}
    const e = new Error(sentence(said) || text);
    e.name = "NetworkError";
    return e;
  };
  const port = {
    readable: null, writable: null,
    getInfo: () => ({}),
    async open() {
      const r = await post("open");
      if (!r.ok) throw await failure(r, "The Raspberry Pi could not be reached.");
      this.readable = new ReadableStream({
        async pull(control) {
          for (;;) {
            let r;
            try { r = await post("read"); } catch (e) { control.close(); return; }
            if (!r.ok) { control.close(); return; }                    // the link is over: the editor sees its port close
            const got = new Uint8Array(await r.arrayBuffer());
            if (got.length) { control.enqueue(got); return; }           // nothing came in the time of one request: ask again
          }
        },
      });
      this.writable = new WritableStream({
        async write(piece) {
          const r = await post("write", piece);
          if (!r.ok) throw await failure(r, "The link to the Raspberry Pi ended.");
        },
      });
    },
    async close() {
      this.readable = null; this.writable = null;
      try { await post("close"); } catch (e) {}
    },
  };
  const own = { requestPort: navigator.serial.requestPort.bind(navigator.serial), getPorts: navigator.serial.getPorts.bind(navigator.serial) };
  Object.defineProperty(navigator.serial, "requestPort", { configurable: true, value: async options => { await asked; return is.place ? port : own.requestPort(options); } });
  Object.defineProperty(navigator.serial, "getPorts", { configurable: true, value: async () => { await asked; return is.place ? [port] : own.getPorts(); } });
  /* For the page's own words: the name of the Pi that is the port, or "" when the port is a pedal's. */
  globalThis.hrPiPlace = () => is.place;

  /* What is only a pedal's is not shown with a Pi as the port: its USB port as a sound card and for MIDI, Bluetooth at its start, the
   * speed of its processor, its firmware. The Pi's HyperRig answers those lines as the pedal's does, and has none of that hardware. */
  const PEDAL_ONLY = "#hrUac, #hrBtStart, #hrClock, #hrFirmware, .hrinst, #hrMidi .hrmport, #hrMidiSay";
  let sheet = null;
  function only() {
    if (typeof CSSStyleSheet !== "function" || !("adoptedStyleSheets" in document)) return;
    if (!sheet) { sheet = new CSSStyleSheet(); document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet]; }
    sheet.replaceSync(is.place ? PEDAL_ONLY + " { display: none !important; }" : "");
  }

  /* The choice, in the box that asks to connect: which Pi, its key where it asks for one, and the way back to a pedal. */
  const el = (tag, props, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
  /* The name beside the program's: the pedal's model, or the Pi when it is the port. */
  let model = null;
  function badge() {
    const e = document.querySelector(".alpha");
    if (!e) return;
    if (model === null) model = e.textContent;
    e.textContent = is.place ? "RASPBERRY PI" : model;
  }
  function show() {
    only();
    badge();
    if (!is.place) { sound.is = null; soundShow(); }
    const box = document.querySelector(".lockbox");
    if (!box || !is.here) return;
    let mine = document.getElementById("hrPi");
    if (!mine) {
      const field = "width:100%;box-sizing:border-box;margin:4px 0;padding:6px 8px;background:transparent;color:inherit;border:1px solid currentColor;border-radius:6px;font:inherit";
      mine = el("div", { id: "hrPi", className: "locksub" },
        el("span", { id: "hrPiSay" }), " ",
        el("button", { id: "hrPiGo", type: "button", className: "btn mini", onclick: () => { const f = document.getElementById("hrPiForm"); f.hidden = !f.hidden; if (!f.hidden) { document.getElementById("hrPiName").focus(); find(); } } }),
        el("div", { id: "hrPiForm", hidden: true },
          el("div", { id: "hrPiFound", role: "status" }),
          el("input", { id: "hrPiName", type: "text", spellcheck: false, autocomplete: "off", placeholder: "hyperrig.local", title: "The name or the address of the Raspberry Pi on this network" }),
          el("input", { id: "hrPiKey", type: "password", spellcheck: false, autocomplete: "off", placeholder: "Its key, when it asks for one", title: "The key that was made when HyperRig was installed on the Raspberry Pi: 64 digits and letters" }),
          el("button", { id: "hrPiUse", type: "button", className: "btn", onclick: choose }, "Use this Raspberry Pi"), " ",
          el("button", { id: "hrPiNo", type: "button", className: "btn", onclick: forget }, "Use a pedal"),
          el("div", { id: "hrPiErr", role: "status" }),
          /* HyperRig put on the Pi from here, with the name and the password of the Pi's user: they are used for that and not kept */
          el("div", { id: "hrPiNew", hidden: true },
            el("div", { id: "hrPiNewSay" }),
            el("input", { id: "hrPiUser", type: "text", spellcheck: false, autocomplete: "off", placeholder: "The Raspberry Pi's user", title: "The user that was set when the Raspberry Pi's card was written" }),
            el("input", { id: "hrPiWord", type: "password", autocomplete: "off", placeholder: "That user's password", title: "Used for this install and not kept" }),
            el("button", { id: "hrPiInstall", type: "button", className: "btn", onclick: install }, "Install HyperRig on it"))));
      for (const id of ["hrPiName", "hrPiKey", "hrPiUser", "hrPiWord"]) mine.querySelector("#" + id).style.cssText = field;
      const demo = box.querySelector(".lockdemo");
      if (demo) demo.before(mine); else box.append(mine);
    }
    mine.querySelector("#hrPiSay").textContent = is.place ? "The port is HyperRig on a Raspberry Pi: " + is.place + "." : "";
    const go = mine.querySelector("#hrPiGo");
    go.textContent = is.place ? "Change" : "Connect to a Raspberry Pi";
    go.hidden = is.fixed;
    mine.querySelector("#hrPiNo").hidden = !is.place;
    if (is.place && !mine.querySelector("#hrPiName").value) mine.querySelector("#hrPiName").value = is.place;
    mine.querySelector("#hrPiNew").hidden = !is.carries;
    mine.querySelector("#hrPiNewSay").textContent = is.carries ? "No HyperRig on it yet, or an older one? This program puts HyperRig " + is.carries + " on it over the network. It takes about a minute." : "";
    words();
  }
  /* The HyperRigs that answer on the network, each as a button that puts its name into the field. */
  let finding = false;
  async function find() {
    const box = document.getElementById("hrPiFound");
    if (!box || finding) return;
    finding = true;
    box.textContent = "Looking for HyperRig on this network…";
    let found = [];
    try { const r = await post("find"); if (r.ok) found = (await r.json()).found || []; } catch (e) { found = []; }
    finding = false;
    const again = el("button", { type: "button", className: "btn mini", onclick: find }, "Look again");
    if (!found.length) { box.replaceChildren("No HyperRig answered on this network. Type the Raspberry Pi's name or address, or install HyperRig on it below. ", again); return; }
    box.replaceChildren("Found: ", ...found.flatMap(one => [el("button", { type: "button", className: "btn mini hrpifound",
      title: (one.name || one.address) + " (" + one.address + ")" + (one.keyed ? ", asks for its key" : ", open to this network"),
      onclick: () => { const name = document.getElementById("hrPiName"); name.value = one.place; document.getElementById(one.keyed ? "hrPiKey" : "hrPiUse").focus(); } },
      (one.name || one.address) + (one.version ? ", HyperRig " + one.version : "")), " "]), again);
    const name = document.getElementById("hrPiName");
    if (found.length === 1 && !name.value) name.value = found[0].place;
  }
  async function install() {
    const name = document.getElementById("hrPiName"), user = document.getElementById("hrPiUser"), word = document.getElementById("hrPiWord"), err = document.getElementById("hrPiErr");
    const buttons = ["hrPiInstall", "hrPiUse", "hrPiNo"].map(id => document.getElementById(id));
    if (!user.value.trim() || !word.value) { err.textContent = "The Raspberry Pi's user and password are needed for the install."; return; }
    for (const b of buttons) b.disabled = true;
    err.textContent = "Installing HyperRig on the Raspberry Pi…";
    try {
      const r = await post("install", JSON.stringify({ place: name.value.trim() || "hyperrig.local", user: user.value.trim(), password: word.value }));
      const said = await r.json().catch(() => ({}));
      word.value = "";                                    // whatever came of it, the password is not kept here
      if (!r.ok) { err.textContent = sentence(said.error) || "The install did not go through."; return; }
      is.place = said.place; is.keyed = !!said.keyed; err.textContent = "";
      document.getElementById("hrPiForm").hidden = true;
      if (typeof setLock === "function") setLock();
      show();
      if (typeof toast === "function") toast("HyperRig " + (said.version || "") + " is on the Raspberry Pi.", "ok");
      if (typeof connect === "function" && typeof S !== "undefined" && !S.connected && !S.connecting) connect();
    } catch (e) { word.value = ""; err.textContent = "The install did not go through."; } finally { for (const b of buttons) b.disabled = false; }
  }
  /* The box's own words speak of a pedal on a cable: with a Pi as the port they speak of the Pi. */
  function words() {
    const text = document.getElementById("lockTxt"), sub = document.getElementById("lockSub");
    if (!text || !sub || !is.place) return;
    if (text.textContent === "Pedal disconnected") text.textContent = "Raspberry Pi disconnected";
    if (sub.textContent === "Plug it in over USB and click Connect.") sub.textContent = "HyperRig on " + is.place + ": click Connect.";
  }
  async function choose() {
    const name = document.getElementById("hrPiName"), key = document.getElementById("hrPiKey"), err = document.getElementById("hrPiErr"), use = document.getElementById("hrPiUse");
    use.disabled = true; err.textContent = "Looking for it…";
    try {
      const r = await post("choose", JSON.stringify({ place: name.value.trim() || "hyperrig.local", key: key.value.trim() }));
      const said = await r.json().catch(() => ({}));
      if (!r.ok) { err.textContent = sentence(said.error) || "The Raspberry Pi could not be reached."; return; }
      is.place = said.place; is.keyed = !!said.keyed; key.value = ""; err.textContent = "";
      document.getElementById("hrPiForm").hidden = true;
      if (typeof setLock === "function") setLock();
      show();
      if (typeof connect === "function" && typeof S !== "undefined" && !S.connected && !S.connecting) connect();
    } catch (e) { err.textContent = "The Raspberry Pi could not be reached."; } finally { use.disabled = false; }
  }
  async function forget() {
    try { await post("forget"); } catch (e) {}
    is.place = ""; is.keyed = false;
    document.getElementById("hrPiForm").hidden = true;
    if (typeof setLock === "function") setLock();
    show();
  }
  /* The Pi's own settings, in the editor's: whether its sound card is used, which one, which of its two inputs is the
   * instrument, and the device whose MIDI input the pedal hears. They are the service's, not the pedal's: asked and said
   * through pi/service, kept on the Pi, and in force at once. As installed the sound is off, so that nothing is heard before
   * the person says so here. */
  const service = async line => {
    const r = await post("service", JSON.stringify({ line }));
    const said = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(sentence(said.error) || "The Raspberry Pi did not answer.");
    return String(said.answer || "");
  };
  const listOf = answer => answer.split(" ").slice(2).join(" ").split(";").filter(Boolean).map(one => { const at = one.indexOf("|"); return at > 0 ? [one.slice(0, at), one.slice(at + 1)] : [one, one]; });
  const sound = { is: null, busy: false };
  function soundParse(answer) {
    const m = /^HRPI sound (off|on|mute) card=(\S+) input=(left|right) playing=([01])(?: why=(.*))?$/.exec(answer);
    return m ? { state: m[1], card: m[2], input: m[3], playing: m[4] === "1", why: m[5] || "" } : null;
  }
  function midiParse(answer) {
    const m = /^HRPI midi (\S+) open=([01]) bytes=(\d+)(?: why=(.*))?$/.exec(answer);
    return m ? { device: m[1], open: m[2] === "1", bytes: +m[3], why: m[4] || "" } : null;
  }
  function options(select, list, chosen) {
    const all = list.some(([value]) => value === chosen) ? list : [[chosen, chosen], ...list];
    select.replaceChildren(...all.map(([value, name]) => el("option", { value, selected: value === chosen }, name === value ? value : name + " (" + value + ")")));
  }
  function soundShow() {
    const section = document.getElementById("hrPiSound");
    if (!section) return;
    section.hidden = !is.place || !sound.is;
    if (section.hidden) return;
    const s = sound.is;
    const press = (b, me) => { b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); b.disabled = sound.busy; };
    for (const b of section.querySelectorAll("[data-hrpisound]")) press(b, (b.dataset.hrpisound === "on") === (s.state !== "off"));
    for (const b of section.querySelectorAll("[data-hrpiinput]")) press(b, b.dataset.hrpiinput === s.input);
    options(section.querySelector("#hrPiCard"), s.cards, s.card);
    options(section.querySelector("#hrPiMidi"), [["off", "None"], ...s.midis], s.midi.device);
    section.querySelector("#hrPiCard").disabled = section.querySelector("#hrPiMidi").disabled = sound.busy;
    section.querySelector("#hrPiSoundSay").textContent = sound.busy ? "Asking the Raspberry Pi…"
      : s.state === "off" ? "The sound is off: nothing goes through the Raspberry Pi's card. Turn your amplifier or headphones down before you turn it on."
      : !s.playing ? "The card is not in use: " + (s.why || "it could not be opened") + "."
      : s.state === "mute" ? "The card runs with silent outputs, as a trial on the Raspberry Pi set it. Turn it off and on to hear it."
      : "On: the " + s.input + " input goes through the pedal's sound to both outputs." + (s.about ? " " + s.about : "");
    section.querySelector("#hrPiMidiSay").textContent = s.midi.device === "off" ? "" : s.midi.open ? "The pedal hears this MIDI input: presets, scenes and controllers, as over its own port."
      : "This MIDI input is not in use: " + (s.midi.why || "it could not be opened") + ".";
  }
  async function soundRead() {
    if (!is.place || sound.busy) return;
    try {
      const now = soundParse(await service("HRPI sound")), midi = midiParse(await service("HRPI midi"));
      if (!now || !midi) { sound.is = null; soundShow(); return; }
      const about = /^HRPI about version=\S+ blocks=(\d+) late=(\d+) again=(\d+) /.exec(await service("HRPI about").catch(() => ""));
      sound.is = { ...now, midi, cards: listOf(await service("HRPI cards")), midis: listOf(await service("HRPI midis")),
        about: about ? (+about[2] + +about[3] ? "It was held up " + (+about[2] + +about[3]) + " times since it started." : "It has not been held up since it started.") : "" };
    } catch (e) { sound.is = null; }
    soundShow();
  }
  async function soundSay(line, said) {
    if (sound.busy || !sound.is) return;
    sound.busy = true; soundShow();
    try {
      const answer = await service(line), now = soundParse(answer), midi = midiParse(answer);
      if (now) Object.assign(sound.is, now);
      if (midi) sound.is.midi = midi;
      if (typeof toast === "function" && now && now.state !== "off" && !now.playing) toast((now.why || "The card could not be opened") + ".", "err", { title: "The Raspberry Pi's sound card" });
      else if (typeof toast === "function" && said) toast(said, "ok");
    } catch (e) { if (typeof toast === "function") toast(e.message, "err"); } finally { sound.busy = false; soundShow(); }
  }
  function soundSection() {
    const drawer = document.getElementById("settings");
    if (!drawer || document.getElementById("hrPiSound")) return;
    const seg = (id, label, what, pairs) => el("div", { className: "row wrap" }, el("span", { id }, label),
      el("span", { className: "fseg", role: "group" }, ...pairs.map(([value, text]) => { const b = el("button", { type: "button" }, text); b.dataset[what] = value; return b; })));
    const section = el("section", { id: "hrPiSound", hidden: true },
      el("h3", {}, "Raspberry Pi"),
      seg("hrPiSoundL", "Sound card", "hrpisound", [["off", "Off"], ["on", "On"]]),
      el("label", { className: "spill" }, el("span", {}, "Card"), " ", el("select", { id: "hrPiCard" })),
      seg("hrPiInputL", "Instrument on", "hrpiinput", [["left", "Left input"], ["right", "Right input"]]),
      el("p", { className: "hrmsay", id: "hrPiSoundSay", role: "status" }),
      el("label", { className: "spill" }, el("span", {}, "MIDI input"), " ", el("select", { id: "hrPiMidi" })),
      el("p", { className: "hrmsay", id: "hrPiMidiSay", role: "status" }));
    for (const g of section.querySelectorAll(".fseg")) g.setAttribute("aria-labelledby", g.previousElementSibling.id);
    section.dataset.hrSettingsGroup = "connections";    // with the connections (product-settings.js), where a pedal has its ports
    const first = drawer.querySelector(".dbox > section");
    if (first) first.before(section); else (drawer.querySelector(".dbox") || drawer).append(section);
    const card = () => section.querySelector("#hrPiCard").value;
    for (const b of section.querySelectorAll("[data-hrpisound]")) b.onclick = () => {
      if (b.getAttribute("aria-pressed") === "true") return;
      void soundSay("HRPI sound " + b.dataset.hrpisound + " card=" + card() + " input=" + sound.is.input, b.dataset.hrpisound === "on" ? "The Raspberry Pi's sound is on." : "The Raspberry Pi's sound is off.");
    };
    for (const b of section.querySelectorAll("[data-hrpiinput]")) b.onclick = () => {
      if (b.getAttribute("aria-pressed") === "true") return;
      void soundSay("HRPI sound card=" + card() + " input=" + b.dataset.hrpiinput, "");        // on or off stays as the Pi has it
    };
    section.querySelector("#hrPiCard").onchange = () => void soundSay("HRPI sound card=" + card() + " input=" + sound.is.input, "");
    section.querySelector("#hrPiMidi").onchange = e => void soundSay("HRPI midi " + e.target.value, "");
    new MutationObserver(() => { if (drawer.classList.contains("on")) void soundRead(); }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
  }
  globalThis.hrPiSoundRead = soundRead;

  const begin = async () => {
    await asked;
    if (!is.here) return;
    soundSection();
    if (typeof setLock === "function") { const first = setLock; setLock = function () { first.apply(this, arguments); words(); }; }   // eslint-disable-line no-global-assign
    show();
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
