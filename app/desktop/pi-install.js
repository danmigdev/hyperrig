/* HyperRig put on a Raspberry Pi from this program, over the network.
 *
 * The package this program carries is copied to the Pi and the package's own script installs it there: the system's own scp and
 * ssh do the carrying, with the name and the password of the Pi's user. The password is used for this and is not kept: it is
 * never in a command's words nor in a file; it reaches ssh through the environment of the one helper that ssh asks, and the
 * Pi's sudo through the connection itself. The Pi's host key is noted at the first connection, in this program's own folder,
 * and a Pi that shows another key later is not talked to.
 *
 * What comes back is the Pi's key (pi.js) when the Pi has one on (setup.sh key on), with which the editor reaches it afterwards,
 * or none: as installed, a Pi is open to its network, as a pedal is to its cable. */
"use strict";
const childProcess = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const USER = /^[a-z_][a-z0-9_-]{0,31}$/, WORD = /^[^\r\n\0]{1,256}$/, KEY = /^[0-9a-f]{64}$/;
const REMOTE = "hyperrig-rpi.tar.gz", FOLDER = "hyperrig-rpi";
class InstallError extends Error {}

/* The helper that ssh asks for the password. On Windows a command file with delayed expansion: what the variable holds is said
 * as it is, whatever signs are in it. */
const helperText = platform => (platform === "win32" ? "@echo off\r\nsetlocal EnableDelayedExpansion\r\necho(!HR_PI_WORD!\r\n" : "#!/bin/sh\nprintf '%s\\n' \"$HR_PI_WORD\"\n");

/* What ssh and scp said when they failed, in a person's words. */
function reason(said, code) {
  if (/Permission denied|Authentication failed|incorrect password|Sorry, try again/i.test(said)) return "the name or the password of the Raspberry Pi's user is not right";
  if (/REMOTE HOST IDENTIFICATION HAS CHANGED|Host key verification failed/i.test(said)) return "the Raspberry Pi at that name is not the one this program knew: nothing was sent";
  if (/Could not resolve hostname|Name or service not known|No such host/i.test(said)) return "no Raspberry Pi of that name was found";
  if (/Connection refused/i.test(said)) return "the Raspberry Pi does not take logins over the network (SSH is off)";
  if (/timed out|No route to host|Network is unreachable/i.test(said)) return "the Raspberry Pi could not be reached";
  if (/not in the sudoers|may not run sudo/i.test(said)) return "that user may not change the Raspberry Pi's system";
  if (/no space left/i.test(said)) return "the Raspberry Pi's card is full";
  return "the install did not go through (" + (code === null ? "stopped" : "code " + code) + ")";
}

/* folder: where this program may keep the host keys and the helper; pack: the package's file; spawn: for tests. */
/* The system's own ssh and scp: on Windows the ones of the system's folder, so that another one on the path is not taken. */
function own(name, platform = process.platform) {
  if (platform !== "win32") return name;
  const there = path.join(process.env.SystemRoot || "C:\\Windows", "System32", "OpenSSH", name + ".exe");
  return fs.existsSync(there) ? there : name;
}

function installer({ folder, pack, spawn = childProcess.spawn, ssh = own("ssh"), scp = own("scp"), platform = process.platform }) {
  const known = path.join(folder, "pi-known-hosts"), helper = path.join(folder, platform === "win32" ? "pi-ask.cmd" : "pi-ask.sh");
  function prepare() {
    fs.mkdirSync(folder, { recursive: true });
    /* ssh asks one program for the password: the helper says what the environment holds, as it is, and nothing else. The file
     * has nothing of the password in it. */
    fs.writeFileSync(helper, helperText(platform), { mode: 0o700 });
  }
  const options = ["-o", "UserKnownHostsFile=" + known, "-o", "StrictHostKeyChecking=accept-new", "-o", "PreferredAuthentications=password,keyboard-interactive",
    "-o", "PubkeyAuthentication=no", "-o", "NumberOfPasswordPrompts=1", "-o", "ConnectTimeout=10"];
  function go(program, words, password, given) {
    return new Promise((yes, no) => {
      let out = "", err = "", child;
      const env = { ...process.env, SSH_ASKPASS: helper, SSH_ASKPASS_REQUIRE: "force", DISPLAY: process.env.DISPLAY || "none", HR_PI_WORD: password };
      try { child = spawn(program, words, { env, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] }); }
      catch (e) { no(new InstallError("this computer has no " + path.parse(program).name + " to reach the Raspberry Pi with")); return; }
      child.on("error", e => no(new InstallError(e && e.code === "ENOENT" ? "this computer has no " + path.parse(program).name + " to reach the Raspberry Pi with" : "the install could not be started")));
      child.stdout.on("data", d => { out += d; });
      child.stderr.on("data", d => { err += d; });
      child.on("close", code => (code === 0 ? yes(out) : no(new InstallError(reason(err + out, code)))));
      child.stdin.on("error", () => {});
      child.stdin.end(given || "");
    });
  }
  return {
    /* { host, port } of pi.js's placeOf is not asked here: ssh has its own port. say(text): what is being done, for the person. */
    async install({ host, user, password }, say = () => {}) {
      if (typeof host !== "string" || !/^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$/.test(host)) throw new InstallError("that is no name or address of a Raspberry Pi");
      if (typeof user !== "string" || !USER.test(user)) throw new InstallError("that is no name of a user of the Raspberry Pi");
      if (typeof password !== "string" || !WORD.test(password)) throw new InstallError("the password is missing");
      if (!fs.existsSync(pack)) throw new InstallError("this program carries no HyperRig for a Raspberry Pi");
      prepare();
      const at = user + "@" + host;
      try {
        say("Copying HyperRig to the Raspberry Pi…");
        await go(scp, [...options, pack, at + ":" + REMOTE], password);
        say("Installing it there…");
        /* one sudo for the whole of it, its password on the connection; the script's last word is the key, or "open" when the Pi
         * asks for none (as installed: an editor on the network reaches it as one on a cable reaches a pedal) */
        const there = "rm -rf " + FOLDER + " && tar -xzf " + REMOTE + " && rm -f " + REMOTE + " && sudo -S -p '' sh -c 'sh " + FOLDER + "/setup.sh prepare && sh " + FOLDER +
          "/setup.sh service " + FOLDER + " && sh " + FOLDER + "/setup.sh key'";
        const said = await go(ssh, [...options, at, there], password, password + "\n");
        const key = said.trim().split(/\r?\n/).pop().trim();
        if (key === "open") return { key: null };
        if (!KEY.test(key)) throw new InstallError("the Raspberry Pi did not say its key");
        return { key };
      } finally {
        try { fs.rmSync(helper, { force: true }); } catch (e) { /* it holds nothing */ }
      }
    },
  };
}

module.exports = { InstallError, installer, reason, helperText };
