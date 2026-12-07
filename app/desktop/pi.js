/* The link to a HyperRig on a Raspberry Pi: a connection to the port of its service (platform/rpi/tools/hr_service.c), which
 * carries the editor's lines one way and the pedal's answers the other, as the pedal's serial port does. This process holds the
 * connection; the page, which has no network, asks for it through requests to its own origin (main.js, pi/...).
 *
 * One link at a time. Nothing is sent anywhere but to the place that was named, and nothing is kept. */
"use strict";
const crypto = require("node:crypto");
const net = require("node:net");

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

module.exports = { PORT, PiError, placeOf, labelOf, keyOf, markOf, link };
