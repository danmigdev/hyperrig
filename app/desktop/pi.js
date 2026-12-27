/* The link to a HyperRig on a Raspberry Pi: a connection to the port of its service (platform/rpi/tools/hr_service.c), which
 * carries the editor's lines one way and the pedal's answers the other, as the pedal's serial port does. This process holds the
 * connection; the page, which has no network, asks for it through requests to its own origin (main.js, pi/...).
 *
 * One link at a time. Nothing is sent anywhere but to the place that was named, and nothing is kept. */
"use strict";
const crypto = require("node:crypto");
const dgram = require("node:dgram");
const dns = require("node:dns");
const net = require("node:net");
const os = require("node:os");

const PORT = 5155, OPENING = 5000, WAITING = 20000, ROOM = 1 << 20;
class PiError extends Error {}

/* The Pi's key: 32 bytes, as 64 hexadecimal digits. The service greets a connection with a number it never used before, and lets
 * the pedal's lines through after it saw the mark that only the key makes of that number (platform/rpi/core/hrkey.h). */
const WHAT = Buffer.from("hyperrig-pi-1");
const keyOf = text => (typeof text === "string" && /^[0-9a-fA-F]{64}$/.test(text.trim()) ? Buffer.from(text.trim(), "hex") : null);
const markOf = (key, nonce) => crypto.createHmac("sha256", key).update(WHAT).update(nonce).digest();

/* "name" or "name:port" as a person or a switch gives it: a name or an address of the network one is in, and nothing more. */
function placeOf(text) {
  const m = /^([A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?)(?::(\d{1,5}))?$/.exec(typeof text === "string" ? text.trim() : "");
  if (!m || /\.\./.test(m[1])) return null;
  const port = m[2] === undefined ? PORT : Number(m[2]);
  return port >= 1 && port <= 65535 ? { host: m[1], port } : null;
}
const labelOf = place => (place ? (place.port === PORT ? place.host : place.host + ":" + place.port) : "");

function link({ connect = net.connect } = {}) {
  let socket = null, pieces = [], size = 0, asked = null, over = null;
  const give = () => {
    if (!asked) return;
    if (size) {
      const all = Buffer.concat(pieces); pieces = []; size = 0;
      if (socket && socket.isPaused()) socket.resume();
      const { yes, timer } = asked; asked = null; clearTimeout(timer); yes(all);
    } else if (over) { const { no, timer } = asked; asked = null; clearTimeout(timer); no(over); }
  };
  const end = why => {
    if (socket) { const s = socket; socket = null; s.removeAllListeners(); s.on("error", () => {}); s.destroy(); }
    over = over || new PiError(why);
    give();
  };
  return {
    /* A new link to a place; one that was open is closed first. Resolves when the Pi took the connection and, where the Pi
     * asks for it, the mark under its key (a Buffer of 32 bytes, or null when there is none to show). */
    open(place, key = null, opening = OPENING) {
      end("closed"); pieces = []; size = 0; over = null;
      if (!place || typeof place.host !== "string" || !Number.isInteger(place.port)) return Promise.reject(new PiError("no such place"));
      return new Promise((yes, no) => {
        const s = connect({ host: place.host, port: place.port });
        let greeting = Buffer.alloc(0), step = 0;
        const fail = text => { clearTimeout(timer); s.removeAllListeners(); s.on("error", () => {}); s.destroy(); no(new PiError(text)); };
        const timer = setTimeout(() => fail("the Raspberry Pi did not answer"), opening);
        const through = rest => {
          clearTimeout(timer); s.removeAllListeners("data"); s.removeAllListeners("close"); socket = s;
          s.on("data", piece => { pieces.push(piece); size += piece.length; if (size >= ROOM) s.pause(); give(); });
          s.on("close", () => { if (socket === s) end("the link to the Raspberry Pi ended"); });
          s.on("error", () => { if (socket === s) end("the link to the Raspberry Pi broke"); });
          if (rest.length) { pieces.push(rest); size += rest.length; }
          yes();
        };
        /* before the pedal's lines: the service's greeting, and its word on the mark */
        const greeted = piece => {
          greeting = Buffer.concat([greeting, piece]);
          for (let at; (at = greeting.indexOf(10)) >= 0;) {
            const words = greeting.subarray(0, at).toString("latin1").trim().split(/\s+/), rest = greeting.subarray(at + 1);
            greeting = rest;
            if (step === 0 && words[0] === "HRPI" && words[1] === "0" && words.length === 2) { through(rest); return; }
            if (step === 0 && words[0] === "HRPI" && words[1] === "1" && /^[0-9a-f]{32}$/.test(words[2] || "") && words.length === 3) {
              if (!Buffer.isBuffer(key) || key.length !== 32) { fail("this Raspberry Pi wants its key"); return; }
              s.write("HRPI " + markOf(key, Buffer.from(words[2], "hex")).toString("hex") + "\n");
              step = 1;
            } else if (step === 1 && words.join(" ") === "HRPI ok") { through(rest); return; }
            else if (step === 1 && words.join(" ") === "HRPI no") { fail("the key is not this Raspberry Pi's"); return; }
            else { fail(words.join(" ") === "ERR busy" ? "the Raspberry Pi is in use by another editor" : "what answers there is no HyperRig"); return; }
          }
          if (greeting.length > 256) fail("what answers there is no HyperRig");
        };
        s.once("connect", () => { s.setNoDelay(true); s.on("data", greeted); s.on("close", () => fail("the Raspberry Pi ended the connection")); });
        s.once("error", e => { clearTimeout(timer); if (socket !== s) no(new PiError(e && e.code === "ECONNREFUSED" ? "HyperRig is not running on that Raspberry Pi"
          : e && (e.code === "ENOTFOUND" || e.code === "EAI_AGAIN") ? "no Raspberry Pi of that name was found" : "the Raspberry Pi could not be reached")); });
      });
    },
    /* What the editor sends. */
    write(bytes) {
      return new Promise((yes, no) => {
        if (!socket) { no(over || new PiError("no link")); return; }
        socket.write(bytes, e => (e ? no(new PiError("the link to the Raspberry Pi broke")) : yes()));
      });
    },
    /* What the Pi sent since the last read: at once when there is something, else when something comes, or nothing (an empty
     * piece) after `waiting` milliseconds. Fails when the link is over and nothing is left. One read at a time. */
    read(waiting = WAITING) {
      return new Promise((yes, no) => {
        if (asked) { no(new PiError("a read is waiting already")); return; }
        if (!socket && !size) { no(over || new PiError("no link")); return; }
        asked = { yes, no, timer: setTimeout(() => { asked = null; yes(Buffer.alloc(0)); }, waiting) };
        give();
      });
    },
    close() { end("closed"); },
    isOpen: () => !!socket,
  };
}

/* The HyperRigs on the networks this computer is in. "HRPI?" goes to every machine of each network (UDP, the service's port),
 * and who answers as the service does within `waiting` milliseconds is listed: its place, whether it asks for a key, the
 * version it runs and the machine's name. Where the machine's name leads to the same address, the name is the place: an
 * address can change, a name stays. Nothing else is sent, and what answers otherwise is passed over. */
const ANSWER = /^HRPI! ([01]) ([0-9]{1,5}) ([0-9A-Za-z.+-]{1,39}) ([0-9A-Za-z.-]{1,63})[\r\n]*$/, MOST = 16;
function everyoneOf(interfaces) {
  const to = new Set(["255.255.255.255"]);
  for (const list of Object.values(interfaces || {})) for (const one of list || []) {
    if (!one || one.family !== "IPv4" || one.internal || typeof one.address !== "string" || typeof one.netmask !== "string") continue;
    const a = one.address.split(".").map(Number), m = one.netmask.split(".").map(Number);
    if (a.length === 4 && m.length === 4 && [...a, ...m].every(n => Number.isInteger(n) && n >= 0 && n <= 255)) to.add(a.map((n, k) => n | (~m[k] & 255)).join("."));
  }
  return [...to];
}
const named = (name, lookup, waiting) => new Promise(yes => {
  const timer = setTimeout(() => yes(""), waiting);
  try { lookup(name, { family: 4 }, (e, address) => { clearTimeout(timer); yes(e || typeof address !== "string" ? "" : address); }); } catch (e) { clearTimeout(timer); yes(""); }
});
function find({ socketOf = () => dgram.createSocket("udp4"), interfaces = os.networkInterfaces, lookup = dns.lookup, waiting = 1200, port = PORT } = {}) {
  return new Promise(yes => {
    const found = new Map();
    let socket;
    const end = async () => {
      try { socket.close(); } catch (e) {}
      const list = [...found.values()];
      await Promise.all(list.map(async one => {
        if (!one.name || (await named(one.name + ".local", lookup, 800)) !== one.address) return;
        one.place = labelOf({ host: one.name + ".local", port: one.port });
      }));
      yes(list.map(({ place, keyed, version, name, address }) => ({ place, keyed, version, name, address })));
    };
    try { socket = socketOf(); } catch (e) { yes([]); return; }
    socket.on("error", () => {});
    socket.on("message", (bytes, from) => {
      const m = bytes.length <= 200 && from ? ANSWER.exec(bytes.toString("latin1")) : null;
      const place = m && net.isIPv4(from.address) ? placeOf(from.address + ":" + m[2]) : null;
      if (!place || found.has(labelOf(place)) || found.size >= MOST) return;
      found.set(labelOf(place), { place: labelOf(place), address: from.address, port: place.port, keyed: m[1] === "1", version: m[3] === "-" ? "" : m[3], name: m[4] === "-" ? "" : m[4] });
    });
    socket.bind(0, () => {
      try { socket.setBroadcast(true); } catch (e) {}
      for (const to of everyoneOf(interfaces())) socket.send("HRPI?\n", port, to, () => {});
      setTimeout(end, waiting);
    });
  });
}

/* A line for the service itself (platform/rpi/tools/hr_service.c: "HRPI sound", "HRPI lines", ...), and its one line of
 * answer. A visit of its own beside the editor's link: it says that it does not want the pedal's console ("HRPS"), so it is
 * taken while an editor has it, and it ends with the answer. Only the lines of ASKS are sent, as they stand there. */
const ASKS = [/^HRPI (?:about|midis|midi|pair|links|voices)$/, /^HRPI link (?:[12]?[0-9]) (?:-1|[0-3]) (?:-1|[12]?[0-9])$/,/^HRPI sound(?: input=(?:left|right|stereo))?$/,
  /^HRPI midi (?:off|(?:hw|plughw):[A-Za-z0-9_,-]{1,32})$/, /^HRPI lines(?: [12])?(?: out=(?:mix|split))?$/,
  /^HRPI setup(?: (?:guitar|voice|both|shared|out=mix|out=split))?$/, /^HRPI level [12] (?:0|-(?:[1-9]|[12][0-9]|30)) [01]$/,
  /^HRPI inputtrim(?: (?:0|[1-9]|1[0-2]|-(?:[1-9]|[12][0-9]|30)))?$/, /^HRPI inputpeak$/,
  /^HRPI (?:slots|recent|clear|keep) [12]$/, /^HRPI protect [12] [01]$/, /^HRPI (?:target|actions) [12] (?:[12]?[0-9])$/,
  /^HRPI action [12] (?:[12]?[0-9]) (?:-1|[0-7])(?: (?:-|(?:[12]?[0-9]) (?:-1|[0-7]) [01](?: (?:0|[1-9][0-9]?|1[0-9]{2}|20[0-3]):[a-z0-9_]{1,23}:(?:-1:[01]|[0-6]:-?(?:0|[1-9][0-9]{0,4}))){0,8}))?$/,
  /^HRPI cbegin (?:[0-9]|1[0-4]) [1-9][0-9]{1,3} [!-&(-~](?:[ -&(-~]{0,21}[!-&(-~])?$/, /^HRPI cb (?:0|[1-9][0-9]{0,3}) (?:[0-9a-f]{2}){1,480}$/, /^HRPI cend [0-9a-f]{8}$/,
  /^HRPI (?:look [12]|names)$/, /^HRPI name [12] (?:-|[A-Za-z0-9._-](?:[A-Za-z0-9 ._-]{0,14}[A-Za-z0-9._-])?)$/];
const asks = line => typeof line === "string" && ASKS.some(r => r.test(line));
function ask(place, key, line, { connect = net.connect, waiting = 6000 } = {}) {
  if (!place || typeof place.host !== "string" || !Number.isInteger(place.port)) return Promise.reject(new PiError("no such place"));
  if (!asks(line)) return Promise.reject(new PiError("no such line for the service"));
  return new Promise((yes, no) => {
    const s = connect({ host: place.host, port: place.port });
    let got = Buffer.alloc(0), step = 0;
    const end = (error, answer) => { clearTimeout(timer); s.removeAllListeners(); s.on("error", () => {}); s.destroy(); if (error) no(new PiError(error)); else yes(answer); };
    const timer = setTimeout(() => end("the Raspberry Pi did not answer"), waiting);
    s.once("error", e => end(e && e.code === "ECONNREFUSED" ? "HyperRig is not running on that Raspberry Pi"
      : e && (e.code === "ENOTFOUND" || e.code === "EAI_AGAIN") ? "no Raspberry Pi of that name was found" : "the Raspberry Pi could not be reached"));
    s.on("close", () => end("the Raspberry Pi ended the connection"));
    s.on("data", piece => {
      got = Buffer.concat([got, piece]);
      for (let at; (at = got.indexOf(10)) >= 0;) {
        const text = got.subarray(0, at).toString("latin1").trim(), words = text.split(/\s+/);
        got = got.subarray(at + 1);
        if (step === 0 && text === "HRPI 0") { s.write("HRPS\n"); step = 1; }
        else if (step === 0 && words.length === 3 && words[0] === "HRPI" && words[1] === "1" && /^[0-9a-f]{32}$/.test(words[2])) {
          if (!Buffer.isBuffer(key) || key.length !== 32) { end("this Raspberry Pi wants its key"); return; }
          s.write("HRPS " + markOf(key, Buffer.from(words[2], "hex")).toString("hex") + "\n");
          step = 1;
        } else if (step === 1 && text === "HRPS ok") { s.write(line + "\n"); step = 2; }
        else if (step === 1 && text === "HRPI no") { end("the key is not this Raspberry Pi's"); return; }
        /* a service of before these lines takes the visit for an editor's: it says so, or that an editor is there */
        else if (step === 1) { end(text === "ERR busy" ? "the Raspberry Pi is in use by another editor" : "the HyperRig on this Raspberry Pi is an older one: install it again from this program"); return; }
        else if (step === 2 && /^HRPI [a-z]+(?: [\x20-\x7e]*)?$/.test(text) && text.length <= 900) { end(null, text); return; }
        else if (step === 2 && /^HRPI ERR /.test(text)) { end("the Raspberry Pi does not take that"); return; }
        else { end("what answers there is no HyperRig"); return; }
      }
      if (got.length > 1200) end("what answers there is no HyperRig");
    });
  });
}

/* The key, against the code of the minute that an editor which is in opened ("HRPI pair"): six digits, typed in place of the key.
 * Resolves with the key (32 bytes), or null when the Pi asks for none. The service ends the minute after one device, and after
 * three wrong codes. */
const codeOf = text => (typeof text === "string" && /^\d{3} ?\d{3}$/.test(text.trim()) ? text.trim().replace(" ", "") : null);
function pair(place, code, { connect = net.connect, waiting = 6000 } = {}) {
  if (!place || typeof place.host !== "string" || !Number.isInteger(place.port)) return Promise.reject(new PiError("no such place"));
  if (!codeOf(code)) return Promise.reject(new PiError("the code is six digits"));
  return new Promise((yes, no) => {
    const s = connect({ host: place.host, port: place.port });
    let got = Buffer.alloc(0), step = 0;
    const end = (error, key) => { clearTimeout(timer); s.removeAllListeners(); s.on("error", () => {}); s.destroy(); if (error) no(new PiError(error)); else yes(key); };
    const timer = setTimeout(() => end("the Raspberry Pi did not answer"), waiting);
    s.once("error", e => end(e && e.code === "ECONNREFUSED" ? "HyperRig is not running on that Raspberry Pi"
      : e && (e.code === "ENOTFOUND" || e.code === "EAI_AGAIN") ? "no Raspberry Pi of that name was found" : "the Raspberry Pi could not be reached"));
    s.on("close", () => end("the code is not right, or its minute is over"));
    s.on("data", piece => {
      got = Buffer.concat([got, piece]);
      for (let at; (at = got.indexOf(10)) >= 0;) {
        const text = got.subarray(0, at).toString("latin1").trim(), words = text.split(/\s+/);
        got = got.subarray(at + 1);
        if (step === 0 && text === "HRPI 0") { end(null, null); return; }
        if (step === 0 && words.length === 3 && words[0] === "HRPI" && words[1] === "1" && /^[0-9a-f]{32}$/.test(words[2])) { s.write("HRPC " + codeOf(code) + "\n"); step = 1; }
        else if (step === 1 && /^HRPC [0-9a-f]{64}$/.test(text)) { end(null, Buffer.from(text.slice(5), "hex")); return; }
        else if (step === 1 && text === "HRPI no") { end("the code is not right, or its minute is over"); return; }
        else { end(text === "ERR busy" ? "the Raspberry Pi is in use by another editor" : "what answers there is no HyperRig"); return; }
      }
      if (got.length > 256) end("what answers there is no HyperRig");
    });
  });
}

module.exports = { PORT, PiError, placeOf, labelOf, keyOf, markOf, link, find, everyoneOf, ask, asks, codeOf, pair };
