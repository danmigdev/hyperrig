/* The link to a Raspberry Pi (pi.js) against a service of this test's own on this computer: nothing leaves it. */
"use strict";
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const net = require("node:net");
const pi = require("./pi.js");

for (const [text, place] of [["hyperrig.local", { host: "hyperrig.local", port: 5155 }], ["192.168.1.99", { host: "192.168.1.99", port: 5155 }],
  ["hyperrig:6000", { host: "hyperrig", port: 6000 }], [" pi-4.lan ", { host: "pi-4.lan", port: 5155 }]]) assert.deepEqual(pi.placeOf(text), place, text);
for (const bad of [null, undefined, 5, {}, "", "a b", "http://hyperrig.local", "hyperrig.local/x", "hyperrig..local", "-x", "x-", "x:0", "x:65536", "x:y", "[::1]", "a@b", "x".repeat(300)])
  assert.equal(pi.placeOf(bad), null, String(bad));
assert.equal(pi.labelOf({ host: "hyperrig.local", port: 5155 }), "hyperrig.local");
assert.equal(pi.labelOf({ host: "h", port: 6000 }), "h:6000");
assert.equal(pi.labelOf(null), "");

/* the key: 64 hexadecimal digits; the mark is HMAC-SHA-256 of "hyperrig-pi-1" and the nonce (platform/rpi/core/hrkey.c, tests/test_rpi_key.py) */
const KEY = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff";
assert.equal(pi.keyOf(KEY).length, 32);
assert.equal(pi.keyOf(" " + KEY.toUpperCase() + "\n").toString("hex"), KEY);
for (const bad of [null, 5, "", KEY.slice(2), KEY + "00", "g" + KEY.slice(1)]) assert.equal(pi.keyOf(bad), null, String(bad));
assert.equal(pi.markOf(pi.keyOf(KEY), Buffer.from("000102030405060708090a0b0c0d0e0f", "hex")).toString("hex"),
  crypto.createHmac("sha256", Buffer.from(KEY, "hex")).update("hyperrig-pi-1").update(Buffer.from("000102030405060708090a0b0c0d0e0f", "hex")).digest("hex"));

const listen = handler => new Promise(yes => { const server = net.createServer(handler); server.listen(0, "127.0.0.1", () => yes(server)); });
const failsWith = async (promise, text) => { await assert.rejects(promise, e => e instanceof pi.PiError && e.message.includes(text), text); };

/* A service that greets as hr_service does and answers lines as the pedal's console does. key: its key, or null when it is open. */
function service(key, sockets) {
  return socket => {
    sockets.push(socket);
    const nonce = crypto.randomBytes(16);
    let have = "", through = !key;
    socket.write(key ? "HRPI 1 " + nonce.toString("hex") + "\n" : "HRPI 0\n");
    socket.on("data", piece => {
      have += piece;
      for (let at; (at = have.indexOf("\n")) >= 0; have = have.slice(at + 1)) {
        const line = have.slice(0, at);
        if (!through) {
          if (line === "HRPI " + pi.markOf(key, nonce).toString("hex")) { through = true; socket.write("HRPI ok\n"); } else socket.end("HRPI no\n");
        } else if (line === "PING") socket.write("PONG tankm_fw test\n");
        else if (line === "LONG") socket.write("x".repeat(300000) + "\n");
        else if (line === "BYE") socket.end("going\n");
        else socket.write("ERR " + line + "\n");
      }
    });
    socket.on("error", () => {});
  };
}

(async () => {
  const sockets = [];
  const server = await listen(service(null, sockets));
  const place = { host: "127.0.0.1", port: server.address().port };
  const link = pi.link();
  assert.equal(link.isOpen(), false);
  await failsWith(link.read(10), "no link");
  await failsWith(link.write("PING\n"), "no link");
  await failsWith(link.open({ host: 5, port: 1 }), "no such place");

  await link.open(place);
  assert.equal(link.isOpen(), true);
  assert.equal((await link.read(60)).length, 0);                       // nothing came: an empty piece after the wait
  await link.write("PING\n");
  assert.equal(String(await link.read()), "PONG tankm_fw test\n");     // the greeting is not the editor's to see
  const waits = link.read(5000);                                       // a read that waits is given what comes
  await failsWith(link.read(10), "waiting already");
  await link.write("WHAT\n");
  assert.equal(String(await waits), "ERR WHAT\n");
  await link.write("LONG\n");                                          // a long answer comes in pieces, in order, whole
  let long = "";
  while (!long.endsWith("\n")) long += String(await link.read(5000));
  assert.equal(long.length, 300001);
  assert.ok(/^x+\n$/.test(long));

  await link.write("BYE\n");                                           // the Pi ends the link: what it said last is still read
  let last = "";
  for (;;) { try { last += String(await link.read(2000)); } catch (e) { assert.ok(e instanceof pi.PiError); assert.ok(e.message.includes("ended")); break; } }
  assert.equal(last, "going\n");
  assert.equal(link.isOpen(), false);
  await failsWith(link.write("PING\n"), "ended");

  await link.open(place);                                              // a new link after the old one
  await link.write("PING\n");
  assert.equal(String(await link.read()), "PONG tankm_fw test\n");
  const open = link.read(5000);
  link.close();                                                        // closing ends a read that waits
  await failsWith(open, "closed");
  assert.equal(link.isOpen(), false);

  await link.open(place);                                              // opening again closes what was open
  await link.open(place, pi.keyOf(KEY));                               // a key that an open service does not ask for does no harm
  await link.write("PING\n");
  assert.equal(String(await link.read()), "PONG tankm_fw test\n");
  link.close();

  for (const s of sockets) s.destroy();
  await new Promise(yes => server.close(yes));
  await failsWith(pi.link().open(place, null, 2000), "not running");    // nothing listens there any more

  /* a service with a key */
  const keyed = await listen(service(pi.keyOf(KEY), sockets));
  const locked = { host: "127.0.0.1", port: keyed.address().port };
  await failsWith(link.open(locked), "wants its key");
  await failsWith(link.open(locked, Buffer.alloc(32, 7)), "not this Raspberry Pi's");
  assert.equal(link.isOpen(), false);
  await link.open(locked, pi.keyOf(KEY));
  await link.write("PING\n");
  assert.equal(String(await link.read()), "PONG tankm_fw test\n");
  link.close();
  for (const s of sockets) s.destroy();
  await new Promise(yes => keyed.close(yes));

  /* what answers there is something else, or says it is in use */
  for (const [said, text] of [["220 some other service\n", "no HyperRig"], ["ERR busy\n", "in use"], ["x".repeat(400), "no HyperRig"]]) {
    const other = await listen(socket => { sockets.push(socket); socket.on("error", () => {}); socket.write(said); });
    await failsWith(link.open({ host: "127.0.0.1", port: other.address().port }, null, 2000), text);
    for (const s of sockets) s.destroy();
    await new Promise(yes => other.close(yes));
  }

  /* a place that takes the connection never: the opening gives up */
  const never = pi.link({ connect: () => { const s = new net.Socket(); s.destroy = () => {}; return s; } });
  await failsWith(never.open({ host: "nowhere", port: 1 }, null, 40), "did not answer");

  /* the search: "HRPI?" to everyone on each network the computer is in, and who answers as the service does. A socket of this
   * test's own: nothing is sent. */
  assert.deepEqual(pi.everyoneOf({ a: [{ family: "IPv4", internal: false, address: "192.168.1.3", netmask: "255.255.255.0" }, { family: "IPv6", internal: false, address: "fe80::1", netmask: "ffff::" }],
    lo: [{ family: "IPv4", internal: true, address: "127.0.0.1", netmask: "255.0.0.0" }], b: [{ family: "IPv4", internal: false, address: "10.20.30.40", netmask: "255.255.0.0" }],
    odd: [{ family: "IPv4", internal: false, address: "x", netmask: "255.0.0.0" }, null] }), ["255.255.255.255", "192.168.1.255", "10.20.255.255"]);
  assert.deepEqual(pi.everyoneOf(null), ["255.255.255.255"]);
  const sent = [];
  let heard = null, closed = 0;
  const socketOf = () => ({
    on(what, f) { if (what === "message") heard = f; },
    bind(port, f) { assert.equal(port, 0); setImmediate(f); },
    setBroadcast(on) { assert.equal(on, true); },
    send(text, port, to, f) { sent.push([text, port, to]); f(); },
    close() { closed++; },
  });
  const looking = pi.find({ socketOf, interfaces: () => ({ a: [{ family: "IPv4", internal: false, address: "192.168.1.3", netmask: "255.255.255.0" }] }), waiting: 60,
    lookup: (name, options, f) => { assert.equal(options.family, 4); if (name === "hyperrig.local") f(null, "192.168.1.99"); else if (name === "other.local") f(null, "192.168.1.7"); else f(new Error("none")); } });
  await new Promise(yes => setTimeout(yes, 15));
  assert.deepEqual(sent, [["HRPI?\n", 5155, "255.255.255.255"], ["HRPI?\n", 5155, "192.168.1.255"]]);
  heard(Buffer.from("HRPI! 1 5155 1.5.0 hyperrig\n"), { address: "192.168.1.99" });        // its name leads to it: the name is the place
  heard(Buffer.from("HRPI! 1 5155 1.5.0 hyperrig\n"), { address: "192.168.1.99" });        // once
  heard(Buffer.from("HRPI! 0 6000 - other\n"), { address: "192.168.1.50" });               // its name leads elsewhere: the address stays
  heard(Buffer.from("HRPI! 0 5155 1.5.0 -\n"), { address: "192.168.1.60" });               // no name
  for (const no of ["HRPI 1 5155 1.5.0 x\n", "HRPI! 2 5155 1.5.0 x\n", "HRPI! 1 0 1.5.0 x\n", "HRPI! 1 5155 1.5.0 x y\n", "HRPI! 1 5155 <b> x\n", "HRPI! 1 5155 1.5.0 x/..\n", "x".repeat(300)])
    heard(Buffer.from(no), { address: "192.168.1.70" });
  heard(Buffer.from("HRPI! 1 5155 1.5.0 six\n"), { address: "fe80::1" });                  // not an address of the kind that was asked
  assert.deepEqual(await looking, [{ place: "hyperrig.local", keyed: true, version: "1.5.0", name: "hyperrig", address: "192.168.1.99" },
    { place: "192.168.1.50:6000", keyed: false, version: "", name: "other", address: "192.168.1.50" },
    { place: "192.168.1.60", keyed: false, version: "1.5.0", name: "", address: "192.168.1.60" }]);
  assert.equal(closed, 1);
  assert.deepEqual(await pi.find({ socketOf: () => { throw new Error("no socket"); } }), []);

  /* a line for the service itself: a visit beside the editor's, which says that it does not want the console */
  assert.equal(pi.asks("HRPI sound input=stereo"), true);
  assert.equal(pi.asks("HRPI sound input=stereo input=right"), false);
  for (const q of ["inputpeak", "inputtrim", "inputtrim -30", "inputtrim -1", "inputtrim 0", "inputtrim 12"])
    assert.equal(pi.asks("HRPI " + q), true, q);
  for (const q of ["inputpeak 1", "inputtrim -31", "inputtrim 13", "inputtrim 1.2", "inputtrim -0", "inputtrim 1 1", "inputtrim 0\nHRPI clear 1"])
    assert.equal(pi.asks("HRPI " + q), false, q);
  for (const q of ["setup", "setup guitar", "setup both", "setup voice", "setup shared", "setup out=mix", "level 1 -30 0", "level 2 0 1",
    "slots 1", "target 2 29", "action 1 0 -1", "action 2 1 7 28 -1 0 0:amp:-1:1 12:eq:3:-12", "actions 2 12", "action 1 9 2 -", "keep 1", "recent 2", "protect 1 0", "clear 2"])
    assert.equal(pi.asks("HRPI " + q), true, q);
  for (const q of ["setup left", "setup voice both", "setup out=mono", "level 1 -31 0", "level 2 1 0", "level 0 0 0", "slots 3",
    "target 2 30", "action 1 0 8", "action 2 1 7 0 1 2", "action 2 0 -1 1 0 1 1:a:7:1", "action 1 0 -1 1 0 1 204:amp:0:1",
    "action 2 0 -1 1 0 1 1:eq:-1:2", "protect 2 2", "action 1 0 -1 1 0 1" + " 1:eq:0:1".repeat(9)])
    assert.equal(pi.asks("HRPI " + q), false, q);
  for (const good of ["HRPI about", "HRPI midis", "HRPI sound", "HRPI midi", "HRPI sound input=left", "HRPI sound input=right", "HRPI midi off", "HRPI midi hw:pisound", "HRPI lines", "HRPI lines 2", "HRPI lines 1", "HRPI lines 2 out=split", "HRPI lines out=mix",
    "HRPI look 1", "HRPI look 2", "HRPI names", "HRPI name 1 Guitar", "HRPI name 2 Lead Vox", "HRPI name 2 -", "HRPI name 1 a", "HRPI name 1 Mic_2.b-c 16 let"]) assert.equal(pi.asks(good), true, good);
  for (const bad of ["HRPI look", "HRPI look 3", "HRPI look 1 2", "HRPI names 1", "HRPI name 1", "HRPI name 3 Bass", "HRPI name 1  Pad", "HRPI name 1 Pad ", "HRPI name 1 it's",
    "HRPI name 1 seventeen letters!", "HRPI name 1 abcdefghijklmnopq", "HRPI name 1 Mic\nPSAVE 3 x",
    /* the sound is always on, on the Pisound: an editor neither turns it off nor chooses the card */
    "HRPI cards", "HRPI sound on", "HRPI sound off", "HRPI sound on card=hw:pisound input=right", "HRPI sound off input=left", "HRPI sound card=hw:pisound",
    "HRPI sound card=hw:pisound input=left"]) assert.equal(pi.asks(bad), false, bad);
  for (const bad of ["PING", "HRPI", "HRPI sound mute", "HRPI sound on card=x", "HRPI sound on\nPSAVE 3 x", "HRPI sound on card=hw:a b", "HRPI midi", "HRPI about x", "hrpi about", " HRPI about", "HRPI lines 3", "HRPI lines 2 out=both", "HRPI lines\nPSAVE 3 x", null, 5])
    assert.equal(pi.asks(bad), bad === "HRPI midi", String(bad));
  const side = (key, answers, seen) => socket => {
    const nonce = crypto.randomBytes(16);
    let got = "", step = key ? 0 : 1;
    sockets.push(socket);
    socket.on("error", () => {});
    socket.write(key ? "HRPI 1 " + nonce.toString("hex") + "\n" : "HRPI 0\n");
    socket.on("data", piece => {
      got += piece.toString("latin1");
      for (let at; (at = got.indexOf("\n")) >= 0;) {
        const text = got.slice(0, at); got = got.slice(at + 1);
        seen.push(text.replace(/[0-9a-f]{64}/, "MARK"));
        if (step === 0) {
          if (text === "HRPS " + pi.markOf(Buffer.from(key, "hex"), nonce).toString("hex")) { step = 2; socket.write("HRPS ok\n"); } else { socket.write("HRPI no\n"); socket.end(); }
        } else if (step === 1 && text === "HRPS") { step = 2; socket.write("HRPS ok\n"); }
        else if (step === 2) socket.write(answers[text] || "HRPI ERR no such line\n");
        else socket.write("ERR busy\n");
      }
    });
  };
  const answers = { "HRPI sound": "HRPI sound on card=hw:pisound input=left playing=1\n", "HRPI sound input=right": "HRPI sound on card=hw:pisound input=right playing=0 why=hw:pisound: No such device\n",
    "HRPI about": "x".repeat(2000) + "\n", "HRPI midis": "something else\n" };
  let seen = [];
  const asked = await listen(side(null, answers, seen)), there = { host: "127.0.0.1", port: asked.address().port };
  assert.equal(await pi.ask(there, null, "HRPI sound"), "HRPI sound on card=hw:pisound input=left playing=1");
  assert.deepEqual(seen, ["HRPS", "HRPI sound"]);
  assert.equal(await pi.ask(there, null, "HRPI sound input=right"), "HRPI sound on card=hw:pisound input=right playing=0 why=hw:pisound: No such device");
  await failsWith(pi.ask(there, null, "HRPI midi off"), "does not take that");
  await failsWith(pi.ask(there, null, "HRPI about"), "no HyperRig");
  await failsWith(pi.ask(there, null, "HRPI midis"), "no HyperRig");
  seen.length = 0;
  await failsWith(pi.ask(there, null, "PSAVE 3 x"), "no such line");                       // nothing but the service's lines, and nothing is sent
  await failsWith(pi.ask(there, null, "HRPI sound mute"), "no such line");
  await failsWith(pi.ask(there, null, "HRPI sound off"), "no such line");
  await failsWith(pi.ask(there, null, "HRPI cards"), "no such line");
  await failsWith(pi.ask({ host: 5 }, null, "HRPI sound"), "no such place");
  assert.deepEqual(seen, []);
  for (const s of sockets) s.destroy();
  await new Promise(yes => asked.close(yes));
  seen = [];
  const askedKeyed = await listen(side(KEY, answers, seen)), besideLocked = { host: "127.0.0.1", port: askedKeyed.address().port };
  assert.equal(await pi.ask(besideLocked, pi.keyOf(KEY), "HRPI sound"), "HRPI sound on card=hw:pisound input=left playing=1");
  assert.deepEqual(seen, ["HRPS MARK", "HRPI sound"]);
  await failsWith(pi.ask(besideLocked, null, "HRPI sound"), "wants its key");
  await failsWith(pi.ask(besideLocked, Buffer.alloc(32, 7), "HRPI sound"), "not this Raspberry Pi's");
  for (const s of sockets) s.destroy();
  await new Promise(yes => askedKeyed.close(yes));
  /* a service of before these lines takes "HRPS" for a wrong mark, or for a line of the pedal: the word is to install again */
  const older = await listen(socket => { sockets.push(socket); socket.on("error", () => {}); socket.write("HRPI 0\n"); socket.on("data", () => socket.write("ERR HRPS\n")); });
  const olderPlace = { host: "127.0.0.1", port: older.address().port };
  await failsWith(pi.ask(olderPlace, null, "HRPI sound"), "an older one");
  for (const s of sockets) s.destroy();
  await new Promise(yes => older.close(yes));
  await failsWith(pi.ask(olderPlace, null, "HRPI sound", { waiting: 2000 }), "not running");

  /* the key for the code of the minute: six digits, with a space in the middle or none; the service gives the key once */
  assert.equal(pi.codeOf("123456"), "123456");
  assert.equal(pi.codeOf(" 123 456 "), "123456");
  for (const bad of ["12345", "1234567", "12 3456", "abcdef", KEY, null]) assert.equal(pi.codeOf(bad), null, String(bad));
  let minute = { code: "424242", open: true };
  const pairing = await listen(socket => {
    sockets.push(socket);
    socket.on("error", () => {});
    socket.write("HRPI 1 " + crypto.randomBytes(16).toString("hex") + "\n");
    socket.on("data", piece => {
      const text = piece.toString("latin1").trim();
      if (minute.open && text === "HRPC " + minute.code) { socket.write("HRPC " + KEY + "\n"); minute.open = false; } else socket.write("HRPI no\n");
      socket.end();
    });
  });
  const pairPlace = { host: "127.0.0.1", port: pairing.address().port };
  assert.equal((await pi.pair(pairPlace, "424 242")).toString("hex"), KEY);
  await failsWith(pi.pair(pairPlace, "424242"), "minute is over");                     // once
  minute = { code: "424242", open: true };
  await failsWith(pi.pair(pairPlace, "111111"), "not right");
  await failsWith(pi.pair(pairPlace, "12345"), "six digits");
  for (const s of sockets) s.destroy();
  await new Promise(yes => pairing.close(yes));
  const openOne = await listen(socket => { sockets.push(socket); socket.on("error", () => {}); socket.write("HRPI 0\n"); });
  assert.equal(await pi.pair({ host: "127.0.0.1", port: openOne.address().port }, "424242"), null);   // a Pi that asks for no key
  for (const s of sockets) s.destroy();
  await new Promise(yes => openOne.close(yes));
  assert.equal(pi.asks("HRPI pair"), true);
  console.log("pi.js: ok");
})().catch(e => { console.error(e); process.exit(1); });
