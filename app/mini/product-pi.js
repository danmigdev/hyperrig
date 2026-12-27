/* A HyperRig on a Raspberry Pi as the editor's port, in the desktop program.
 *
 * The page has no network. The desktop program holds the connection to the Pi and gives the page requests to its own origin:
 * pi/open, pi/write, pi/read and pi/close carry the pedal's lines; pi/status says which Pi is the port, if any; pi/choose takes a
 * name and, where the Pi asks for it, its key, and keeps them when HyperRig answers there; pi/forget goes back to a pedal;
 * pi/find lists the HyperRigs that answer on the networks the computer is in; pi/install puts HyperRig on a Pi; pi/service
 * asks the Pi's service itself, beside the pedal's lines: its sound card and its MIDI device.
 *
 * Here the first four are made into what the editor's serial transport wants of a port: open, a stream to read, a stream to
 * write, close. When a Pi is the port, it is the one the page is given when it asks for the pedal's, and the editor goes on
 * as with a pedal on a cable: the same lines, the same answers. Which device is the port is decided as a cable decides it,
 * with nothing to type: a pedal on USB first, else a Pi found on the network (ports, below); the header names the device and
 * its menu switches to another one found. Outside the desktop program nothing changes.
 *
 * In the Android app there is no desktop program, and the web view has no plain connections: the page reaches the Pi itself,
 * with a WebSocket to the service's next port (platform/rpi/tools/hr_service.c), and answers the requests above here (web,
 * below), with the same words. The Pi's name and key are kept in the app's own storage, which is the app's alone and is not
 * backed up. A page of this computer's own (http://localhost) does the same, for a trial. The app looks for Pis on the network
 * with a piece of its own (app/android, PiFindPlugin: the desktop program's "HRPI?"), so that Connect there takes a Pi that
 * answers as the desktop program does, and Bluetooth when none does; neither installs HyperRig on a Pi: the desktop program
 * does that. In the app the Pi is a port of the serial kind, which the web view has none of otherwise: the page's transport is
 * that one while a Pi is chosen, and Bluetooth again after. */
(() => {
  if (typeof navigator === "undefined" || typeof fetch !== "function" || location.hash === "#demo") return;
  const APP = !!(globalThis.Capacitor && globalThis.Capacitor.isNativePlatform && globalThis.Capacitor.isNativePlatform());
  const WEB = APP || /^http:\/\/(?:localhost|127\.0\.0\.1)(?::\d{1,5})?$/.test(location.origin);
  /* the app looks for Pis on the network itself (app/android: PiFindPlugin), as the desktop program does; a page of this computer cannot */
  const LOOKS = APP && typeof globalThis.Capacitor.isPluginAvailable === "function" && globalThis.Capacitor.isPluginAvailable("PiFind");
  if (!WEB && !navigator.serial) return;
  const sentence = text => (text ? text.charAt(0).toUpperCase() + text.slice(1) + "." : "");
  const web = WEB ? webSide() : null;
  const post = (what, body) => (web ? web.answer(what, body) : fetch("pi/" + what, { method: "POST", cache: "no-store", body }));
  /* here: the desktop program (or the app's side) answers; place: the Pi that is the port, or ""; last: the Pi used last */
  const is = { here: false, place: "", keyed: false, fixed: false, carries: "", last: "" };
  const asked = post("status").then(r => (r.ok ? r.json() : null)).then(s => {
    if (s) { is.here = true; is.place = is.last = typeof s.place === "string" ? s.place : ""; is.keyed = !!s.keyed; is.fixed = !!s.fixed; is.carries = typeof s.carries === "string" ? s.carries : ""; }
    serialKind();
  }).catch(() => {});

  /* The requests that the desktop program answers, answered in the page: with a WebSocket to the Pi's service, the key's mark
   * made with the browser's own cryptography. The same answers, as responses, so that everything below is as it is. */
  function webSide() {
    const KEPT = "hyperrig.pi.v1", PORT = 5155;
    const enc = new TextEncoder();
    const placeOf = text => {
      const m = /^([A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?)(?::(\d{1,5}))?$/.exec(typeof text === "string" ? text.trim() : "");
      if (!m || /\.\./.test(m[1])) return null;
      const port = m[2] === undefined ? PORT : Number(m[2]);
      return port >= 1 && port < 65535 ? { host: m[1], port } : null;
    };
    const labelOf = p => (p.port === PORT ? p.host : p.host + ":" + p.port);
    const keyOf = text => (typeof text === "string" && /^[0-9a-fA-F]{64}$/.test(text.trim()) ? text.trim().toLowerCase() : null);
    const kept = () => { try { const k = JSON.parse(localStorage.getItem(KEPT) || "null"); return k && placeOf(k.place) && (k.key === null || keyOf(k.key)) ? k : null; } catch (e) { return null; } };
    const keep = value => { try { if (value) localStorage.setItem(KEPT, JSON.stringify(value)); else localStorage.removeItem(KEPT); } catch (e) {} };
    const json = (value, status = 200) => new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json" } });
    const bytesOf = hex => new Uint8Array(hex.match(/../g).map(x => parseInt(x, 16)));
    async function markOf(key, nonce) {
      const k = await crypto.subtle.importKey("raw", bytesOf(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
      const what = enc.encode("hyperrig-pi-1"), n = bytesOf(nonce), all = new Uint8Array(what.length + n.length);
      all.set(what); all.set(n, what.length);
      return [...new Uint8Array(await crypto.subtle.sign("HMAC", k, all))].map(b => b.toString(16).padStart(2, "0")).join("");
    }
    /* A visit: the WebSocket open and the greeting answered; hello "HRPI" asks for the pedal's console, "HRPS" for the service's
     * own lines. Resolves with the socket and what came behind the word that it was taken. */
    function visit(place, key, hello) {
      return new Promise((yes, no) => {
        let ws;
        try { ws = new WebSocket("ws://" + place.host + ":" + (place.port + 1) + "/hyperrig"); } catch (e) { no(new Error("the Raspberry Pi could not be reached")); return; }
        ws.binaryType = "arraybuffer";
        let got = new Uint8Array(0), step = 0, over = false, lane = Promise.resolve();
        const fail = text => { if (over) return; over = true; clearTimeout(timer); try { ws.close(); } catch (e) {} no(new Error(text)); };
        const timer = setTimeout(() => fail("the Raspberry Pi did not answer"), 6000);
        const through = () => { over = true; clearTimeout(timer); ws.onmessage = ws.onclose = ws.onerror = null; yes({ ws, rest: got }); };
        ws.onerror = () => fail(step ? "the link to the Raspberry Pi broke" : "the Raspberry Pi could not be reached: its name or address, or HyperRig on it");
        ws.onclose = () => fail("the Raspberry Pi ended the connection");
        const line = async text => {
          const words = text.split(/\s+/);
          if (step === 0 && text === "HRPI 0") {
            if (hello === "HRPI") return through();
            step = 1; ws.send(enc.encode("HRPS\n"));
          } else if (step === 0 && words.length === 3 && words[0] === "HRPI" && words[1] === "1" && /^[0-9a-f]{32}$/.test(words[2])) {
            if (!key) return fail("this Raspberry Pi wants its key");
            step = 1; ws.send(enc.encode(hello + " " + await markOf(key, words[2]) + "\n"));
          } else if (step === 1 && text === hello + " ok") return through();
          else if (step === 1 && text === "HRPI no") return fail("the key is not this Raspberry Pi's");
          else return fail(text === "ERR busy" ? "the Raspberry Pi is in use by another editor" : step === 1 && hello === "HRPS" ? "the HyperRig on this Raspberry Pi is an older one: install it again from the desktop program" : "what answers there is no HyperRig");
        };
        ws.onmessage = m => {
          const piece = new Uint8Array(m.data), all = new Uint8Array(got.length + piece.length);
          all.set(got); all.set(piece, got.length); got = all;
          lane = lane.then(async () => {
            for (let at; !over && (at = got.indexOf(10)) >= 0;) {
              const text = new TextDecoder().decode(got.subarray(0, at)).trim();
              got = got.subarray(at + 1);
              await line(text);
            }
            if (!over && got.length > 256) fail("what answers there is no HyperRig");
          });
        };
      });
    }
    /* The key, for the code of the minute that an editor which is in opened (app/desktop/pi.js, pair): null when the Pi asks
     * for none. */
    const codeOf = text => (typeof text === "string" && /^\d{3} ?\d{3}$/.test(text.trim()) ? text.trim().replace(" ", "") : null);
    function paired(place, code) {
      return new Promise((yes, no) => {
        let ws;
        try { ws = new WebSocket("ws://" + place.host + ":" + (place.port + 1) + "/hyperrig"); } catch (e) { no(new Error("the Raspberry Pi could not be reached")); return; }
        ws.binaryType = "arraybuffer";
        let got = "", step = 0, over = false;
        const end = (error, key) => { if (over) return; over = true; clearTimeout(timer); ws.onmessage = ws.onclose = ws.onerror = null; try { ws.close(); } catch (e) {} if (error) no(new Error(error)); else yes(key); };
        const timer = setTimeout(() => end("the Raspberry Pi did not answer"), 6000);
        ws.onerror = () => end("the Raspberry Pi could not be reached: its name or address, or HyperRig on it");
        ws.onclose = () => end(step ? "the code is not right, or its minute is over" : "the Raspberry Pi ended the connection");
        ws.onmessage = m => {
          got += new TextDecoder().decode(new Uint8Array(m.data));
          for (let at; !over && (at = got.indexOf("\n")) >= 0;) {
            const text = got.slice(0, at).trim(), words = text.split(/\s+/);
            got = got.slice(at + 1);
            if (step === 0 && text === "HRPI 0") end(null, null);
            else if (step === 0 && words.length === 3 && words[0] === "HRPI" && words[1] === "1" && /^[0-9a-f]{32}$/.test(words[2])) { step = 1; ws.send(enc.encode("HRPC " + code + "\n")); }
            else if (step === 1 && /^HRPC [0-9a-f]{64}$/.test(text)) end(null, text.slice(5));
            else if (step === 1 && text === "HRPI no") end("the code is not right, or its minute is over");
            else end(text === "ERR busy" ? "the Raspberry Pi is in use by another editor" : "what answers there is no HyperRig");
          }
        };
      });
    }
    /* One line for the service itself, and its one line of answer. Only the lines the desktop program would send (app/desktop/pi.js). */
    const ASKS = [/^HRPI (?:about|midis|midi|pair|links|voices)$/, /^HRPI link (?:[12]?[0-9]) (?:-1|[0-3]) (?:-1|[12]?[0-9])$/,/^HRPI sound(?: input=(?:left|right|stereo))?$/,
      /^HRPI midi (?:off|(?:hw|plughw):[A-Za-z0-9_,-]{1,32})$/, /^HRPI lines(?: [12])?(?: out=(?:mix|split))?$/,
      /^HRPI setup(?: (?:guitar|voice|both|shared|out=mix|out=split))?$/, /^HRPI level [12] (?:0|-(?:[1-9]|[12][0-9]|30)) [01]$/,
      /^HRPI inputtrim(?: (?:0|[1-9]|1[0-2]|-(?:[1-9]|[12][0-9]|30)))?$/, /^HRPI inputpeak$/,
      /^HRPI (?:slots|recent|clear|keep) [12]$/, /^HRPI protect [12] [01]$/, /^HRPI (?:target|actions) [12] (?:[12]?[0-9])$/,
      /^HRPI action [12] (?:[12]?[0-9]) (?:-1|[0-7])(?: (?:-|(?:[12]?[0-9]) (?:-1|[0-7]) [01](?: (?:0|[1-9][0-9]?|1[0-9]{2}|20[0-3]):[a-z0-9_]{1,23}:(?:-1:[01]|[0-6]:-?(?:0|[1-9][0-9]{0,4}))){0,8}))?$/,
      /^HRPI cbegin (?:[0-9]|1[0-4]) [1-9][0-9]{1,3} [!-&(-~](?:[ -&(-~]{0,21}[!-&(-~])?$/, /^HRPI cb (?:0|[1-9][0-9]{0,3}) (?:[0-9a-f]{2}){1,480}$/, /^HRPI cend [0-9a-f]{8}$/,
      /^HRPI (?:look [12]|names)$/, /^HRPI name [12] (?:-|[A-Za-z0-9._-](?:[A-Za-z0-9 ._-]{0,14}[A-Za-z0-9._-])?)$/];
    async function ask(k, line) {
      const { ws, rest } = await visit(placeOf(k.place), k.key, "HRPS");
      return new Promise((yes, no) => {
        let got = new TextDecoder().decode(rest);
        const end = (error, text) => { clearTimeout(timer); ws.onmessage = ws.onclose = ws.onerror = null; try { ws.close(); } catch (e) {} if (error) no(new Error(error)); else yes(text); };
        const timer = setTimeout(() => end("the Raspberry Pi did not answer"), 6000);
        const look = () => {
          const at = got.indexOf("\n");
          if (at < 0) return;
          const text = got.slice(0, at).trim();
          if (/^HRPI ERR /.test(text)) end("the Raspberry Pi does not take that");
          else if (/^HRPI [a-z]+(?: [\x20-\x7e]*)?$/.test(text) && text.length <= 900) end(null, text);
          else end("what answers there is no HyperRig");
        };
        ws.onmessage = m => { got += new TextDecoder().decode(new Uint8Array(m.data)); look(); };
        ws.onclose = () => end("the Raspberry Pi ended the connection");
        ws.onerror = () => end("the link to the Raspberry Pi broke");
        ws.send(enc.encode(line + "\n"));
        look();
      });
    }
    async function answer(what, body) {
      let said = {};
      if (typeof body === "string") try { said = JSON.parse(body); } catch (e) { said = {}; }
      const k = kept();
      try {
        if (what === "status") return json({ place: k ? k.place : "", keyed: !!(k && k.key), fixed: false, carries: "", web: true });
        if (what === "choose") {
          const place = placeOf(said.place), code = codeOf(said.key);
          if (!place) return json({ error: "that is no name or address of a Raspberry Pi" }, 400);
          const same = said.same === true && k && placeOf(k.place).host === place.host ? k.key : null;     // the other line of the same Pi
          const key = same || (code ? await paired(place, code) : said.key ? keyOf(said.key) : null);
          if (said.key && !code && !key) return json({ error: "the key is 64 digits and the letters a to f, or the code six digits" }, 400);
          const { ws } = await visit(place, key, "HRPI");
          try { ws.close(); } catch (e) {}
          keep({ place: labelOf(place), key });
          return json({ place: labelOf(place), keyed: !!key });
        }
        if (what === "forget") { keep(null); return new Response(null, { status: 204 }); }
        if (what === "find") {
          /* the app looks with its own piece (PiFindPlugin): the networks' machines, and the Pi it used last by its address */
          if (!LOOKS) return json({ found: [], web: true });
          const last = k ? placeOf(k.place) : null, to = last && /^\d{1,3}(?:\.\d{1,3}){3}$/.test(last.host) ? [last.host] : [];
          const said = await globalThis.Capacitor.Plugins.PiFind.find({ wait: 1200, to });
          const found = (said && Array.isArray(said.found) ? said.found : []).filter(one => one && placeOf(one.place)).slice(0, 16)
            .map(one => ({ place: labelOf(placeOf(one.place)), address: String(one.address || ""), keyed: !!one.keyed, version: String(one.version || ""), name: String(one.name || "") }));
          return json({ found });
        }
        if (what === "install") return json({ error: "HyperRig is put on a Raspberry Pi from the desktop program" }, 409);
        if (!k) return new Response("", { status: 404 });
        if (what === "service") {
          if (!ASKS.some(r => r.test(said.line || ""))) return json({ error: "no such line for the service" }, 400);
          return json({ answer: await ask(k, said.line) });
        }
      } catch (e) { return json({ error: e.message || "the link to the Raspberry Pi failed" }, 502); }
      return new Response("", { status: 404 });
    }
    /* The port itself: the WebSocket's messages are what the port reads, and what is written goes in messages. */
    async function open(port) {
      const k = kept();
      if (!k) throw Object.assign(new Error("No Raspberry Pi is chosen."), { name: "NotFoundError" });
      let opened;
      try { opened = await visit(placeOf(k.place), k.key, "HRPI"); } catch (e) { throw Object.assign(new Error(sentence(e.message)), { name: "NetworkError" }); }
      const { ws, rest } = opened;
      port.ws = ws;
      port.readable = new ReadableStream({
        start(control) {
          if (rest.length) control.enqueue(rest);
          ws.onmessage = m => control.enqueue(new Uint8Array(m.data));
          ws.onclose = () => { try { control.close(); } catch (e) {} };            // the link is over: the editor sees its port close
          ws.onerror = () => {};
        },
        cancel() { try { ws.close(); } catch (e) {} },
      });
      port.writable = new WritableStream({
        write(piece) {
          if (ws.readyState !== WebSocket.OPEN) throw Object.assign(new Error("The link to the Raspberry Pi ended."), { name: "NetworkError" });
          ws.send(piece);
        },
      });
    }
    return { answer, open };
  }
  /* In the app the web view has no serial ports: while a Pi is chosen it has the Pi's, and the page's transport is that kind. */
  const SERIAL_OF_OWN = !navigator.serial;
  const fakeSerial = { requestPort: async () => { throw new DOMException("No port is chosen.", "NotFoundError"); }, getPorts: async () => [], addEventListener() {}, removeEventListener() {} };
  if (SERIAL_OF_OWN) Object.defineProperty(navigator, "serial", { configurable: true, value: fakeSerial });
  function serialKind() {
    if (!SERIAL_OF_OWN) return;
    if (is.place) Object.defineProperty(navigator, "serial", { configurable: true, value: fakeSerial });
    else delete navigator.serial;
    try {                                               // the page's own transports, which its script has as constants
      if (APP && typeof Pedal !== "undefined" && typeof S !== "undefined" && !S.connected && !S.connecting)
        Pedal.tr = is.place ? SerialTransport : BleTransport;    // eslint-disable-line no-undef
    } catch (e) {}
  }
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
      if (web) {
        try { return await web.open(this); } catch (e) {
          /* in the app as on the desktop: a Pi that is not there is looked for again the next time, and Bluetooth is there too */
          if (LOOKS && !piByHand) { is.place = ""; show(); }
          throw e;
        }
      }
      const r = await post("open");
      if (!r.ok) {
        /* the Pi is not there (switched off, another network): the next time the page asks for a port, the editor looks again */
        if (!is.fixed && !piByHand) { is.place = ""; show(); }
        throw await failure(r, "The Raspberry Pi could not be reached.");
      }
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
      if (web) { try { if (this.ws) this.ws.close(); } catch (e) {} this.ws = null; return; }
      try { await post("close"); } catch (e) {}
    },
  };
  const own = { requestPort: navigator.serial.requestPort.bind(navigator.serial), getPorts: navigator.serial.getPorts.bind(navigator.serial) };
  /* Which device is the port, decided as a cable decides it, with nothing to type: a pedal on USB comes first; with none, a
   * HyperRig on a Raspberry Pi of this network, the one this editor used last when it is there, else the first that answers
   * (a Pi's first line before its second). The desktop program looks (pi/find) when the page asks for a port and has none, at
   * most once in a few seconds; a Pi that asks for a key (setup.sh key on) is taken only with the key this editor kept for it. A
   * Pi chosen in the header's menu stays the port with a pedal on the cable too, until the pedal is chosen there. In the app a
   * pedal is reached over Bluetooth, which cannot be known without a search of its own: there Connect looks for a Pi first (the
   * one used last, else the first that answers) and goes to Bluetooth when none answers, unless the person chose a pedal (in the
   * box or in the header's menu: kept until a Pi is chosen again). */
  const look = { at: 0, busy: null, found: [], pedal: false, none: false };
  let piByHand = false;
  const PEDAL_KEPT = "hyperrig.pi.pedal";
  const pedalChosen = value => { try { if (value === undefined) return localStorage.getItem(PEDAL_KEPT) === "1"; if (value) localStorage.setItem(PEDAL_KEPT, "1"); else localStorage.removeItem(PEDAL_KEPT); } catch (e) {} return !!value; };
  async function use(place) {
    try {
      const r = await post("choose", JSON.stringify({ place }));
      if (!r.ok) return false;
      const said = await r.json();
      is.place = said.place; is.keyed = !!said.keyed; is.last = said.place;
      if (web) pedalChosen(false);
      serialKind();
      show();
      return true;
    } catch (e) { return false; }
  }
  /* The HyperRigs that answer on this computer's networks, and whether a pedal is on the cable: for the choice below and the menu. */
  async function refresh() {
    let found = [];
    try { const r = await post("find"); if (r.ok) found = (await r.json()).found || []; } catch (e) { found = []; }
    look.at = Date.now();
    look.found = found.filter(one => one && typeof one.place === "string");
    try { look.pedal = (await own.getPorts()).length > 0; } catch (e) {}
  }
  async function lookForPi(force) {
    if ((web && !LOOKS) || !is.here || is.fixed) return false;
    if (look.busy) return look.busy;
    if (!force && Date.now() - look.at < 4000) return false;
    look.busy = (async () => {
      await refresh();
      if (look.pedal && !piByHand) return false;        // a pedal on the cable comes first
      const rank = one => (one.place === is.last ? 0 : 2) + (/:\d+$/.test(one.place) ? 1 : 0);
      for (const one of [...look.found].sort((a, b) => rank(a) - rank(b))) if (await use(one.place)) { look.none = false; return true; }
      look.none = true;
      return false;
    })();
    try { return await look.busy; } finally { look.busy = null; }
  }
  async function ports() {
    await asked;
    if (web || is.fixed) return is.place ? [port] : own.getPorts();
    const mine = await own.getPorts();
    look.pedal = mine.length > 0;
    if (mine.length && !(piByHand && is.place)) {
      if (is.place) { is.place = ""; serialKind(); show(); }
      return mine;
    }
    if (is.place) return [port];
    return (await lookForPi(false)) ? [port] : [];
  }
  Object.defineProperty(navigator.serial, "requestPort", { configurable: true, value: async options => { const got = await ports(); return got[0] === port ? port : own.requestPort(options); } });
  Object.defineProperty(navigator.serial, "getPorts", { configurable: true, value: ports });
  /* The device the person chose in the header's menu: a Pi by its place, or "" for the pedal on the cable. */
  async function switchTo(place) {
    if (typeof S !== "undefined" && S.connected && typeof connect === "function") await connect();          // the one in use is let go
    piByHand = !!place;
    if (place) {
      if (!(await use(place))) { if (typeof toast === "function") toast("The Raspberry Pi " + place + " did not answer.", "err"); return; }
    } else if (web) {                                   // the app: the pedal over Bluetooth, kept as the choice until a Pi is chosen
      try { await post("forget"); } catch (e) {}
      pedalChosen(true);
      is.place = ""; serialKind(); show();
    } else { is.place = ""; serialKind(); show(); }
    if (typeof connect === "function" && typeof S !== "undefined" && !S.connected && !S.connecting) connect();
  }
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
  function show() {
    only();
    if (!is.place) { sound.is = null; soundShow(); }
    const box = document.querySelector(".lockbox");
    if (!box || !is.here) return;
    let mine = document.getElementById("hrPi");
    if (!mine) {
      const field = "width:100%;box-sizing:border-box;margin:4px 0;padding:6px 8px;background:transparent;color:inherit;border:1px solid currentColor;border-radius:6px;font:inherit";
      mine = el("div", { id: "hrPi", className: "locksub" },
        el("span", { id: "hrPiSay" }), " ",
        el("button", { id: "hrPiGo", type: "button", className: "btn mini", onclick: () => { const f = document.getElementById("hrPiForm"); f.hidden = !f.hidden; if (!f.hidden) { document.getElementById("hrPiName").focus(); if (web) find(); } } }),
        el("div", { id: "hrPiForm", hidden: true },
          el("div", { id: "hrPiFound", role: "status" }),
          el("input", { id: "hrPiName", type: "text", spellcheck: false, autocomplete: "off", placeholder: "hyperrig.local", title: "The name or the address of the Raspberry Pi on this network" }),
          el("input", { id: "hrPiKey", type: "password", spellcheck: false, autocomplete: "off", placeholder: "Its key, or the code that another editor shows",
            title: "The key that was made when HyperRig was installed on the Raspberry Pi (64 digits and letters), or the six digits that an editor connected to it shows under Settings, Connections, Raspberry Pi, Let a device in" }),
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
    mine.querySelector("#hrPiSay").textContent = is.place ? "HyperRig on a Raspberry Pi: " + is.place + "." : "";
    const go = mine.querySelector("#hrPiGo");
    if (web) {                                          // a Pi by its name, and its key or code where it asks for one
      /* the app finds a Pi by itself: the name by hand only when none answered (a network that lets no datagram to all through) */
      go.textContent = is.place ? "Change" : LOOKS ? "Type the Raspberry Pi's address…" : "Connect to a Raspberry Pi";
      go.hidden = is.fixed || (LOOKS && !is.place && !look.none);
      mine.querySelector("#hrPiNo").hidden = !is.place;
    } else {                                            // the desktop program finds a Pi by itself: here only HyperRig is put on one
      go.textContent = "Install HyperRig on a Raspberry Pi…";
      go.hidden = is.fixed || !is.carries;
      for (const id of ["hrPiFound", "hrPiKey", "hrPiUse", "hrPiNo"]) mine.querySelector("#" + id).hidden = true;
    }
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
    let found = [], looked = true;
    try { const r = await post("find"); if (r.ok) { const said = await r.json(); found = said.found || []; looked = !said.web; } } catch (e) { found = []; }
    finding = false;
    if (!looked) {                                       // a web view cannot look: the desktop program finds the Pi and shows its address
      box.textContent = "Type the Raspberry Pi's name (hyperrig.local) or its address on this network, for example 192.168.1.99: the desktop program shows it when it finds the Pi.";
      return;
    }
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
      serialKind();
      document.getElementById("hrPiForm").hidden = true;
      if (typeof setLock === "function") setLock();
      show();
      if (typeof toast === "function") toast("HyperRig " + (said.version || "") + " is on the Raspberry Pi.", "ok");
      if (typeof connect === "function" && typeof S !== "undefined" && !S.connected && !S.connecting) connect();
    } catch (e) { word.value = ""; err.textContent = "The install did not go through."; } finally { for (const b of buttons) b.disabled = false; }
  }
  /* The box's own words speak of a pedal on a cable: with a Pi as the port they speak of the Pi, and in the desktop program, which
   * finds either, of both. */
  function words() {
    const text = document.getElementById("lockTxt"), sub = document.getElementById("lockSub");
    if (!text || !sub || text.textContent !== "Pedal disconnected") return;
    if (is.place) {
      text.textContent = "Raspberry Pi disconnected";
      sub.textContent = "HyperRig on " + is.place + ": " + (APP ? "tap" : "click") + " Connect.";
    } else if (!web && sub.textContent === "Plug it in over USB and click Connect.") {
      text.textContent = "Not connected";
      sub.textContent = "Plug the pedal in over USB, or switch on the Raspberry Pi on this network, and click Connect.";
    } else if (LOOKS && sub.textContent === "Switch the pedal on, keep it near and tap Connect (Bluetooth).") {
      text.textContent = "Not connected";
      sub.textContent = pedalChosen() ? "Switch the pedal on, keep it near and tap Connect (Bluetooth)."
        : "Switch on the pedal (keep it near) or the Raspberry Pi on this Wi-Fi, and tap Connect.";
    }
  }
  async function choose() {
    const name = document.getElementById("hrPiName"), key = document.getElementById("hrPiKey"), err = document.getElementById("hrPiErr"), use = document.getElementById("hrPiUse");
    use.disabled = true; err.textContent = "Looking for it…";
    try {
      const r = await post("choose", JSON.stringify({ place: name.value.trim() || "hyperrig.local", key: key.value.trim() }));
      const said = await r.json().catch(() => ({}));
      if (!r.ok) { err.textContent = sentence(said.error) || "The Raspberry Pi could not be reached."; return; }
      is.place = said.place; is.keyed = !!said.keyed; key.value = ""; err.textContent = "";
      serialKind();
      document.getElementById("hrPiForm").hidden = true;
      if (typeof setLock === "function") setLock();
      show();
      if (typeof connect === "function" && typeof S !== "undefined" && !S.connected && !S.connecting) connect();
    } catch (e) { err.textContent = "The Raspberry Pi could not be reached."; } finally { use.disabled = false; }
  }
  async function forget() {
    try { await post("forget"); } catch (e) {}
    if (web) pedalChosen(true);
    is.place = ""; is.keyed = false;
    serialKind();
    document.getElementById("hrPiForm").hidden = true;
    if (typeof setLock === "function") setLock();
    show();
  }
  /* The Pi's own settings, in the editor's: its lines, which of its two inputs is the instrument (line 1's), and the MIDI
   * device that the pedal hears and sends to. They are the service's, not the pedal's: asked and said through pi/service, kept
   * on the Pi, and in force at once. The sound is always on, on the Pisound: the editor says whether the card plays, and
   * neither turns it off nor chooses another card. */
  const service = async line => {
    const r = await post("service", JSON.stringify({ line }));
    const said = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(sentence(said.error) || "The Raspberry Pi did not answer.");
    return String(said.answer || "");
  };
  const listOf = answer => answer.split(" ").slice(2).join(" ").split(";").filter(Boolean).map(one => { const at = one.indexOf("|"); return at > 0 ? [one.slice(0, at), one.slice(at + 1)] : [one, one]; });
  const sound = { is: null, busy: false, names: ["", ""], read: 0, stereo: false, view: "both", update: 0 };
  globalThis.hrPiSplitInput = () => sound.stereo;
  const instruments = ["guitar", "voice"];
  const setupOk = () => !!sound.is?.setup;
  globalThis.hrPiSetupOk = setupOk;
  globalThis.hrPiActions = () => !!sound.is?.actions;
  globalThis.hrPiInputTrim = () => sound.is?.inputTrim;
  const routing = () => {
    const s = sound.is, setup = s?.setup;
    const active = setup?.mode || (s?.lines?.count === 2 ? "both" : "guitar");
    const view = active === "both" ? sound.view : active === "voice" ? "voice" : "guitar";
    return { active, view, input: s?.input || "left", out: s?.lines?.out || "mix", levels: setup?.levels || [] };
  };
  globalThis.hrPiRouting = routing;
  globalThis.hrPiBothActive = () => routing().active === "both";
  function setupParse(answer) {
    const m = /^HRPI setup (guitar|voice|both|shared) out=(mix|split) input=(left|right|stereo) lines=([12]) g=(-?\d+),([01]) v=(-?\d+),([01])$/.exec(answer);
    if (!m) return null;
    return { mode: m[1], out: m[2], input: m[3], count: +m[4],
      levels: [5, 7].map(i => ({ db: +m[i], mute: m[i + 1] === "1" })) };
  }
  function applySetup(s, setup) {
    if (!setup) return;
    s.setup = setup;
    s.input = setup.input;
    s.lines = { count: setup.count, line: s.lines?.line || 1, out: setup.out, why: "" };
  }
  function redrawRows() {
    if (typeof hrLinesShow === "function") hrLinesShow();
    if (typeof hrTwinRedraw === "function") hrTwinRedraw();
  }
  globalThis.hrLinesView = view => {
    if (view !== "both" && !instruments.includes(view)) return;
    sound.view = view;
    const select = document.getElementById("hrPiView");
    if (select) select.value = view;
    redrawRows();
  };
  function chooseView(view) {
    hrLinesView(view);
    if (typeof hrTwinView === "function") hrTwinView(view);
  }
  /* The other editor, or a phone, can change the mix. Keep these reads independent of the MIDI device scan. */
  async function updateSetup(command) {
    if (!setupOk() || !is.place || sound.busy) return;
    const current = sound.is, generation = ++sound.update;
    const next = setupParse(await service(command));
    if (current !== sound.is || generation !== sound.update || sound.busy) return;
    if (!next) throw new Error("The Raspberry Pi did not accept the audio settings.");
    if (JSON.stringify(next) === JSON.stringify(current.setup)) return;
    const changed = current.setup.mode !== next.mode;
    applySetup(current, next);
    if (changed) sound.view = "both";
    soundShow();
    redrawRows();
  }
  /* Phone and web editors have just one console. Follow the active instrument
   * once after connecting. A declined switch must leave a way to retry. */
  const otherActive = () => setupOk() && typeof hrTwinView !== "function" && !hrPiBothActive()
    && sound.is.lines.count === 2 && instruments[sound.is.lines.line - 1] !== routing().view;
  let followed = false;
  globalThis.hrPiSyncSetup = async () => {
    try { await updateSetup("HRPI setup"); } catch (e) { return; }
    if (!otherActive()) { followed = false; return; }
    if (sound.busy || followed || typeof S === "undefined" || !S.connected || S.connecting) return;
    followed = true;
    document.getElementById("hrPiOther")?.click();
  };
  globalThis.hrPiLevel = (line, db, mute) => updateSetup("HRPI level " + line + " " + db + " " + (mute ? 1 : 0));
  /* the lines' names: "HRPI names 'NAME1' 'NAME2'" (hr_service.c, "a line's chain at a glance"); a name as the service takes it */
  const NAME_OK = /^[A-Za-z0-9._-](?:[A-Za-z0-9 ._-]{0,14}[A-Za-z0-9._-])?$/;
  function namesParse(answer) {
    const m = /^HRPI names '([^']*)' '([^']*)'$/.exec(answer);
    return m ? [m[1], m[2]] : null;
  }
  /* The other line: the same Pi on the other line's port (two behind line 1's), with the key this editor has for it. LINE is the one
   * this editor edits now. Changes this editor has not saved stay on the Pi, in the line's preset as it plays, but the editor no
   * longer has them to remind of when it comes back: it asks first. NAMES: the lines' names, where they have some. Resolves false
   * when nothing was done. */
  async function otherLine(line, names = sound.names) {
    const here = /^(.*?)(?::(\d+))?$/.exec(is.place);
    if (!is.place || !here || (line !== 1 && line !== 2)) return false;
    const named = k => (names && names[k - 1] ? names[k - 1] + " (line " + k + ")" : "line " + k), other = 3 - line;
    if (typeof edCount === "function" && edCount() > 0 && typeof uiConfirm === "function" && !await uiConfirm({ title: "Changes not saved",
      body: sentence(named(line)).slice(0, -1) + " has changes that are not saved. They stay on the Raspberry Pi as they play now, but this editor will not remind you of them when you come back to " + named(line) + ". Save them first to keep them in the preset.",
      okLabel: "Edit " + (names && names[other - 1] ? names[other - 1] : "line " + other) })) return false;
    const port = (here[2] ? +here[2] : 5155) + (line === 1 ? 2 : -2), place = here[1] + (port === 5155 ? "" : ":" + port);
    const r = await post("choose", JSON.stringify({ place, same: true }));
    const said = await r.json().catch(() => ({}));
    if (said.cancelled) return false;
    if (!r.ok) throw new Error(sentence(said.error) || "The other line could not be reached.");
    if (typeof S !== "undefined" && S.connected && typeof Pedal !== "undefined") { await Pedal.disconnect(); if (typeof onDisconnected === "function") onDisconnected(); }
    if (typeof S !== "undefined") S.sel = null;            // a block of this line is not one of the other's
    is.place = said.place; is.keyed = !!said.keyed;
    serialKind();
    if (typeof setLock === "function") setLock();
    show();
    if (typeof toast === "function") toast("Editing " + named(other) + " of the Raspberry Pi.", "ok");
    if (typeof connect === "function" && typeof S !== "undefined" && !S.connected && !S.connecting) connect();
    return true;
  }
  globalThis.hrPiOtherLine = otherLine;
  /* a line for the Pi's service, beside the console (product-lines.js) */
  globalThis.hrPiService = line => service(line);
  function soundParse(answer) {
    const m = /^HRPI sound (off|on|mute) card=(\S+) input=(left|right|stereo) playing=([01])(?: why=(.*))?$/.exec(answer);
    return m ? { state: m[1], card: m[2], input: m[3], playing: m[4] === "1", why: m[5] || "" } : null;
  }
  function linesParse(answer) {
    const m = /^HRPI lines ([12]) out=(mix|split) line=([12])(?: why=(.*))?$/.exec(answer);
    return m ? { count: +m[1], out: m[2], line: +m[3], why: m[4] || "" } : null;
  }
  function midiParse(answer) {
    const m = /^HRPI midi (\S+) open=([01]) bytes=(\d+)(?: out=([01]) sent=(\d+))?(?: why=(.*))?$/.exec(answer);
    return m ? { device: m[1], open: m[2] === "1", bytes: +m[3], out: m[4] === "1", sent: +(m[5] || 0), why: m[6] || "" } : null;
  }
  function options(select, list, chosen) {
    const all = list.some(([value]) => value === chosen) ? list : [[chosen, chosen], ...list];
    select.replaceChildren(...all.map(([value, name]) => el("option", { value, selected: value === chosen }, name === value ? value : name + " (" + value + ")")));
  }
  function soundShow() {
    const section = document.getElementById("hrPiSound");
    if (!section) return;
    section.hidden = !is.place || !sound.is;
    const s = sound.is;
    const single = !section.hidden && (!s.lines || s.lines.count === 1);
    const board = document.getElementById("hrPiSource");
    if (board) board.hidden = section.hidden || !S.connected;
    const stereo = !section.hidden && s.input === "stereo" && (single || s.lines.line === 1);
    if (stereo !== sound.stereo) {
      sound.stereo = stereo;
      const editor = document.getElementById("editor");
      if (editor) editor.dataset.id = "";
      if (typeof render === "function" && typeof S !== "undefined" && S.connected) render(true);
    }
    if (section.hidden) return;
    const press = (b, me) => { b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); b.disabled = sound.busy; };
    const lines = s.lines || { count: 1, out: "mix", line: 1, why: "" };
    const { active, view } = routing();
    const follow = board.querySelector("#hrPiFollow");
    follow.hidden = !otherActive();
    follow.disabled = sound.busy;
    follow.textContent = view === "voice" ? "Open active Voice presets" : "Open active Guitar rigs";
    for (const select of document.querySelectorAll("[data-hrsetup]")) {
      select.closest("label").hidden = !setupOk();
      select.querySelector('[value="shared"]').hidden = !s.splitInput;
      select.value = active;
      select.disabled = sound.busy;
    }
    const source = section.querySelector("#hrPiInput");
    source.closest("label").hidden = !!s.setup && active === "shared";
    source.querySelector('[value="stereo"]').hidden = setupOk() || !s.splitInput || !single;
    source.value = active === "voice" ? (s.input === "left" ? "right" : "left") : s.input;
    source.disabled = sound.busy;
    const layout = board.querySelector("#hrPiView");
    layout.closest("label").hidden = active !== "both" || typeof hrTwinView !== "function";
    layout.value = view;
    const outputs = board.querySelector("#hrPiOutputs");
    outputs.closest("label").hidden = !s.setup || active === "shared";
    outputs.value = lines.out;
    outputs.disabled = sound.busy;
    const legacy = board.querySelector("#hrPiLegacy");
    legacy.hidden = setupOk() || !s.lines;
    legacy.value = String(lines.count);
    legacy.disabled = sound.busy;
    board.querySelector("#hrPiUpdate").hidden = setupOk();
    section.querySelector("#hrPiLinesL").parentElement.hidden = setupOk() || !s.lines;
    for (const b of section.querySelectorAll("[data-hrpilines]")) press(b, +b.dataset.hrpilines === lines.count);
    for (const b of section.querySelectorAll("[data-hrpiout]")) press(b, b.dataset.hrpiout === lines.out);
    section.querySelector("#hrPiInputL").textContent = active === "voice" ? "Voice input" : setupOk() ? "Guitar input" : single ? "Input" : "Line 1 on";
    section.querySelector("#hrPiOutRow").hidden = setupOk() ? active === "shared" : single;
    section.querySelector("#hrPiNames").hidden = active !== "both" || !s.named;
    for (const k of [1, 2]) {
      const field = section.querySelector("#hrPiName" + k);
      if (document.activeElement !== field) { field.value = sound.names[k - 1]; field.dataset.was = sound.names[k - 1]; }
      field.disabled = sound.busy;
    }
    section.querySelector("#hrPiOther").hidden = active !== "both";
    section.querySelector("#hrPiOther").textContent = "Edit line " + (3 - lines.line);
    section.querySelector("#hrPiOther").disabled = sound.busy;
    /* a device is let in with a code only by a Pi that asks for a key (setup.sh key on): as installed it takes any editor */
    section.querySelector("#hrPiPair").parentElement.hidden = section.querySelector("#hrPiPairSay").hidden = !is.keyed;
    section.querySelector("#hrPiLinesSay").textContent = lines.why ? "Line 2 is not there: " + lines.why + "."
      : s.input === "stereo" ? "Left feeds A and right feeds B. Both branches share a preset and meet before the rest of the chain."
      : setupOk() && active !== "both" ? (active === "voice" ? "Only the vocal library is playing." : "Only the guitar library is playing.") + " The other instrument and its links are paused."
      : setupOk() ? "Each instrument has its own presets and scenes. Hiding a row keeps it playing. Use separate MIDI channels for independent control."
      : single ? "One input feeds the whole chain." + (s.splitInput ? "" : " Update HyperRig on the Pi to use both inputs in one preset.")
      : "Two lines, each with its own chain and presets: line 1 takes the " + s.input + " input, line 2 the " + (s.input === "left" ? "right" : "left") + " one. "
        + (lines.out === "split" ? "Line 1 comes out on the left output, line 2 on the right. " : "Both come out on both outputs. ")
        + "This editor edits line " + lines.line + ". MIDI goes to both lines: give each its own MIDI channel in its MIDI settings.";
    options(section.querySelector("#hrPiMidi"), [["off", "None"], ...s.midis], s.midi.device);
    section.querySelector("#hrPiMidi").disabled = sound.busy;
    /* the sound is always on, on the Pisound (platform/rpi/tools/hr_service.c): what is said is whether the card plays, or why not */
    section.querySelector("#hrPiSoundSay").textContent = sound.busy ? "Asking the Raspberry Pi…"
      : s.state === "off" ? "This Raspberry Pi has an older HyperRig, whose sound can be off. Install this version on it: its sound is then always on."
      : !s.playing ? "The sound card is not in use: " + (s.why || "it could not be opened") + ". HyperRig tries it again by itself every two seconds."
      : s.state === "mute" ? "The sound card runs with silent outputs: HyperRig was started on the Raspberry Pi for a trial that must not be heard."
      : "The audio interface is running." + (s.about ? " " + s.about : "");
    section.querySelector("#hrPiMidiSay").textContent = s.midi.device === "off" ? "" : s.midi.open ? (s.midi.out ? "HyperRig hears this MIDI device and sends it its own changes: presets, scenes, switches and controllers, as over the pedal's port."
      : "HyperRig hears this MIDI device: presets, scenes and controllers, as over the pedal's port. The device has no MIDI output, so nothing is sent to it.")
      : "This MIDI device is not in use: " + (s.midi.why || "it could not be opened") + ".";
  }
  async function soundRead() {
    if (!is.place || sound.busy) return;
    const read = ++sound.read, place = is.place;
    try {
      const now = soundParse(await service("HRPI sound")), midi = midiParse(await service("HRPI midi"));
      if (!now || !midi) throw new Error("Incomplete Raspberry Pi settings");
      const lines = linesParse(await service("HRPI lines").catch(() => ""));          // a Pi of before two lines answers ERR: one line
      const info = await service("HRPI about").catch(() => "");
      const setup = /\bsetup=1\b/.test(info) ? setupParse(await service("HRPI setup")) : null;
      const about = /^HRPI about version=\S+ blocks=(\d+) late=(\d+) again=(\d+) /.exec(info);
      const names = lines && lines.count > 1 ? namesParse(await service("HRPI names").catch(() => "")) : null;
      const midis = listOf(await service("HRPI midis"));
      if (read !== sound.read || place !== is.place) return;
      if (names) sound.names = names;
      sound.is = { ...now, midi, lines, named: !!names, midis, splitInput: /\bsplitinput=1\b/.test(info) || now.input === "stereo",
        actions: /\bactions=1\b/.test(info), inputTrim: /\binputtrim=1\b/.test(info),
        about: about ? (+about[2] + +about[3] ? "It was held up " + (+about[2] + +about[3]) + " times since it started." : "It has not been held up since it started.") : "" };
      applySetup(sound.is, setup);
    } catch (e) { return; }                            // a missed refresh leaves the previous choice visible
    soundShow();
    redrawRows();
  }
  async function soundSay(line, said) {
    if (sound.busy || !sound.is) return;
    ++sound.read; ++sound.update;
    const current = sound.is;
    sound.busy = true; soundShow();
    try {
      const answer = await service(line), now = soundParse(answer), midi = midiParse(answer), lines = linesParse(answer);
      if (!answer || current !== sound.is) return;
      if (answer.startsWith("HRPI ERR ")) throw new Error(sentence(answer.slice(9)));
      const setup = setupParse(answer);
      if (setup) {
        const changed = sound.is.setup?.mode !== setup.mode;
        applySetup(sound.is, setup);
        if (changed) {
          if (setup.count === 2) {
            const names = namesParse(await service("HRPI names").catch(() => ""));
            if (names && current === sound.is) { sound.names = names; current.named = true; }
          }
          if (current !== sound.is) return;
          if (typeof hrLinesAgain === "function") hrLinesAgain();
          const target = setup.mode === "shared" ? "guitar" : setup.mode;
          chooseView(target);
          if (otherActive()) {
            followed = true;
            await otherLine(current.lines.line);
          }
        }
      }
      if (now) Object.assign(sound.is, now);
      if (now && current.setup) current.setup.input = now.input;
      if (midi) sound.is.midi = midi;
      if (lines) {
        sound.is.lines = lines;
        if (lines.count > 1 && sound.is.input === "stereo") sound.is.input = "left";
        void voiceRead();
      }
      if (lines && lines.count > 1 && !sound.is.named) {
        const names = namesParse(await service("HRPI names").catch(() => ""));
        if (names) { sound.names = names; sound.is.named = true; }
      }
      if (lines && typeof hrLinesAgain === "function") hrLinesAgain();       // the header's switch and the strip (product-lines.js)
      if (typeof toast === "function" && lines && lines.why) toast("Line 2 is not there: " + lines.why + ".", "err", { title: "The Raspberry Pi's lines" });
      if (typeof toast === "function" && now && now.state !== "off" && !now.playing) toast((now.why || "The card could not be opened") + ".", "err", { title: "The Raspberry Pi's sound card" });
      else if (typeof toast === "function" && said) toast(said, "ok");
    } catch (e) { if (typeof toast === "function") toast(e.message, "err"); } finally {
      sound.busy = false; soundShow(); redrawRows();
      if (sound.is !== current && is.place) void soundRead();
    }
  }
  function soundSection() {
    const drawer = document.getElementById("settings");
    if (!drawer || document.getElementById("hrPiSound")) return;
    const seg = (id, label, what, pairs) => el("div", { className: "row wrap" }, el("span", { id }, label),
      el("span", { className: "fseg", role: "group" }, ...pairs.map(([value, text]) => { const b = el("button", { type: "button" }, text); b.dataset[what] = value; return b; })));
    const choice = (id, name, pairs, fn) => {
      const select = el("select", { id, onchange: e => fn(e.target.value) }, ...pairs.map(([value, text]) => el("option", { value }, text)));
      return el("label", { className: "spill" }, el("span", { id: id + "L" }, name), select);
    };
    const setup = id => {
      const label = choice(id, "Active inputs", [["guitar", "Guitar only"], ["voice", "Voice only"], ["both", "Guitar + voice"], ["shared", "Stereo · one rig"]],
        value => soundSay("HRPI setup " + value, ""));
      label.querySelector("select").dataset.hrsetup = "";
      return label;
    };
    const outputs = [["mix", "Stereo mix"], ["split", "Separate mono outputs"]];
    const source = el("div", { className: "row wrap", hidden: true, id: "hrPiSource" },
      setup("hrPiActive"),
      el("button", { id: "hrPiFollow", type: "button", className: "btn mini", hidden: true, onclick: () => section.querySelector("#hrPiOther").click() }),
      el("select", { id: "hrPiLegacy", onchange: e => section.querySelector('[data-hrpilines="' + e.target.value + '"]').click() },
        el("option", { value: "1" }, "One preset"), el("option", { value: "2" }, "Guitar + voice")),
      choice("hrPiView", "View", [["both", "Both chains"], ["guitar", "Guitar"], ["voice", "Voice"]], chooseView),
      choice("hrPiOutputs", "Outputs", outputs, value => soundSay("HRPI setup out=" + value, "")),
      el("span", { id: "hrPiUpdate", className: "hrmsay" }, "Update HyperRig on the Pi for solo inputs and two-way links."));
    source.querySelector("#hrPiLegacy").setAttribute("aria-label", "Preset routing");
    (document.getElementById("bhead") || document.getElementById("chain")).before(source);
    const section = el("section", { id: "hrPiSound", hidden: true },
      el("h3", {}, "Raspberry Pi"),
      el("p", { className: "hrmsay", id: "hrPiSoundSay", role: "status" }),
      setup("hrPiSetup"),
      seg("hrPiLinesL", "Routing", "hrpilines", [["1", "One preset"], ["2", "Separate presets"]]),
      choice("hrPiInput", "Input", [["left", "Left"], ["right", "Right"], ["stereo", "Stereo"]], value => {
        const side = routing().active === "voice" ? (value === "left" ? "right" : "left") : value;
        void soundSay("HRPI sound input=" + side, "");
      }),
      el("div", { id: "hrPiOutRow" }, seg("hrPiOutL", "Outputs", "hrpiout", outputs)),
      el("div", { className: "row wrap", id: "hrPiNames" },
        ...[1, 2].map(k => el("label", { className: "spill" }, el("span", {}, "Line " + k + " name"), " ",
          el("input", { type: "text", id: "hrPiName" + k, maxLength: 16, placeholder: k === 1 ? "Guitar" : "Voice", spellcheck: false, autocomplete: "off" })))),
      el("p", { className: "hrmsay", id: "hrPiLinesSay", role: "status" }),
      el("div", { className: "row wrap" }, el("button", { type: "button", className: "btn mini", id: "hrPiOther", hidden: true }, "Edit line 2")),
      el("label", { className: "spill" }, el("span", {}, "MIDI device"), " ", el("select", { id: "hrPiMidi" })),
      el("p", { className: "hrmsay", id: "hrPiMidiSay", role: "status" }),
      el("div", { className: "row wrap" }, el("button", { type: "button", className: "btn mini", id: "hrPiPair" }, "Let a device in")),
      el("p", { className: "hrmsay", id: "hrPiPairSay", role: "status" }));
    for (const g of section.querySelectorAll(".fseg")) g.setAttribute("aria-labelledby", g.previousElementSibling.id);
    section.dataset.hrSettingsGroup = "connections";    // with the connections (product-settings.js), where a pedal has its ports
    const first = drawer.querySelector(".dbox > section");
    if (first) first.before(section); else (drawer.querySelector(".dbox") || drawer).append(section);
    section.querySelector("#hrPiMidi").onchange = e => void soundSay("HRPI midi " + e.target.value, "");
    globalThis.hrPiOnePreset = async () => {
      await soundRead();
      if (!sound.busy && sound.is && sound.is.lines && sound.is.lines.count === 2)
        section.querySelector('[data-hrpilines="1"]').click();
    };
    for (const b of section.querySelectorAll("[data-hrpilines]")) b.onclick = async () => {
      if (b.getAttribute("aria-pressed") === "true" || sound.busy) return;
      const lines = sound.is && sound.is.lines;
      if (b.dataset.hrpilines === "1" && typeof hrTwinSingle === "function" && hrTwinSingle()) return;
      /* one line, asked for by line 2's editor: the Pi closes line 2's console with the line, so this editor goes to line 1 first
       * (asking first about changes not saved, as a switch of the lines does) and asks for it there */
      if (b.dataset.hrpilines === "1" && lines && lines.line === 2) {
        sound.busy = true; soundShow();
        let moved = false;
        try { moved = await otherLine(2); } catch (e) { if (typeof toast === "function") toast(e.message, "err"); }
        sound.busy = false;
        if (!moved) { soundShow(); return; }
        await soundRead();
        if (!sound.is || !sound.is.lines || sound.is.lines.line !== 1) return;
      }
      void soundSay("HRPI lines " + b.dataset.hrpilines, b.dataset.hrpilines === "2" ? "Each input now has its own preset." : "Both inputs can now share one preset.");
    };
    for (const b of section.querySelectorAll("[data-hrpiout]")) b.onclick = () => {
      if (b.getAttribute("aria-pressed") === "true") return;
      void soundSay((setupOk() ? "HRPI setup out=" : "HRPI lines 2 out=") + b.dataset.hrpiout, "");
    };
    section.querySelector("#hrPiOther").onclick = async () => {
      const lines = sound.is && sound.is.lines;
      if (!lines || lines.count < 2) return;
      sound.busy = true; soundShow();
      try { if (!(typeof hrTwinGo === "function" && hrTwinGo(null))) await otherLine(lines.line); } catch (e) { if (typeof toast === "function") toast(e.message, "err"); } finally { sound.busy = false; sound.is = null; soundShow(); void soundRead(); }
    };
    /* the lines' names, kept on the Pi: in the header's switch and the other line's strip (product-lines.js) */
    for (const k of [1, 2]) {
      const field = section.querySelector("#hrPiName" + k);
      const put = async () => {
        const name = field.value.trim().replace(/\s+/g, " ");
        if (name === (field.dataset.was || "")) return;
        if (name && !NAME_OK.test(name)) { if (typeof toast === "function") toast("A line's name has 1 to 16 letters, digits, spaces, dots, dashes or underscores.", "err"); field.value = field.dataset.was || ""; return; }
        try {
          const names = namesParse(await service("HRPI name " + k + " " + (name || "-")));
          if (names) { sound.names = names; field.dataset.was = names[k - 1]; field.value = names[k - 1]; }
          if (typeof hrLinesAgain === "function") hrLinesAgain();
        } catch (e) { if (typeof toast === "function") toast(e.message, "err"); field.value = field.dataset.was || ""; }
      };
      field.onchange = () => void put();
      field.onkeydown = e => { if (e.key === "Enter") field.blur(); };
    }
    /* Another phone or computer: for a minute the Pi gives its key to one device that types the code shown here. */
    let pairEnd = null;
    section.querySelector("#hrPiPair").onclick = async () => {
      const say = section.querySelector("#hrPiPairSay"), button = section.querySelector("#hrPiPair");
      button.disabled = true;
      try {
        const m = /^HRPI pair (\d{6}) (\d+)(?: ([0-9.,]+|-))?$/.exec(await service("HRPI pair"));
        if (!m) throw new Error("The Raspberry Pi did not open its minute.");
        clearTimeout(pairEnd);
        const address = (m[3] || "-").split(",").find(a => a !== "-" && !a.startsWith("169.254.")) || "";
        say.textContent = "Code " + m[1].slice(0, 3) + " " + m[1].slice(3) + ": on the other phone or computer, in the box that asks to connect, choose Connect to a Raspberry Pi, type "
          + (address && address !== is.place ? address + " (or " + is.place + ")" : is.place) + " and this code in place of the key, within a minute. It lets one device in.";
        pairEnd = setTimeout(() => { say.textContent = "The minute is over. Ask again for another code."; }, 1000 * +m[2]);
      } catch (e) { say.textContent = e.message; } finally { button.disabled = false; }
    };
    new MutationObserver(() => { if (drawer.classList.contains("on")) void soundRead(); }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
  }
  globalThis.hrPiSoundRead = soundRead;

  /* The preset editor already knows how to add, move, remove and save blocks in either branch. Only the leading
   * split has different sources. The empty pair has no mixer settings until a block gives it a place in the preset. */
  function inputSplit() {
    if (!sound.stereo || !S.segsView) return null;
    const si = S.segsView.findIndex(s => s.k !== "amp" || S.ampPresent);
    const g = S.segsView[si];
    return g && g.k === "grp" ? { si, g } : null;
  }
  function inputLabels() {
    const split = inputSplit();
    if (!split) return;
    const { si, g } = split;
    const group = document.querySelector('#chain .grp[data-si="' + si + '"]');
    if (!group) return;
    group.classList.add("hr-input-split");
    const gap = group.previousElementSibling;
    if (gap && gap.matches(".gap, .vwire")) {
      gap.classList.add("hr-input-gap");
      for (const b of gap.querySelectorAll("button")) if (g.ord < 0 || !b.classList.contains("vbmore")) b.remove();
    }
    const jack = document.querySelector("#chain .jack, #chain .vjack");
    if (jack) jack.classList.add("hr-shared-jack");
    if (g.ord < 0) {
      group.onclick = group.oncontextmenu = null;
      for (const b of group.querySelectorAll(".lvl, .rmlane, .mergebtn")) b.remove();
    }
    for (const lane of group.querySelectorAll(".lane2")) {
      const a = lane.dataset.lane === "A", side = a ? "Left" : "Right";
      const label = lane.querySelector(".lane-tag") || el("span", { className: "lane-tag" });
      label.textContent = lane.dataset.lane + " · " + side + (g.xo ? (a ? " lows" : " highs") : "");
      lane.dataset.l = label.title = side + " input, branch " + lane.dataset.lane;
      lane.prepend(label);
      const add = lane.querySelector(".add:not(.rmlane)");
      if (add) add.setAttribute("aria-label", add.title = "Add a block to the " + side.toLowerCase() + " input");
    }
    if (typeof scheduleLayout === "function") scheduleLayout();
  }

  /* The header's device button names what is connected, a Raspberry Pi as a pedal is named by its model; its menu lists the
   * other devices found, and choosing one connects to it. */
  const NET_ICO = '<path d="M4 9.5a11.5 11.5 0 0 1 16 0M7 13a7 7 0 0 1 10 0M10 16.5a3 3 0 0 1 4 0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>'
    + '<circle cx="12" cy="19.5" r="1.3" fill="currentColor"/>';
  const piName = place => "Raspberry Pi " + place.replace(/:5157$/, " (line 2)");
  function named(on) {
    if (!on || !is.place) { ++sound.read; ++sound.update; followed = false; sound.is = null; sound.view = "both"; soundShow(); return; }
    void soundRead();
    void voiceRead();
    const b = document.getElementById("connBtn"), lbl = document.getElementById("connLbl"), stat = document.getElementById("stat");
    if (!b || !lbl) return;
    const fw = (typeof S !== "undefined" && S.fwName) || "HyperRig", ico = b.querySelector(".cico");
    lbl.textContent = /:5157$/.test(is.place) ? "RASPBERRY PI 2" : "RASPBERRY PI";
    if (ico) ico.innerHTML = NET_ICO;
    b.title = fw + " · " + piName(is.place);
    b.setAttribute("aria-label", piName(is.place) + " connected, " + fw + ". Open connection menu");
    if (stat) stat.textContent = "Connected: " + piName(is.place) + ", " + fw;
    if (typeof S !== "undefined") S.connDesc = piName(is.place) + ", " + fw;
  }
  async function lookAgain() {
    await refresh();
    if (typeof connMenu === "function" && typeof S !== "undefined" && S.connected) connMenu();
  }
  function devices() {
    const m = document.getElementById("menu");
    if (!m || (web && !LOOKS) || is.fixed || !m.classList.contains("connmenu") || typeof mItem !== "function") return;
    const head = m.querySelector(".mhd");
    if (head && is.place) head.textContent = ((typeof S !== "undefined" && S.fwName) || "HyperRig") + " · " + piName(is.place);
    const PEDAL_AIR = ["Let another device in", "Forget phones and computers…", "Connect via Bluetooth"];    // the pedal's radio: a Pi has none in use
    if (is.place) for (const b of [...m.querySelectorAll("button")]) if (PEDAL_AIR.includes(b.textContent.trim())) b.remove();
    const before = [...m.children].find(x => x.textContent.trim() === "Disconnect") || null;
    const add = (label, fn) => m.insertBefore(mItem(m, label, fn), before);
    for (const one of look.found) if (one.place !== is.place) add("Use " + piName(one.place), () => switchTo(one.place));
    if (is.place && look.pedal) add("Use the TANK-MINI on USB", () => switchTo(""));
    if (is.place && web) add("Use a pedal over Bluetooth", () => switchTo(""));
    add(look.at ? "Look for other devices again" : "Look for other devices", lookAgain);
  }
  /* A guitar preset, or one of its scenes, can call up a preset of line 2 (the service follows line 1 and loads it: hr_service.c,
   * links). The choice is in the preset's menu and in the scene's, while the Pi runs two lines and this editor edits line 1. */
  const voice = { two: false, list: [], links: new Map() };
  const slotName = n => Math.floor(n / 3) + 1 + "ABC"[n % 3];
  function linksParse(answer) {
    const m = /^HRPI links (.*)$/.exec(answer), map = new Map();
    if (m && m[1] !== "-") for (const one of m[1].split(",")) { const x = /^(\d+)\.(-?\d+)>(\d+)$/.exec(one); if (x) map.set(x[1] + "." + x[2], +x[3]); }
    return m ? map : null;
  }
  async function voiceRead() {
    if (web || !is.place) { voice.two = false; return; }
    try {
      const lines = linesParse(await service("HRPI lines"));
      voice.two = !!(lines && lines.count === 2 && lines.line === 1);
      if (!voice.two) return;
      const list = /^HRPI voices (.*)$/.exec(await service("HRPI voices"));
      voice.list = list && list[1] !== "-" ? list[1].split(";").map(x => { const at = x.indexOf(":"); return [+x.slice(0, at), x.slice(at + 1)]; }).filter(x => x[0] >= 0) : [];
      voice.links = linksParse(await service("HRPI links")) || new Map();
    } catch (e) { voice.two = false; }
  }
  const voiceOf = (preset, scene) => (voice.links.has(preset + "." + scene) ? voice.links.get(preset + "." + scene) : -1);
  const voiceLabel = v => { const p = voice.list.find(x => x[0] === v); return v < 0 ? "none" : slotName(v) + (p ? " " + p[1] : ""); };
  async function voiceChoose(preset, scene, x, y, title) {
    await voiceRead();
    if (!voice.two || typeof newMenu !== "function") return;
    const m = newMenu(), now = voiceOf(preset, scene);
    mHead(m, title, "", true);
    const pick = async v => {
      try {
        const map = linksParse(await service("HRPI link " + preset + " " + scene + " " + v));
        if (!map) throw new Error("The Raspberry Pi did not take it.");
        voice.links = map;
        if (typeof toast === "function") toast(v < 0 ? title + ": none." : title + ": " + voiceLabel(v) + ", loaded on line 2 when it is engaged.", "ok");
      } catch (e) { if (typeof toast === "function") toast(e.message, "err"); }
    };
    mItem(m, (now < 0 ? "✓ " : "") + "None", () => pick(-1));
    for (const [n, name] of voice.list) mItem(m, (now === n ? "✓ " : "") + slotName(n) + " " + name, () => pick(n));
    if (!voice.list.length) mItem(m, "Line 2 has no presets yet", () => {}, { disabled: true });
    showMenu(m, x, y);
  }
  /* The items, put into the menus as they are shown: a preset's (its header "9A NAME", with Rename and Delete) and a scene's. */
  let sceneAsked = null;
  function voiceItems(m) {
    const links = hrPiActions() && hrPiBothActive() && typeof hrLinksOpen === "function";
    if ((!links && (!voice.two || hrPiActions())) || !m || m.classList.contains("connmenu") || typeof mItem !== "function") return;
    const buttons = [...m.querySelectorAll("button")], del = buttons.find(b => b.textContent.trim() === "Delete");
    if (!del || !buttons.some(b => b.textContent.trim() === "Rename…")) return;
    if (sceneAsked) {
      const { k, x, y } = sceneAsked, preset = typeof curPreset === "number" ? curPreset : -1;   // eslint-disable-line no-undef
      sceneAsked = null;
      if (preset < 0 || preset >= 30) return;
      if (links) { m.insertBefore(mItem(m, "Scene links…", () => hrLinksOpen(preset, k)), del); return; }
      const name = typeof snapLabel === "function" ? snapLabel(k) : "Scene " + (k + 1);         // eslint-disable-line no-undef
      m.insertBefore(mItem(m, "Vocal preset: " + voiceLabel(voiceOf(preset, k)) + "…", () => voiceChoose(preset, k, x, y, "Vocal preset for " + name + " of " + slotName(preset))), del);
      return;
    }
    const head = m.querySelector(".mhd"), h = head && /^(\d+)([ABC]) (.+)$/.exec(head.textContent.trim());
    if (!h) return;
    const preset = (+h[1] - 1) * 3 + "ABC".indexOf(h[2]);
    if (preset < 0 || preset >= 30) return;
    if (links) { m.insertBefore(mItem(m, "Preset links…", () => hrLinksOpen(preset, -1)), del); return; }
    m.insertBefore(mItem(m, "Vocal preset: " + voiceLabel(voiceOf(preset, -1)) + "…", () => {
      const row = document.querySelector('#pList [data-preset="' + preset + '"]'), r = row ? row.getBoundingClientRect() : { left: 40, bottom: 120 };
      voiceChoose(preset, -1, r.left, r.bottom + 4, "Vocal preset for " + h[1] + h[2] + " " + h[3]);
    }), del);
  }

  /* On a Pi a chain has as many AMP blocks as the processor takes (product-copies.js: the chain is copies of the application,
   * each with its AMP). The page knows one AMP block; the others stand in its chain as blocks of the type "amp", drawn here as the
   * AMP block is (its look, the capture that plays in it), and their panel is the AMP's. In the add menu with the amps. */
  function ampLook() {
    try {
      /* eslint-disable no-undef */
      if (typeof LOOK === "object" && LOOK && !LOOK.amp) LOOK.amp = { name: "AMP", c: "#c9a227", ico: typeof AMP_ICO === "string" ? AMP_ICO : "" };
      if (typeof CAT_OF === "object" && CAT_OF) CAT_OF.amp = "amp";
      /* eslint-enable no-undef */
    } catch (e) { /* a page without these tables shows the block with its plain name */ }
  }

  /* A capture put into the library of a Pi goes straight into its slot: the service checks it whole and writes it as CSAVE would
   * keep it (hr_service.c, HRPI cbegin, cb, cend; core/hrnam.c, hr_nam_keep). On a pedal an upload goes through the amp (LDEND
   * loads it and the amp plays it, then CSAVE keeps it), which here would change the amp's sound for a capture meant for a block.
   * So the amp plays on as it did. A capture that replaces the very slot the amp plays goes the pedal's way (captureToSlot), as
   * the amp is to play what its slot holds: the application does not load again the slot it plays (CLOAD of it is skipped). The
   * blocks on a slot that was given another capture take it by themselves. Otherwise as the page's uploadCaptures: the free
   * slots, the queue, the library read again. */
  /* eslint-disable no-undef */
  const PIECE = 480;
  const hexOf = u8 => Array.from(u8, x => x.toString(16).padStart(2, "0")).join("");
  const keepName = s => (typeof pioAscii === "function" ? pioAscii(s, 23) : String(s || "").slice(0, 23)).replace(/'/g, " ").trim() || "Capture";
  async function piKeep(f, slot, onProg) {
    const prog = (ph, fr) => onProg && onProg(ph, fr);
    const t0 = performance.now();
    let data, name = f.name.replace(/\.a2l$/i, ""), conv = "", inDbu = null;
    if (/\.nam$/i.test(f.name)) { const c = await namToBlob(f, fr => prog("convert", fr)); data = c.data; name = c.name; conv = c.info; inDbu = c.inDbu; }
    else data = new Uint8Array(await f.arrayBuffer());
    if (data.length < 64 || data.length > 8152 || String.fromCharCode(data[0], data[1], data[2], data[3]) !== "A2L1") throw new Error("not a NAM capture the Raspberry Pi takes");
    name = keepName(name);
    try {
      prog("upload", 0);
      if (await service(`HRPI cbegin ${slot} ${data.length} ${name}`) !== `HRPI cbegin ${slot} ${data.length}`) throw new Error("the Raspberry Pi did not take it");
      for (let at = 0; at < data.length; at += PIECE) {
        const piece = data.subarray(at, at + PIECE);
        if (await service(`HRPI cb ${at} ${hexOf(piece)}`) !== `HRPI cb ${at} ${piece.length}`) throw new Error(`transfer failed at byte ${at}`);
        prog("upload", (at + piece.length) / data.length);
      }
      prog("save", 1);
      const end = await service("HRPI cend " + (crc32(data) >>> 0).toString(16).padStart(8, "0"));
      if (!end.startsWith(`HRPI cend ok ${slot} `)) throw new Error("not saved: " + end);
      if (inDbu != null && inDbu >= -20 && inDbu <= 40) await Pedal.cmd(`CTRIM ${slot} 0 ${Math.round(inDbu * 10)}`, "CTRIM ", 2000).catch(() => {});
      Log.act("capture_upload", { name: f.name, size: data.length, slot, ok: true, ms: Math.round(performance.now() - t0), pi: true });
      return { name, conv };
    } catch (err) {
      Log.act("capture_upload", { name: f.name, size: data.length, slot, ok: false, ms: Math.round(performance.now() - t0), err: err.message, pi: true });
      throw err;
    }
  }
  async function piUpload(files, slot) {
    const good = files.filter(f => CAP_RE.test(f.name) && !AMX_RE.test(f.name)), skip = files.filter(f => !good.includes(f));
    const what = l => (l.length === 1 ? l[0].name : l.length + " files");
    if (skip.length) toast(`Skipped ${what(skip)}: choose a .nam or .a2l file.`, "err");
    if (!good.length) return;
    if (!S.connected) { toast("Connect the Raspberry Pi first.", "err"); return; }
    if (capJobs) { toast("Wait for the current uploads to finish.", "err"); return; }
    if (!await libReadFull("cap")) return;
    const used = new Set(window.libUsed || []);
    let free = [];
    for (let i = 0; i < libSlots; i++) if (!used.has(i)) free.push(i);
    const targets = [];
    if (slot != null) {
      if (used.has(slot)) {
        const r = (window.libRows || []).find(x => x[0] === slot);
        if (!await uiConfirm({ title: "Replace capture?", body: `"${r ? r[1] : "slot " + (slot + 1)}" in slot ${slot + 1} will be replaced with ${good[0].name}.`, okLabel: "Replace", danger: true })) return;
      }
      targets.push(slot);
      free = free.filter(i => i !== slot);
    }
    while (targets.length < good.length && free.length) targets.push(free.shift());
    const left = good.slice(targets.length);
    if (left.length) toast(`No free slot for ${what(left)}.`, "err");
    if (!targets.length) return;
    const jobs = capJobs = targets.map((s, k) => ({ f: good[k], slot: s, st: "wait", ph: "", fr: 0, msg: "" }));
    qKind = "cap";
    Log.act("capture_batch", { n: jobs.length, slots: targets, skipped: left.length, pi: true });
    renderLib();
    try {
      for (const j of jobs) {
        if (!S.connected) { j.st = "err"; j.msg = "The Raspberry Pi disconnected."; continue; }
        j.st = "run";
        renderQueue();
        const amp = j.slot === S.capSlot, shown = (ph, fr) => { j.ph = ph; j.fr = fr || 0; renderQueue(); };
        try { const r = await (amp ? captureToSlot(j.f, j.slot, shown) : piKeep(j.f, j.slot, shown)); j.st = "ok"; j.name = r.name; j.conv = r.conv; j.amp = amp; }
        catch (err) { j.st = "err"; j.msg = err.message; }
        if (S.connected) await openLib("cap", true).catch(() => {});
      }
    } finally { capJobs = null; }
    const okN = jobs.filter(j => j.st === "ok").length, errN = jobs.length - okN;
    lastJobs = jobs;
    if (!errN) setTimeout(() => { if (lastJobs === jobs) { lastJobs = null; renderQueue(); } }, 5000);
    if (!S.connected) { closeLib(); toast(`The Raspberry Pi disconnected: ${okN} of ${jobs.length} captures saved.`, "err"); return; }
    await openLib("cap", true).catch(() => {});
    if (jobs.length === 1 && okN) toast(`Capture saved to slot ${jobs[0].slot + 1}: ${jobs[0].name}` + (jobs[0].conv ? ` (converted from .nam: ${jobs[0].conv})` : "")
      + (jobs[0].amp ? ". The amp plays it, as it plays that slot." : "."), "ok");
    else toast(errN ? `${okN} of ${jobs.length} saved; ${errN} failed.` : `${okN} captures saved.`, errN ? "err" : "ok");
  }
  /* eslint-enable no-undef */

  /* The tour's first step speaks of the pedal: with a Pi as the port, of the Pi. */
  const TOUR_WORDS = [["Connect your pedal", "Your Raspberry Pi"], ["Your pedal is connected here.", "Your Raspberry Pi is connected here."]];
  function tourWords() {
    const coach = is.place && document.querySelector(".coach");
    if (!coach) return;
    const walk = document.createTreeWalker(coach, NodeFilter.SHOW_TEXT);
    for (let n; (n = walk.nextNode());) for (const [was, now] of TOUR_WORDS) if (n.nodeValue.includes(was)) n.nodeValue = n.nodeValue.replace(was, now);
  }

  const begin = async () => {
    await asked;
    if (!is.here) return;
    soundSection();
    if (typeof buildChainDom === "function") {
      const first = buildChainDom;
      buildChainDom = function () {   // eslint-disable-line no-global-assign
        first.apply(this, arguments);
        inputLabels();
      };
    }
    if (typeof renderGroupEditor === "function") {
      const first = renderGroupEditor;
      renderGroupEditor = function (ed, bank, ord) {     // eslint-disable-line no-global-assign
        first.apply(this, arguments);
        const split = inputSplit();
        if (!split || split.g.bank !== bank || split.g.ord !== ord) return;
        const note = ed.querySelector(".ednote");
        if (note) note.textContent = split.g.xo ? "A takes lows from the left input. B takes highs from the right input." : "A takes the left input. B takes the right input.";
      };
    }
    if (typeof setLock === "function") { const first = setLock; setLock = function () { first.apply(this, arguments); words(); }; }   // eslint-disable-line no-global-assign
    if (typeof connUi === "function") { const first = connUi; connUi = function (on) { first.apply(this, arguments); named(on); }; }   // eslint-disable-line no-global-assign
    if (typeof connMenu === "function") { const first = connMenu; connMenu = function () { first.apply(this, arguments); devices(); }; }   // eslint-disable-line no-global-assign
    /* The app: Connect looks for a Pi on the network first (not a reconnection to a device it knows), and goes to Bluetooth when
     * none answers or the person chose a pedal. */
    if (LOOKS && typeof connect === "function") {
      const first = connect;
      connect = async function (known, opt) {   // eslint-disable-line no-global-assign
        if (typeof S !== "undefined" && !S.connected && !S.connecting && !known && !(opt && opt.auto)) {
          if (!is.place && !pedalChosen()) await lookForPi(true);
          serialKind();
          show();
        }
        return first.apply(this, arguments);
      };
    }
    if (typeof snapMenu === "function") { const first = snapMenu; snapMenu = function (e, k) { sceneAsked = { k, x: e ? e.clientX : 40, y: e ? e.clientY : 120 }; try { return first.apply(this, arguments); } finally { sceneAsked = null; } }; }   // eslint-disable-line no-global-assign
    if (typeof showMenu === "function") { const first = showMenu; showMenu = function (m) { voiceItems(m); return first.apply(this, arguments); }; }   // eslint-disable-line no-global-assign
    /* eslint-disable no-global-assign */
    if (typeof uploadCaptures === "function") { const first = uploadCaptures; uploadCaptures = function (files, slot) { return is.place ? piUpload(files, slot) : first.apply(this, arguments); }; }
    /* eslint-enable no-global-assign */
    new MutationObserver(tourWords).observe(document.body, { childList: true, subtree: true });
    ampLook();
    /* While the editor wants its device and has none (it was connected last time, and nothing is plugged in), a Pi that comes onto
     * the network is taken, as a pedal plugged in then is. Not after the person disconnected. */
    if (!web && !is.fixed) setInterval(async () => {
      if (typeof S === "undefined" || S.connected || S.connecting || is.place || typeof connect !== "function") return;
      let wanted = null;
      try { wanted = typeof loadIntent === "function" ? loadIntent() : null; } catch (e) { wanted = null; }
      if (!wanted || wanted.st !== "on" || look.pedal) return;
      if (await lookForPi(false) && !S.connected && !S.connecting) connect();
    }, 5000);
    show();
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin); else begin();
})();
