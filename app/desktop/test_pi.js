/* The link to a Raspberry Pi (pi.js) against a service of this test's own on this computer: nothing leaves it. */
"use strict";
const assert = require("node:assert/strict");
const net = require("node:net");
const pi = require("./pi.js");

for (const [text, place] of [["hyperrig.local", { host: "hyperrig.local", port: 5155 }], ["192.168.1.99", { host: "192.168.1.99", port: 5155 }],
  ["hyperrig:6000", { host: "hyperrig", port: 6000 }], [" pi-4.lan ", { host: "pi-4.lan", port: 5155 }]]) assert.deepEqual(pi.placeOf(text), place, text);
for (const bad of [null, undefined, 5, {}, "", "a b", "http://hyperrig.local", "hyperrig.local/x", "hyperrig..local", "-x", "x-", "x:0", "x:65536", "x:y", "[::1]", "a@b", "x".repeat(300)])
  assert.equal(pi.placeOf(bad), null, String(bad));
assert.equal(pi.labelOf({ host: "hyperrig.local", port: 5155 }), "hyperrig.local");
assert.equal(pi.labelOf({ host: "h", port: 6000 }), "h:6000");
assert.equal(pi.labelOf(null), "");

const listen = handler => new Promise(yes => { const server = net.createServer(handler); server.listen(0, "127.0.0.1", () => yes(server)); });
const failsWith = async (promise, text) => { await assert.rejects(promise, e => e instanceof pi.PiError && e.message.includes(text), text); };

(async () => {
  /* a service that answers lines as the pedal's console does */
  const sockets = [];
  const server = await listen(socket => {
    sockets.push(socket);
    let have = "";
    socket.on("data", piece => {
      have += piece;
      for (let at; (at = have.indexOf("\n")) >= 0; have = have.slice(at + 1)) {
        const line = have.slice(0, at);
        if (line === "PING") socket.write("PONG tankm_fw test\n");
        else if (line === "LONG") socket.write("x".repeat(300000) + "\n");
        else if (line === "BYE") socket.end("going\n");
        else socket.write("ERR " + line + "\n");
      }
    });
    socket.on("error", () => {});
  });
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
  assert.equal(String(await link.read()), "PONG tankm_fw test\n");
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
  await link.open(place);
  await link.write("PING\n");
  assert.equal(String(await link.read()), "PONG tankm_fw test\n");
  link.close();

  for (const s of sockets) s.destroy();
  await new Promise(yes => server.close(yes));
  await failsWith(pi.link().open(place, 2000), "not running");          // nothing listens there any more

  /* a place that takes the connection never: the opening gives up */
  const never = pi.link({ connect: () => { const s = new net.Socket(); s.destroy = () => {}; return s; } });
  await failsWith(never.open({ host: "nowhere", port: 1 }, 40), "did not answer");
  console.log("pi.js: ok");
})().catch(e => { console.error(e); process.exit(1); });
