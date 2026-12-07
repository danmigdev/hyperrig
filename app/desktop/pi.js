/* The link to a HyperRig on a Raspberry Pi: a connection to the port of its service (platform/rpi/tools/hr_service.c), which
 * carries the editor's lines one way and the pedal's answers the other, as the pedal's serial port does. This process holds the
 * connection; the page, which has no network, asks for it through requests to its own origin (main.js, pi/...).
 *
 * One link at a time. Nothing is sent anywhere but to the place that was named, and nothing is kept. */
"use strict";
const net = require("node:net");

const PORT = 5155, OPENING = 5000, WAITING = 20000, ROOM = 1 << 20;
class PiError extends Error {}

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
    /* A new link to a place; one that was open is closed first. Resolves when the Pi took the connection. */
    open(place, opening = OPENING) {
      end("closed"); pieces = []; size = 0; over = null;
      if (!place || typeof place.host !== "string" || !Number.isInteger(place.port)) return Promise.reject(new PiError("no such place"));
      return new Promise((yes, no) => {
        const s = connect({ host: place.host, port: place.port });
        const timer = setTimeout(() => { s.destroy(); no(new PiError("the Raspberry Pi did not answer")); }, opening);
        s.once("connect", () => {
          clearTimeout(timer); socket = s; s.setNoDelay(true);
          s.on("data", piece => { pieces.push(piece); size += piece.length; if (size >= ROOM) s.pause(); give(); });
          s.on("close", () => { if (socket === s) end("the link to the Raspberry Pi ended"); });
          s.on("error", () => { if (socket === s) end("the link to the Raspberry Pi broke"); });
          yes();
        });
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

module.exports = { PORT, PiError, placeOf, labelOf, link };
