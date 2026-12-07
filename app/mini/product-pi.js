/* A HyperRig on a Raspberry Pi as the editor's port, in the desktop program.
 *
 * The page has no network. The desktop program holds the connection to the Pi and gives the page four requests to its own
 * origin: pi/open, pi/write, pi/read and pi/close (pi/status says whether a Pi was named, and which). Here they are made into
 * what the editor's serial transport wants of a port: open, a stream to read, a stream to write, close. When a Pi was named,
 * that port is the one the page is given when it asks for the pedal's, and the editor goes on as with a pedal on a cable: the
 * same lines, the same answers. When none was named, or outside the desktop program, nothing changes. */
(() => {
  if (typeof navigator === "undefined" || !navigator.serial || typeof fetch !== "function") return;
  const post = (what, body) => fetch("pi/" + what, { method: "POST", cache: "no-store", body });
  let place = "";
  const asked = post("status").then(r => (r.ok ? r.json() : {})).then(s => { place = typeof s.place === "string" ? s.place : ""; }).catch(() => {});
  const failure = async (r, text) => {
    let said = "";
    try { said = (await r.json()).error || ""; } catch (e) {}
    const e = new Error(said ? said.charAt(0).toUpperCase() + said.slice(1) + "." : text);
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
  Object.defineProperty(navigator.serial, "requestPort", { configurable: true, value: async options => { await asked; return place ? port : own.requestPort(options); } });
  Object.defineProperty(navigator.serial, "getPorts", { configurable: true, value: async () => { await asked; return place ? [port] : own.getPorts(); } });
  /* For the page's own words: the name of the Pi that is the port, or "" when the port is a pedal's. */
  globalThis.hrPiPlace = () => place;
})();
