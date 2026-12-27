/* The install of HyperRig on a Raspberry Pi (pi-install.js) with an scp and an ssh of this test's own: nothing is started but
 * the password's helper itself, and nothing leaves this computer. */
"use strict";
const assert = require("node:assert/strict");
const childProcess = require("node:child_process");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { InstallError, installer, reason, helperText } = require("./pi-install.js");

const folder = fs.mkdtempSync(path.join(os.tmpdir(), "hr-pi-install-"));
const pack = path.join(folder, "hyperrig-rpi.tar.gz");
fs.writeFileSync(pack, "package");
const KEY = "ab".repeat(32), WORD = "p%a^s&s! \"word\" <x>|y";

/* A stand-in for a started program: it says `out` and `err` and ends with `code`; what it was given is kept. */
function stage(answers) {
  const calls = [];
  const spawn = (program, words, options) => {
    const child = new EventEmitter(), call = { program, words, env: options.env, given: "" };
    calls.push(call);
    child.stdout = new EventEmitter(); child.stderr = new EventEmitter();
    child.stdin = Object.assign(new EventEmitter(), { end(text) { call.given = text; } });
    const answer = answers[calls.length - 1] || { code: 0 };
    call.helper = fs.readFileSync(options.env.SSH_ASKPASS, "utf8");      // the helper is there while the program runs
    setImmediate(() => {
      if (answer.missing) { child.emit("error", Object.assign(new Error("spawn"), { code: "ENOENT" })); return; }
      if (answer.out) child.stdout.emit("data", answer.out);
      if (answer.err) child.stderr.emit("data", answer.err);
      child.emit("close", answer.code);
    });
    return child;
  };
  return { spawn, calls };
}
const failsWith = async (promise, text) => { await assert.rejects(promise, e => e instanceof InstallError && e.message.includes(text), text); };
const make = (answers, more = {}) => { const s = stage(answers); return { ...s, it: installer({ folder, pack, spawn: s.spawn, platform: "win32", ...more }) }; };

(async () => {
  /* the whole of it: the package copied, the script run with one sudo, the key taken */
  const said = [];
  let t = make([{ code: 0 }, { code: 0, out: "a key was made: /etc/hyperrig/key\nHyperRig runs as the service hyperrig\n" + KEY + "\n" }]);
  assert.deepEqual(await t.it.install({ host: "hyperrig.local", user: "hyperrig", password: WORD }, text => said.push(text)), { key: KEY });
  assert.deepEqual(said, ["Copying HyperRig to the Raspberry Pi…", "Installing it there…"]);
  assert.equal(t.calls.length, 2);
  /* a Pi as installed asks for no key: the script's last word is "open", and no key comes back */
  const open = make([{ code: 0 }, { code: 0, out: "HyperRig runs as the service hyperrig, for the user hyperrig\nopen\n" }]);
  assert.deepEqual(await open.it.install({ host: "hyperrig.local", user: "hyperrig", password: WORD }, () => {}), { key: null });
  const [copy, run] = t.calls;
  assert.ok(/scp(.exe)?$/.test(copy.program));
  assert.deepEqual(copy.words.slice(-2), [pack, "hyperrig@hyperrig.local:hyperrig-rpi.tar.gz"]);
  assert.ok(/ssh(.exe)?$/.test(run.program));
  assert.equal(run.words.at(-2), "hyperrig@hyperrig.local");
  const there = run.words.at(-1);
  assert.ok(there.includes("tar -xzf hyperrig-rpi.tar.gz") && there.includes("setup.sh prepare") && there.includes("setup.sh service hyperrig-rpi") && there.endsWith("setup.sh key'"));
  assert.equal((there.match(/sudo/g) || []).length, 1);
  for (const call of t.calls) {
    /* the password: in the environment of the helper and on sudo's connection, in no word and in no file */
    assert.ok(!call.words.join(" ").includes(WORD) && !call.words.join(" ").includes("p%a"));
    assert.equal(call.env.HR_PI_WORD, WORD);
    assert.equal(call.env.SSH_ASKPASS_REQUIRE, "force");
    assert.ok(call.words.includes("StrictHostKeyChecking=accept-new") && call.words.includes("PubkeyAuthentication=no"));
    assert.ok(call.words.some(w => w.startsWith("UserKnownHostsFile=" + folder)));
    assert.ok(!call.helper.includes(WORD) && !call.helper.includes("p%a") && call.helper.includes("HR_PI_WORD"));
  }
  assert.equal(copy.given, "");
  assert.equal(run.given, WORD + "\n");
  assert.equal(fs.existsSync(path.join(folder, "pi-ask.cmd")), false);                           // the helper is gone afterwards

  /* the helper itself, run as ssh runs it: it says the password as it is, whatever signs are in it */
  if (process.platform === "win32") {
    const helper = path.join(folder, "try-ask.cmd");
    fs.writeFileSync(helper, helperText("win32"));
    for (const word of [WORD, "plain", "100% & more", "a^b", "!bang!", "\"quoted\"", "/?", "tr ailing "]) {
      const prompt = "hyperrig@pi's password:";
      const out = childProcess.execFileSync(process.env.ComSpec || "cmd.exe", ["/d", "/c", helper, prompt], { env: { ...process.env, HR_PI_WORD: word }, encoding: "utf8" });
      assert.equal(out, word + "\r\n", word);
    }
  } else {
    const helper = path.join(folder, "try-ask.sh");
    fs.writeFileSync(helper, helperText("linux"), { mode: 0o700 });
    for (const word of [WORD, "plain", "a$b `c` \\d"]) assert.equal(childProcess.execFileSync(helper, ["question"], { env: { ...process.env, HR_PI_WORD: word }, encoding: "utf8" }), word + "\n", word);
  }

  /* what goes wrong, in a person's words; the helper is gone then too */
  for (const [answers, text] of [
    [[{ code: 255, err: "hyperrig@hyperrig.local: Permission denied (publickey,password).\n" }], "name or the password"],
    [[{ code: 255, err: "@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @\nHost key verification failed.\n" }], "not the one this program knew"],
    [[{ code: 255, err: "ssh: Could not resolve hostname nowhere.local: No such host is known.\n" }], "no Raspberry Pi of that name"],
    [[{ code: 255, err: "ssh: connect to host hyperrig.local port 22: Connection refused\n" }], "does not take logins"],
    [[{ code: 255, err: "ssh: connect to host hyperrig.local port 22: Connection timed out\n" }], "could not be reached"],
    [[{ code: 0 }, { code: 1, err: "Sorry, try again.\nsudo: no password was provided\n" }], "name or the password"],
    [[{ code: 0 }, { code: 1, err: "hyperrig is not in the sudoers file.\n" }], "may not change"],
    [[{ code: 0 }, { code: 0, out: "HyperRig runs as the service hyperrig\n" }], "did not say its key"],
    [[{ code: 0 }, { code: 3, err: "something else\n" }], "code 3"],
    [[{ missing: true }], "has no scp"],
  ]) {
    t = make(answers);
    await failsWith(t.it.install({ host: "hyperrig.local", user: "hyperrig", password: WORD }), text);
    assert.equal(fs.existsSync(path.join(folder, "pi-ask.cmd")), false);
  }

  /* what is not asked of a Pi at all */
  t = make([]);
  for (const [what, text] of [[{ host: "a b", user: "hyperrig", password: "x" }, "no name or address"], [{ host: "h;rm -rf x", user: "hyperrig", password: "x" }, "no name or address"],
    [{ host: "hyperrig.local", user: "root; x", password: "x" }, "no name of a user"], [{ host: "hyperrig.local", user: "-oProxyCommand=x", password: "x" }, "no name of a user"],
    [{ host: "hyperrig.local", user: "hyperrig", password: "" }, "password is missing"], [{ host: "hyperrig.local", user: "hyperrig", password: "a\nb" }, "password is missing"]])
    await failsWith(t.it.install(what), text);
  assert.equal(t.calls.length, 0);
  t = make([], { pack: path.join(folder, "none.tar.gz") });
  await failsWith(t.it.install({ host: "hyperrig.local", user: "hyperrig", password: "x" }), "carries no HyperRig");
  assert.equal(t.calls.length, 0);

  assert.ok(reason("", null).includes("stopped"));
  fs.rmSync(folder, { recursive: true, force: true });
  console.log("pi-install.js: ok");
})().catch(e => { console.error(e); process.exit(1); });
