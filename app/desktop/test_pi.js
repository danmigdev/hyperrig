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
  console.log("pi.js: ok");
})().catch(e => { console.error(e); process.exit(1); });
