/* The desktop editor of HyperRig, for a TANK-MINI and a Raspberry Pi: a window with the editor's page, which is in this folder and was checked
 * by its builder. The page runs in a sandbox, without Node and without the network; it reaches the pedal through the serial
 * interface it uses in a browser, and the pedal's port is the only one it is given; over Bluetooth, which the page also uses as
 * in a browser, the only device it is given is one that says the pedal's name. Nothing is sent anywhere, unless the person
 * presses Browse TONE3000: then this process, not the page, talks to TONE3000 (tone3000.js), and TONE3000's own page opens in a
 * window of its own; or Browse Patchstorage: then this process asks Patchstorage (patchstorage.js), and only reads.
 *
 * The installer is a page of its own (app/installer), with the pedal's MIDI port; it has the firmware and the loader with it and
 * keeps its copies of the pedal in this computer's profile (store.js). --install starts with it.
 *
 * Switches, for checks: --no-pedal gives the page no port and no Bluetooth device and looks for no Raspberry Pi on the network (one
 * kept in the profile, pi.json, is still used, for trials), --off-screen opens the window outside the screens, --profile=FOLDER
 * keeps the settings and the log there, and with --off-screen --tone3000=ADDRESS is a simulated TONE3000 and --patchstorage=ADDRESS
 * a simulated Patchstorage.
 *
 * The editor's port can be a HyperRig on a Raspberry Pi of this network instead of a pedal on a cable: this process holds the
 * connection (pi.js), and the page, which has no network, sends and takes the pedal's lines through requests to its own origin
 * (pi/open, pi/write, pi/read, pi/close). Which Pi is chosen in the editor (pi/choose, pi/forget) and kept; --pi=NAME (or
 * NAME:PORT), with --pi-key=DIGITS, names one for this start and leaves no choice. With no Pi, those requests answer that there
 * is none. */
"use strict";
const { app, BrowserWindow, Menu, WebContentsView, dialog, protocol, safeStorage, screen, session, shell } = require("electron");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const rules = require("./rules.js");
const { store: storeIn, SIZE: FLASH_SIZE } = require("./store.js");
const t3k = require("./tone3000.js");
const pi = require("./pi.js");
const piInstall = require("./pi-install.js");
const share = require("./patchstorage.js");

const EDITOR = path.join(__dirname, "editor");
const NO_PEDAL = app.commandLine.hasSwitch("no-pedal");
const OFF_SCREEN = app.commandLine.hasSwitch("off-screen");
let manifest = null, win = null, log = null, zoom = { auto: true }, copies = null;

app.setName("HyperRig");
if (app.commandLine.getSwitchValue("profile")) app.setPath("userData", path.resolve(app.commandLine.getSwitchValue("profile")));
for (const name of ["disable-background-networking", "disable-component-update", "disable-domain-reliability", "disable-sync", "no-pings"])
  app.commandLine.appendSwitch(name);
if (OFF_SCREEN) {
  app.commandLine.appendSwitch("disable-backgrounding-occluded-windows");
  app.commandLine.appendSwitch("disable-features", "CalculateNativeWinOcclusion");
}
protocol.registerSchemesAsPrivileged([{ scheme: rules.SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true } }]);

/* The editor's files, each as its builder left it. */
const files = new Map();
function load() {
  manifest = JSON.parse(fs.readFileSync(path.join(__dirname, "manifest.json"), "utf8"));
  for (const [name, hash] of Object.entries(manifest.files)) {
    const raw = fs.readFileSync(path.join(EDITOR, ...name.split("/")));
    if (crypto.createHash("sha256").update(raw).digest("hex") !== hash) throw new Error(name);
    files.set(name, raw);
  }
  if (!files.has("web/index.html")) throw new Error("web/index.html");
  for (const [name, hash] of Object.entries(manifest.installer || {})) {
    const raw = fs.readFileSync(path.join(__dirname, "installer", ...name.split("/")));
    if (crypto.createHash("sha256").update(raw).digest("hex") !== hash) throw new Error("installer/" + name);
    files.set("installer/" + name, raw);
  }
  if (manifest.installer) copies = storeIn(path.join(app.getPath("userData"), "pedals"));
}
const hasInstaller = () => files.has("installer/index.html");

/* The page's diagnostic lines stay on this computer: one file per start, the last twenty. */
const LOG_LIMIT = 20 * 1024 * 1024;
function openLog() {
  const folder = path.join(app.getPath("userData"), "logs");
  fs.mkdirSync(folder, { recursive: true });
  const old = fs.readdirSync(folder).filter(n => /^editor-.*\.jsonl$/.test(n)).sort();
  for (const name of old.slice(0, Math.max(0, old.length - 19))) fs.rmSync(path.join(folder, name), { force: true });
  log = { folder, file: path.join(folder, `editor-${new Date().toISOString().replace(/[:.]/g, "-")}.jsonl`), size: 0 };
}
function writeLog(rows) {
  if (!log || !rows.length || log.size > LOG_LIMIT) return;
  const text = rows.join("\n") + "\n";
  log.size += text.length;
  try { fs.appendFileSync(log.file, text); } catch (e) { log = { ...log, size: Infinity }; }
}
const note = (kind, more) => writeLog([JSON.stringify({ t: new Date().toISOString(), kind: "app_" + kind, ...more })]);

/* Each port the system lists, once, in the log: its form, so that a pedal that is not found can be explained. */
const described = new Set();
function describe(device, pedal) {
  const text = JSON.stringify(device);
  if (described.has(text) || described.size > 50) return;
  described.add(text);
  const instance = String((device && (device.deviceInstanceId || device.device_instance_id)) || "");
  note("port", { pedal, keys: Object.keys(device || {}), instance: instance.split("\\").slice(0, 2).join("\\"), vendor: device && (device.vendorId ?? device.vendor_id) });
}

/* A HyperRig on a Raspberry Pi as the editor's port: the one a switch names (--pi=NAME, with --pi-key=DIGITS when it wants its
 * key), or the one that was chosen in the editor. A choice is kept in this user's folder of this computer, and its key only with
 * the system's own protection: where that is not there, the key lasts until the program ends. */
const piFixed = pi.placeOf(app.commandLine.getSwitchValue("pi")), piFixedKey = pi.keyOf(app.commandLine.getSwitchValue("pi-key")), piLink = pi.link();
let piKept = null;                                      // { place: "name", key: Buffer or null }, read once
let piInstalling = false;
function piChoice() {
  if (piFixed) return { place: piFixed, key: piFixedKey, fixed: true };
  if (piKept === null) {
    piKept = false;
    try {
      const said = JSON.parse(fs.readFileSync(path.join(app.getPath("userData"), "pi.json"), "utf8")), place = pi.placeOf(said.place);
      let key = null;
      try { if (said.key && safeStorage.isEncryptionAvailable()) key = pi.keyOf(safeStorage.decryptString(Buffer.from(String(said.key), "base64"))); } catch (e) { key = null; }
      if (place) piKept = { place, key };
    } catch (e) { piKept = false; }
  }
  return piKept ? { ...piKept, fixed: false } : null;
}
function piKeep(choice) {
  const file = path.join(app.getPath("userData"), "pi.json");
  piKept = choice || false;
  try {
    if (!choice) { fs.rmSync(file, { force: true }); return; }
    const key = choice.key && safeStorage.isEncryptionAvailable() ? safeStorage.encryptString(choice.key.toString("hex")).toString("base64") : "";
    fs.writeFileSync(file, JSON.stringify({ place: pi.labelOf(choice.place), key }));
  } catch (e) { /* until the program ends */ }
}
/* Each page has its own link and its own Pi (ctx): the window's page the chosen one, the twin the other line of it, fixed. */
async function piAnswer(what, request, ctx) {
  if (request.method !== "POST") return new Response("", { status: 404 });
  const chosen = ctx.choice(), piLink = ctx.link, done = () => new Response(null, { status: 204 });
  if (what === "status") return json({ place: chosen ? pi.labelOf(chosen.place) : "", keyed: !!(chosen && chosen.key), fixed: !!(chosen && chosen.fixed),
    carries: manifest && manifest.rpi ? manifest.rpi.version : "" });
  if (ctx.twin && /^(?:choose|forget|find|install)$/.test(what)) return new Response("", { status: 404 });
  try {
    if (what === "choose" && !piFixed) {
      /* a name and, where the Pi asks for it, its key, or the code of the minute that an editor which is in opened, for which the
       * Pi gives the key: taken only when HyperRig answers there and takes the key */
      let said = {};
      try { said = JSON.parse(await request.text()); } catch (e) { said = {}; }
      const place = pi.placeOf(said.place), code = pi.codeOf(said.key);
      if (!place) return json({ error: "that is no name or address of a Raspberry Pi" }, 400);
      /* the other line of the same Pi (another port of the same name): the key it has is the same one */
      const same = said.same === true && chosen && chosen.place.host === place.host ? chosen.key : null;
      const key = same || (code ? await pi.pair(place, code) : said.key ? pi.keyOf(said.key) : null);
      if (said.key && !code && !key) return json({ error: "the key is 64 digits and the letters a to f, or the code six digits" }, 400);
      if (code) note("pi", { paired: pi.labelOf(place) });
      if (said.same === true && twin && pi.labelOf(twin.place) === pi.labelOf(place)) {
        if (!await twinCanLeave()) return json({ cancelled: true });
        twinDrop();                                    // release line 1 before the main page takes its port
      }
      await piLink.open(place, key);
      piLink.close();
      piKeep({ place, key });
      twinDrop();                                       // the window's page has another Pi now: it asks for its twin again
      note("pi", { chosen: pi.labelOf(place), keyed: !!key });
      return json({ place: pi.labelOf(place), keyed: !!key });
    }
    if (what === "forget" && !piFixed) { piLink.close(); piKeep(null); twinDrop(); note("pi", { chosen: "" }); return done(); }
    if (what === "find" && !piFixed) {
      /* the HyperRigs that answer on the networks this computer is in: asked for by the page when it has no port (no pedal on
       * USB, no Pi), or by the person in the header's menu; the page chooses among them (pi/choose), this answer chooses nothing.
       * With --no-pedal none is looked for, so that a check never reaches a real Pi; one kept in the profile is still the port. */
      const found = NO_PEDAL ? [] : await pi.find();
      note("pi", { found: found.length });
      return json({ found });
    }
    if (what === "install" && !piFixed) {
      /* HyperRig put on the Pi from the package this program carries (pi-install.js), with the name and the password of the Pi's
       * user, which are used for this and not kept; the key the Pi made comes back, and the Pi is then the chosen one */
      const carried = manifest && manifest.rpi;
      if (!carried || piInstalling) return json({ error: carried ? "an install is going on" : "this program carries no HyperRig for a Raspberry Pi" }, 409);
      let said = {};
      try { said = JSON.parse(await request.text()); } catch (e) { said = {}; }
      const place = pi.placeOf(said.place);
      if (!place) return json({ error: "that is no name or address of a Raspberry Pi" }, 400);
      const pack = path.join(__dirname, ...carried.file.split("/"));
      if (crypto.createHash("sha256").update(fs.readFileSync(pack)).digest("hex") !== carried.sha256) return json({ error: "the package this program carries is damaged" }, 500);
      piInstalling = true;
      try {
        note("pi", { install: pi.labelOf(place), version: carried.version });
        const got = await piInstall.installer({ folder: path.join(app.getPath("userData"), "pi") , pack }).install({ host: place.host, user: said.user, password: said.password });
        const key = pi.keyOf(got.key);
        /* the Pi answers with what was put on it: the service has just been started there and takes a moment to listen */
        for (let tries = 0; ; tries++) {
          try { await piLink.open(place, key); break; } catch (e) {
            if (tries >= 20 || /key/.test(e.message)) throw e;
            await new Promise(yes => setTimeout(yes, 500));
          }
        }
        piLink.close();
        piKeep({ place, key });
        note("pi", { installed: pi.labelOf(place) });
        return json({ place: pi.labelOf(place), keyed: !!key, version: carried.version });
      } catch (e) {
        note("pi", { failed: e instanceof piInstall.InstallError || e instanceof pi.PiError ? e.message : "other" });
        return json({ error: e instanceof piInstall.InstallError || e instanceof pi.PiError ? e.message : "the install failed" }, 502);
      } finally { piInstalling = false; }
    }
    if (!chosen) return new Response("", { status: 404 });
    if (what === "service") {
      /* a line for the Pi's service itself (its sound card, its MIDI device: pi.js, ASKS), beside the editor's link; its answer */
      let said = {};
      try { said = JSON.parse(await request.text()); } catch (e) { said = {}; }
      if (!pi.asks(said.line)) return json({ error: "no such line for the service" }, 400);
      if (!ctx.twin && said.line === "HRPI lines 1" && twin && !await twinCanLeave()) return json({ cancelled: true });
      const answer = await pi.ask(chosen.place, chosen.key, said.line);
      if (/^HRPI (?:sound|midi) \S/.test(said.line)) note("pi", { service: said.line.split(" ").slice(1, 3).join(" ") });
      return json({ answer });
    }
    if (what === "open") { await piLink.open(chosen.place, chosen.key); note("pi", { open: pi.labelOf(chosen.place) }); return done(); }
    if (what === "write") { await piLink.write(Buffer.from(await request.arrayBuffer())); return done(); }
    if (what === "read") return new Response(await piLink.read(), { headers: { "content-type": "application/octet-stream", "cache-control": "no-store" } });
    if (what === "close") { piLink.close(); return done(); }
  } catch (e) {
    if (what === "open" || what === "choose" || what === "service") note("pi", { failed: e instanceof pi.PiError ? e.message : "other" });
    return json({ error: e instanceof pi.PiError ? e.message : "the link to the Raspberry Pi failed" }, 502);
  }
  return new Response("", { status: 404 });
}

/* TONE3000. The sign-in is kept with the system's own protection, and only for this user of this computer. */
const TONE_PLACE = "persist:tone3000";
const toneService = OFF_SCREEN ? app.commandLine.getSwitchValue("tone3000") : "";
let tones = null, toneWindow = null;
function toneKeeper() {
  const file = path.join(app.getPath("userData"), "tone3000.bin");
  let kept = null, read = false;
  return {
    load() {
      if (!read) { read = true; try { kept = JSON.parse(safeStorage.decryptString(fs.readFileSync(file))); } catch (e) { kept = null; } }
      return kept && { ...kept };
    },
    save(value) { kept = { ...value }; read = true; try { if (safeStorage.isEncryptionAvailable()) fs.writeFileSync(file, safeStorage.encryptString(JSON.stringify(value))); } catch (e) { /* until the program ends */ } },
    clear() { kept = null; read = true; try { fs.rmSync(file, { force: true }); } catch (e) { /* nothing there */ } },
  };
}
function setUpTones() {
  const clientId = toneService ? "t3k_pub_check0000" : (manifest.tone3000 || {}).client_id;
  if (!t3k.isPublishable(clientId)) return;
  tones = t3k.connect({ clientId, service: toneService || undefined, fetch: (address, options) => fetch(address, { ...options, cache: "no-store", signal: AbortSignal.timeout(60000) }), store: toneKeeper() });
  const place = session.fromPartition(TONE_PLACE);
  place.webRequest.onBeforeRequest((details, done) => done({ cancel: !rules.mayVisit(details.url, toneService) }));
  place.setPermissionCheckHandler(() => false);
  place.setPermissionRequestHandler((contents, permission, done) => done(false));
  place.setDevicePermissionHandler(() => false);
  place.on("will-download", event => event.preventDefault());
}
/* TONE3000's page in a window of its own, until it sends the window back with the tone that was chosen. */
function chooseTone(kind) {
  const request = t3k.newRequest(kind);
  return new Promise(resolve => {
    let over = false;
    const finish = value => {
      if (over) return;
      over = true;
      const w = toneWindow;
      toneWindow = null;
      if (w && !w.isDestroyed()) w.destroy();
      if (win && !OFF_SCREEN) win.focus();
      resolve(value);
    };
    const at = win.getBounds();
    toneWindow = new BrowserWindow({ parent: win, width: 1060, height: 820, minWidth: 420, minHeight: 520, show: !OFF_SCREEN, backgroundColor: "#111111", title: "TONE3000", autoHideMenuBar: true,
      ...(OFF_SCREEN ? { x: -4000, y: 0 } : { x: Math.round(at.x + (at.width - 1060) / 2), y: Math.round(at.y + (at.height - 820) / 2) }), icon: path.join(__dirname, "icon.png"),
      webPreferences: { partition: TONE_PLACE, sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false, webviewTag: false, navigateOnDragDrop: false, devTools: false,
        backgroundThrottling: !OFF_SCREEN } });
    if (OFF_SCREEN) toneWindow.showInactive();
    toneWindow.setMenu(null);
    const contents = toneWindow.webContents;
    const look = (event, address) => {
      const url = event.url || address, back = t3k.readCallback(url, request);
      if (!back && rules.mayVisit(url, toneService)) return;
      event.preventDefault();
      if (back) finish(back);
    };
    contents.on("will-navigate", look);
    contents.on("will-redirect", look);
    contents.setWindowOpenHandler(({ url }) => { if (rules.mayOpen(url)) shell.openExternal(url); return { action: "deny" }; });
    contents.on("will-attach-webview", event => event.preventDefault());
    contents.on("did-fail-load", (event, code, text, url, main) => { if (main && code !== -3) finish({ error: "network" }); });
    toneWindow.on("page-title-updated", event => event.preventDefault());
    toneWindow.on("closed", () => finish({ canceled: true }));
    toneWindow.loadURL(tones.authorizeUrl(request)).catch(() => {});
  }).then(async back => {
    if (back.error === "network") throw new t3k.ToneError("network", "TONE3000 could not be reached. Check the Internet connection.");
    if (back.error) throw new t3k.ToneError("signin", back.error === "access_denied" ? "TONE3000 was not allowed to continue." : "TONE3000 came back with something else. Try again.");
    if (back.code) await tones.exchange(back.code, request);
    return back.canceled ? { canceled: true } : tones.chosen(kind, back.toneId);
  });
}
const json = (value, status = 200) => new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });
async function toneAnswer(what, request) {
  const q = new URL(request.url).searchParams;
  if (what === "status") return json({ available: !!tones, signedIn: !!tones && tones.signedIn() });
  if (!tones || request.method !== (what === "picture" ? "GET" : "POST")) return new Response("", { status: 404 });
  try {
    if (what === "select") {
      if (toneWindow) { toneWindow.focus(); return json({ error: { code: "busy", message: "TONE3000 is already open." } }); }
      const kind = q.get("kind");
      if (!Object.hasOwn(t3k.KINDS, kind)) return new Response("", { status: 404 });
      return json(await chooseTone(kind));
    }
    if (what === "model") {
      const file = await tones.model(q.get("id"));
      return new Response(file.raw, { headers: { "content-type": "application/octet-stream", "x-file-name": encodeURIComponent(file.name), "cache-control": "no-store" } });
    }
    if (what === "picture") {
      const picture = await tones.picture(q.get("id"));
      return new Response(picture.raw, { headers: { "content-type": picture.type, "cache-control": "no-store", "x-content-type-options": "nosniff" } });
    }
    if (what === "signout") {
      tones.signOut();
      await session.fromPartition(TONE_PLACE).clearStorageData();
      return json({ signedIn: false });
    }
  } catch (e) {
    note("tone3000", { what, code: e.code || e.name });
    return json({ error: { code: e.code || "other", message: e instanceof t3k.ToneError ? e.message : "Something went wrong with TONE3000. Try again." } }, what === "select" ? 200 : 502);
  }
  return new Response("", { status: 404 });
}

/* Patchstorage: looking and fetching, only with a place there, which the builder gives. */
const shareService = OFF_SCREEN ? app.commandLine.getSwitchValue("patchstorage") : "";
let shares = null;
function setUpShares() {
  const platform = shareService ? 9001 : (manifest.patchstorage || {}).platform;
  if (!share.isPlatform(platform)) return;
  shares = share.connect({ platform, service: shareService || undefined, agent: "HyperRig/" + manifest.version, fetch: (address, options) => fetch(address, { ...options, cache: "no-store", signal: AbortSignal.timeout(60000) }) });
}
async function shareAnswer(what, request) {
  const q = new URL(request.url).searchParams;
  if (what === "status") return json({ available: !!shares, upload: share.UPLOAD });
  if (!shares || request.method !== "POST") return new Response("", { status: 404 });
  try {
    if (what === "search") return json(await shares.search(q.get("q"), q.get("page"), q.get("order")));
    if (what === "patch") return json(await shares.patch(q.get("id")));
    if (what === "file") return new Response(await shares.file(q.get("id"), q.get("file")), { headers: { "content-type": "application/octet-stream", "cache-control": "no-store", "x-content-type-options": "nosniff" } });
  } catch (e) {
    note("patchstorage", { what, code: e.code || e.name });
    return json({ error: { code: e.code || "other", message: e instanceof share.ShareError ? e.message : "Something went wrong with Patchstorage. Try again." } }, 502);
  }
  return new Response("", { status: 404 });
}

/* The installer's copies and notes. */
async function storeAnswer(what, request) {
  const q = new URL(request.url).searchParams, unit = q.get("unit");
  if (!copies || !hasInstaller()) return new Response("", { status: 404 });
  try {
    if (request.method === "GET" && what === "backups") return json(copies.backups(unit));
    if (request.method === "GET" && what === "note") return json(copies.note(unit));
    if (request.method === "GET" && what === "load") return new Response(copies.load(unit, q.get("name")), { headers: { "content-type": "application/octet-stream", "cache-control": "no-store" } });
    if (request.method === "POST" && what === "save") {
      const raw = Buffer.from(await request.arrayBuffer());
      if (raw.length !== FLASH_SIZE) return new Response("", { status: 400 });
      const name = copies.save(unit, q.get("kind"), raw, JSON.parse(q.get("about") || "{}"));
      note("backup", { name });
      return json({ name });
    }
    if (request.method === "POST" && what === "keep") { copies.keep(unit, await request.text()); return new Response(null, { status: 204 }); }
    if (request.method === "POST" && what === "open") {
      fs.mkdirSync(copies.folder, { recursive: true });
      if (!OFF_SCREEN) shell.openPath(copies.folder);
      return new Response(null, { status: 204 });
    }
  } catch (e) {
    note("store", { what, error: e.code || e.name, text: String(e.message).slice(0, 80) });
    return new Response("", { status: e.code === "ENOENT" ? 404 : 500 });
  }
  return new Response("", { status: 404 });
}

/* The other line of a Pi with two lines (app/mini/product-twin.js): a second editor page in the window, a whole editor with its own
 * link to the other line's port, in a session of its own, so that the two editors do not take each other's place as two tabs of a
 * browser would (the page's Tabs). One page is in view, the other keeps its line live; each page sends the chain it draws here, and
 * this process hands it to the other page, which draws it beside its own; a click there brings the other page into view, with the
 * block selected. The window's page asks for the twin when it is on a Pi with two lines, and lets it go when it is not. */
const TWIN_PLACE = "persist:hyperrig-twin";
let twin = null, twinGuarded = false;
const PAGE_CTX = { twin: false, link: piLink, choice: () => piChoice() };
const TWIN_CTX = { twin: true, link: pi.link(), choice: () => (twin ? { place: twin.place, key: (piChoice() || {}).key || null, fixed: true } : null) };
const otherContents = ctx => (ctx.twin ? win && !win.isDestroyed() && win.webContents : twin && twin.view.webContents);
/* Out of view the twin keeps its size, just outside the window: hidden, a page has no width, and the editor's page lays its chain out
 * as on a phone below 760 pixels (PH); the other page draws that chain as this one lays it out. */
function twinSize() {
  if (!twin || !win || win.isDestroyed()) return;
  const [width, height] = win.getContentSize();
  twin.view.setBounds({ x: twin.shown ? 0 : width + 64, y: 0, width, height });
}
function twinShow(on) {
  if (!twin || !win || win.isDestroyed()) return;
  twin.shown = on;
  twinSize();
  for (const ctx of [PAGE_CTX, TWIN_CTX]) {
    otherContents(ctx).executeJavaScript(`void (globalThis.hrTwinFocus && hrTwinFocus(${on !== ctx.twin}))`, false).catch(() => {});
  }
  (on ? twin.view.webContents : win.webContents).focus();
  note("twin", { shown: on });
}
/* A view change is independent of which editor happens to be on top. Never
 * cover the working page with a second page that has not connected yet. */
function twinView(ctx) {
  const choice = twin.choice, other = otherContents(ctx);
  if (other) other.executeJavaScript(`void (globalThis.hrTwinReceiveView && hrTwinReceiveView(${JSON.stringify(choice)}))`, false).catch(() => {});
  if (choice === "both") return;
  const show = twin.line !== (choice === "voice" ? 2 : 1);
  if (show !== twin.shown && (!show || twin.ready)) twinShow(show);
}
async function twinCanLeave() {
  const other = twin;
  const count = await other.view.webContents.executeJavaScript('typeof edCount === "function" ? edCount() : 0', false).catch(() => 0);
  if (other !== twin) return false;
  if (!count || dialog.showMessageBoxSync(win, { type: "question", title: "HyperRig",
    message: "The other editor has unsaved changes. Switching to one preset closes that editor.",
    buttons: ["Keep editing", "Switch without saving"], defaultId: 0, cancelId: 0 }) === 1) return true;
  twinShow(true);
  return false;
}
function twinDrop() {
  if (!twin) return;
  const gone = twin;
  twin = null;
  TWIN_CTX.link.close();
  try { if (win && !win.isDestroyed()) { win.contentView.removeChildView(gone.view); win.webContents.focus(); } } catch (e) { /* the window is going */ }
  try { gone.view.webContents.close(); } catch (e) { /* already gone */ }
  note("twin", { dropped: pi.labelOf(gone.place) });
}
function twinMake(place) {
  const ses = session.fromPartition(TWIN_PLACE);
  if (!twinGuarded) { guard(ses, TWIN_CTX); twinGuarded = true; }
  const view = new WebContentsView({ webPreferences: { partition: TWIN_PLACE, sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false,
    webviewTag: false, navigateOnDragDrop: false, devTools: false, backgroundThrottling: false } });
  twin = { view, place, shown: false, seeded: false, ready: false, choice: "both", line: 1 };
  win.contentView.addChildView(view);
  twinSize();                                         // out of view, at its size
  const contents = view.webContents, made = twin;
  contents.setZoomFactor(win.webContents.getZoomFactor());
  contents.setWindowOpenHandler(({ url }) => { if (rules.mayOpen(url)) shell.openExternal(url); return { action: "deny" }; });
  contents.on("will-navigate", (event, url) => {             // the editor's own page only: the installer is the window's
    if (rules.isEditor(url)) return;
    event.preventDefault();
    if (rules.mayOpen(url)) shell.openExternal(url);
  });
  contents.on("will-attach-webview", event => event.preventDefault());
  contents.on("select-bluetooth-device", (event, list, done) => { event.preventDefault(); done(""); });
  contents.on("will-prevent-unload", event => event.preventDefault());       // its changes are asked about when the window closes
  contents.on("render-process-gone", (event, details) => { note("page_gone", { reason: details.reason, twin: true }); if (twin === made) twinDrop(); });
  contents.on("did-finish-load", async () => {
    if (twin !== made) return;
    contents.setZoomFactor(win.webContents.getZoomFactor());
    if (!made.seeded) {
      /* the first time, this page's settings are the window's page's (its storage is its own): its size, its views, the tours seen */
      made.seeded = true;
      try {
        const kept = await win.webContents.executeJavaScript("JSON.stringify(Object.entries(localStorage))", false);
        const fresh = await contents.executeJavaScript(`(() => { if (localStorage.getItem("hr.twin")) return false; for (const [k, v] of ${kept}) localStorage.setItem(k, v);
          localStorage.setItem("hr.twin", "1"); return true; })()`, false);
        if (fresh) { contents.reload(); return; }
      } catch (e) { /* the page starts with its own */ }
    }
    contents.executeJavaScript('void (typeof S !== "undefined" && !S.connected && !S.connecting && typeof connect === "function" && connect())', false).catch(() => {});
  });
  note("twin", { made: pi.labelOf(place) });
  contents.loadURL(rules.START).catch(() => {});
}
async function twinAnswer(what, request, ctx) {
  if (request.method !== "POST") return new Response("", { status: 404 });
  const done = () => new Response(null, { status: 204 });
  if (what === "status") return json({ twin: ctx.twin, shown: ctx.twin ? !!(twin && twin.shown) : !(twin && twin.shown), other: !!twin, view: twin && twin.choice });
  if (what === "view") {
    let view;
    try { view = rules.twinView(JSON.parse(await request.text()).view); } catch (e) { view = null; }
    if (!view) return new Response("", { status: 400 });
    if (twin) { twin.choice = view; twinView(ctx); }
    return done();
  }
  if (what === "want" && !ctx.twin) {
    /* the window's page is on line LINE of a Pi with two lines: the twin is on the other line */
    let said = {};
    try { said = JSON.parse(await request.text()); } catch (e) { said = {}; }
    const chosen = piChoice(), place = chosen && said && rules.otherLine(chosen.place, said.line);
    if (!place || !win || win.isDestroyed() || rules.isInstaller(win.webContents.getURL())) return json({ error: "no other line" }, 400);
    if (twin && (twin.place.host !== place.host || twin.place.port !== place.port)) twinDrop();
    if (!twin) twinMake(place);
    twin.line = said.line;
    twin.choice = rules.twinView(said.view) || "both";
    if (twin.ready) twinView(ctx);
    return json({ place: pi.labelOf(place) });
  }
  if (what === "none" && !ctx.twin) { twinDrop(); return done(); }
  const other = otherContents(ctx);
  if (what === "chain") {
    const sent = rules.twinChain(await request.text());
    if (!sent) return new Response("", { status: 400 });
    if (other) other.executeJavaScript(`void (globalThis.hrTwinTake && hrTwinTake(${JSON.stringify(sent)}))`, false).catch(() => {});
    if (ctx.twin && twin) {
      const ready = sent.linked && sent.line !== twin.line;
      const first = ready && !twin.ready;
      twin.ready = ready;
      if (first) twinView(PAGE_CTX);
    }
    return done();
  }
  if (what === "go") {
    /* the page in view brings the other one into view, and asks it to select the block that was clicked */
    let said = {};
    try { said = JSON.parse(await request.text()); } catch (e) { said = {}; }
    if (!other || !twin) return new Response("", { status: 409 });
    if (!said || typeof said !== "object") return new Response("", { status: 400 });
    const control = rules.twinAction(said.action);
    if (said.action !== undefined && !control) return new Response("", { status: 400 });
    if (!control || control.op !== "bank") twinShow(!ctx.twin);
    const action = ctx.twin && said.single === true ? "void (globalThis.hrPiOnePreset && hrPiOnePreset())"
      : control ? `void (globalThis.hrTwinAct && hrTwinAct(${JSON.stringify(control)}))`
      : `void (globalThis.hrTwinPick && hrTwinPick(${JSON.stringify(rules.twinPick(said.id))}))`;
    other.executeJavaScript(action, false).catch(() => {});
    return done();
  }
  return new Response("", { status: 404 });
}

async function answer(request, ctx = PAGE_CTX) {
  const name = rules.fileOf(request.url);
  if (name && name.startsWith("web/twin/")) return twinAnswer(name.slice("web/twin/".length), request, ctx);
  if (ctx.twin && name && name.startsWith("installer/")) return new Response("", { status: 404 });
  if (name && name.startsWith("installer/store/")) return storeAnswer(name.slice("installer/store/".length), request);
  if (request.method === "POST" && name === "installer/log") {
    writeLog(rules.logRows(await request.text()));
    return new Response(null, { status: 204 });
  }
  if (name && name.startsWith("web/tone3000/")) return toneAnswer(name.slice("web/tone3000/".length), request);
  if (name && name.startsWith("web/pi/")) return piAnswer(name.slice("web/pi/".length), request, ctx);
  if (name && name.startsWith("web/patchstorage/")) return shareAnswer(name.slice("web/patchstorage/".length), request);
  if (request.method === "POST" && name === "web/log") {
    writeLog(rules.logRows(await request.text()));
    return new Response(null, { status: 204 });
  }
  if (name === "web/zoom" && win) {
    const by = new URL(request.url).searchParams.get("by");
    if (request.method === "POST") zoomTo(by);
    return new Response(JSON.stringify({ ...rules.zoomShown(zoom, ...win.getContentSize()), installer: hasInstaller() }), { headers: { "content-type": "application/json", "cache-control": "no-store" } });
  }
  const raw = request.method === "GET" && name ? files.get(name) : null;
  if (!raw) return new Response("", { status: 404 });
  return new Response(raw, { headers: { "content-type": rules.typeOf(name), "content-security-policy": rules.isInstaller(request.url) ? rules.INSTALLER_POLICY : rules.POLICY,
    "cache-control": "no-store", "x-content-type-options": "nosniff" } });
}

function guard(ses, ctx = PAGE_CTX) {
  ses.protocol.handle(rules.SCHEME, request => answer(request, ctx));
  ses.on("will-download", (event, item) => {
    if (!rules.maySave(item.getURL())) { event.preventDefault(); note("save_refused", {}); return; }
    const name = rules.saveName(item.getFilename());
    if (OFF_SCREEN) {                        // a check: no question is asked, and the file stays with the check's profile
      const folder = path.join(app.getPath("userData"), "saved");
      fs.mkdirSync(folder, { recursive: true });
      item.setSavePath(path.join(folder, name));
    } else item.setSaveDialogOptions({ title: "Save", defaultPath: path.join(app.getPath("documents"), name), filters: [{ name: "HyperRig", extensions: ["json"] }, { name: "All files", extensions: ["*"] }] });
    item.once("done", (e, state) => note("save", { state }));
  });
  ses.webRequest.onBeforeRequest((details, done) => done({ cancel: !rules.mayLoad(details.url) }));
  const allowed = (permission, origin, details) => !(NO_PEDAL && /^midi/.test(permission)) && rules.mayUse(permission, origin, details);
  ses.setPermissionCheckHandler((contents, permission, origin, details) => allowed(permission, origin, details));
  ses.setPermissionRequestHandler((contents, permission, done, details) => done(allowed(permission, rules.originOf(details.requestingUrl), details) && rules.ownPage(details.requestingUrl)));
  ses.setDevicePermissionHandler(details => {
    if (details.deviceType !== "serial") return false;
    const pedal = rules.isPedal(details.device);
    describe(details.device, pedal);
    return !NO_PEDAL && pedal && rules.mayUse("serial", details.origin);
  });
  ses.on("select-serial-port", (event, list, contents, done) => {
    event.preventDefault();
    const found = NO_PEDAL ? [] : rules.pedals(list);
    note("ports", { seen: list.length, pedals: found.length });
    if (found.length === 1) { done(found[0].portId); return; }
    if (!found.length) {
      done("");
      dialog.showMessageBox(win, { type: "info", title: "HyperRig", message: "No TANK-MINI or Raspberry Pi with HyperRig was found.",
        detail: "Connect the pedal to this computer by USB, or switch on the Raspberry Pi on this computer's network, wait a few seconds and try again."
          + " A pedal that runs M-VAVE's firmware does not appear here" + (hasInstaller() ? ": put HyperRig on it first." : "."),
        buttons: hasInstaller() ? ["OK", "Install HyperRig..."] : ["OK"], cancelId: 0, defaultId: 0 }).then(r => { if (r.response === 1) goTo(rules.INSTALL); });
      return;
    }
    const buttons = [...found.map(rules.portLabel), "Cancel"];
    const chosen = dialog.showMessageBoxSync(win, { type: "question", title: "HyperRig", message: "More than one pedal is connected.", buttons,
      cancelId: buttons.length - 1 });
    done(chosen < found.length ? found[chosen].portId : "");
  });
}

/* The page asked for a Bluetooth device ("Connect via Bluetooth"). Chromium scans and says what it has found so far, again and
 * again, until it is answered. The answer is the pedal with HyperRig, a moment after the first one shows so that a second one
 * can; the person chooses among several. None within the time ends the request, with a word about what to do. Only the editor's
 * page is answered, and nothing with --no-pedal. Of other devices only their number is noted. */
const AIR = { wait: 15000, settle: 800 };
let air = null;
/* A start goes the way the editor was connected last (hrBootAir in product-ui.js). A page may look for a Bluetooth device only when
 * the person clicked, so once the editor's page is loaded the program says it for the page, as a click; the page connects over
 * Bluetooth when that was the way last time, and otherwise does nothing. Not finding the pedal then is no news: the page goes on
 * over the cable, and no dialog says so. */
let airBootUntil = 0;
function airBoot(contents) {
  if (NO_PEDAL || !rules.isEditor(contents.getURL())) return;
  airBootUntil = Date.now() + 5000;
  contents.executeJavaScript('void (typeof hrBootAir === "function" && hrBootAir())', true).catch(() => {});
}
function airEnd(id) {
  if (!air) return;
  const { done, timer, settle } = air;
  air = null;
  clearTimeout(timer);
  clearTimeout(settle);
  done(id);
}
function airChoose() {
  if (!air) return;
  const found = air.found;
  air.settle = null;
  if (!found.length) return;                                // it went away again: keep waiting
  note("air", { seen: air.seen, pedals: found.length });
  if (found.length === 1) { airEnd(found[0].deviceId); return; }
  const buttons = [...found.map(d => d.deviceName), "Cancel"];
  const chosen = dialog.showMessageBoxSync(win, { type: "question", title: "HyperRig", message: "More than one pedal is near.", buttons, cancelId: buttons.length - 1 });
  airEnd(chosen < found.length ? found[chosen].deviceId : "");
}
function airAsked(event, list, done, contents) {
  event.preventDefault();
  if (NO_PEDAL || !rules.isEditor(contents.getURL())) { done(""); return; }
  if (!air) {
    const quiet = Date.now() < airBootUntil;
    air = { done, found: [], seen: 0, settle: null, timer: setTimeout(() => {
      note("air", { seen: air ? air.seen : 0, pedals: 0 });
      airEnd("");
      if (!quiet && win && !win.isDestroyed()) dialog.showMessageBox(win, { type: "info", title: "HyperRig", message: "No pedal with HyperRig was found over Bluetooth.",
        detail: "Switch Bluetooth on at the pedal: hold A and B for 3 seconds. Keep the pedal near this computer, whose Bluetooth has to be on, and try again." });
    }, AIR.wait) };
  }
  air.done = done;
  air.seen = Array.isArray(list) ? list.length : 0;
  air.found = rules.airPedals(list);
  if (air.found.length && !air.settle) air.settle = setTimeout(airChoose, AIR.settle);
}

/* The size of everything: it fits the window until the person chooses one. */
function applyZoom() {
  if (!win || win.isDestroyed()) return;
  const { factor } = rules.zoomOf(zoom, ...win.getContentSize());
  for (const contents of [win.webContents, twin && twin.view.webContents].filter(Boolean))
    if (Math.abs(contents.getZoomFactor() - factor) > 0.001) contents.setZoomFactor(factor);
}
function zoomTo(by) {
  if (!win) return;
  zoom = rules.zoomBy(zoom, by, ...win.getContentSize());
  applyZoom();
  keepState();
}
function keepState() {
  if (!win || win.isDestroyed()) return;
  try { fs.writeFileSync(stateFile(), JSON.stringify(OFF_SCREEN ? { zoom } : { ...win.getNormalBounds(), maximized: win.isMaximized(), zoom })); } catch (e) { /* the next start is at the usual place */ }
}

const stateFile = () => path.join(app.getPath("userData"), "window.json");
function savedState() { try { return JSON.parse(fs.readFileSync(stateFile(), "utf8")); } catch (e) { return null; } }

function open() {
  const saved = savedState();
  zoom = saved && saved.zoom && typeof saved.zoom === "object" ? saved.zoom : { auto: true };
  const place = OFF_SCREEN ? { x: -4000, y: 0, width: 1440, height: 1000 } : rules.placeOf(saved, screen.getAllDisplays().map(d => d.workArea));
  win = new BrowserWindow({ ...place, minWidth: 380, minHeight: 520, show: false, backgroundColor: "#071819", title: "HyperRig", autoHideMenuBar: true,
    icon: path.join(__dirname, "icon.png"),
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false, webviewTag: false, navigateOnDragDrop: false,
      devTools: false, backgroundThrottling: !OFF_SCREEN } });
  if (saved && saved.maximized && !OFF_SCREEN) win.maximize();
  win.once("ready-to-show", () => { if (OFF_SCREEN) win.showInactive(); else win.show(); });
  win.on("close", keepState);
  /* the twin's changes that are not saved, before the window's page is asked about its own */
  let twinAsked = false;
  win.on("close", event => {
    if (!twin || twinAsked) return;
    event.preventDefault();
    const contents = twin.view.webContents;
    contents.executeJavaScript('typeof edCount === "function" ? edCount() : 0', false).catch(() => 0).then(count => {
      if (!win || win.isDestroyed()) return;
      if (count > 0 && dialog.showMessageBoxSync(win, { type: "question", title: "HyperRig", message: "The other line of the Raspberry Pi has changes you have not saved.",
        buttons: ["Keep editing", "Close without saving"], defaultId: 0, cancelId: 0 }) === 0) { twinShow(true); return; }
      twinAsked = true;
      win.close();
    });
  });
  win.on("resize", () => { applyZoom(); twinSize(); });
  win.on("closed", () => { win = null; twin = null; });
  const contents = win.webContents;
  contents.on("did-finish-load", () => { applyZoom(); airBoot(contents); });
  contents.on("select-bluetooth-device", (event, list, done) => airAsked(event, list, done, contents));
  contents.setWindowOpenHandler(({ url }) => { if (rules.mayOpen(url)) shell.openExternal(url); return { action: "deny" }; });
  contents.on("will-navigate", (event, url) => {
    if (rules.ownPage(url)) return;
    event.preventDefault();
    if (rules.mayOpen(url)) shell.openExternal(url);
  });
  contents.on("will-attach-webview", event => event.preventDefault());
  contents.on("will-prevent-unload", event => {       // the page has changes that are not saved on the pedal, or is writing to it
    const installing = rules.isInstaller(contents.getURL());
    const answer = dialog.showMessageBoxSync(win, installing ? { type: "warning", title: "HyperRig", message: "Your pedal is being written.",
      detail: "If you stop now, it waits in update mode and you can finish any time.", buttons: ["Keep going", "Stop"], defaultId: 0, cancelId: 0 }
      : { type: "question", title: "HyperRig", message: "There are changes you have not saved on the pedal.",
        buttons: ["Keep editing", "Close without saving"], defaultId: 0, cancelId: 0 });
    if (answer === 1) event.preventDefault();
  });
  contents.on("render-process-gone", (event, details) => {
    note("page_gone", { reason: details.reason });
    if (!win || details.reason === "clean-exit") return;
    const installing = rules.isInstaller(contents.getURL());
    dialog.showMessageBoxSync(win, { type: "error", title: "HyperRig", message: "The window stopped. It will start again.",
      detail: installing ? "A pedal that was being written waits, and you can finish." : "The pedal is not affected." });
    win.loadURL(installing ? rules.INSTALL : rules.START);
  });
  win.on("page-title-updated", event => event.preventDefault());
  win.setTitle(`HyperRig ${manifest.version}`);
  win.loadURL(app.commandLine.hasSwitch("install") && hasInstaller() ? rules.INSTALL : rules.START);
}
const goTo = address => { if (win && !win.isDestroyed()) { if (rules.isInstaller(address)) twinDrop(); win.loadURL(address).catch(() => {}); } };

function menu() {
  const item = (label, accelerator, click) => ({ label, accelerator, click });
  const shown = (label, accelerator, by) => ({ label, accelerator, registerAccelerator: false, click: () => zoomTo(by) });
  const template = [
    ...(process.platform === "darwin" ? [{ role: "appMenu" }, { role: "editMenu" }] : []),
    ...(hasInstaller() ? [{ label: "Pedal", submenu: [item("Editor", undefined, () => goTo(rules.START)), item("Install, update or restore...", undefined, () => goTo(rules.INSTALL))] }] : []),
    { label: "View", submenu: [item("Reload", "CmdOrCtrl+R", () => win && (twin && twin.shown ? twin.view.webContents : win.webContents).reload()), { type: "separator" },
      shown("Larger", "CmdOrCtrl+Plus", "in"), shown("Smaller", "CmdOrCtrl+-", "out"), shown("Fit to the window", "CmdOrCtrl+0", "auto"),
      { type: "separator" }, { role: "togglefullscreen" }] },
    { label: "Help", submenu: [item("HyperRig on GitHub", undefined, () => shell.openExternal("https://github.com/danmigdev/hyperrig")),
      item("Open the folder with the logs", undefined, () => log && shell.openPath(log.folder)), { type: "separator" },
      item("About HyperRig", undefined, () => dialog.showMessageBox(win, { type: "info", title: "HyperRig", message: `HyperRig ${manifest.version}`,
        detail: `Editor ${manifest.revision}, for the firmware build ${manifest.firmware}.\n\nNot affiliated with M-VAVE. The licences are in the folder "licenses" beside the program.` }))] },
    ...(process.platform === "darwin" ? [] : [{ label: "Quit", submenu: [{ role: "quit" }] }]),
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.on("window-all-closed", () => app.quit());
  app.whenReady().then(() => {
    try { load(); } catch (e) {
      const text = `This copy of HyperRig is damaged (${e.message}). Please download it again.`;
      if (OFF_SCREEN) console.error(text); else dialog.showErrorBox("HyperRig", text);
      app.exit(3);
      return;
    }
    try { openLog(); } catch (e) { log = null; }
    note("start", { version: manifest.version, revision: manifest.revision, electron: process.versions.electron, system: process.platform + " " + process.getSystemVersion() });
    guard(session.defaultSession);
    setUpTones();
    setUpShares();
    if (hasInstaller()) note("installer", { firmware: (manifest.firmware_carried || {}).version || null });
    menu();
    open();
  });
}
