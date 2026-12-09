"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { execFileSync } = require("node:child_process");
const { test } = require("node:test");
const root = path.resolve(__dirname, "../..");
const requestedBundle = process.env.HYPERRIG_ANDROID_TEST_BUNDLE;
const baseline = requestedBundle ? path.resolve(requestedBundle, "editor/web") :
  process.argv[2] || path.resolve(root, "../w19/build/release-parts-c1b3180/editor/editor/web");
// The editor's page: index.html, or tank-mini.html in a bundle built before it was named for no device.
const pageFile = fs.existsSync(path.join(baseline, "tank-mini.html")) ? "tank-mini.html" : "index.html";
const hasBaseline = [pageFile, "product-backup.js", "product-loudness-ui.js"].every(name => fs.existsSync(path.join(baseline, name)));
const integration = { skip: hasBaseline ? false : "Checked editor bundle unavailable; set HYPERRIG_ANDROID_TEST_BUNDLE to its bundle root." };
const python = process.env.PYTHON || (process.platform === "win32" ?
  (fs.existsSync("C:/Python312/python.exe") ? "C:/Python312/python.exe" : "python") : "python3");
const assets = hasBaseline ? JSON.parse(execFileSync(python, ["-I", "-c", `
import json, pathlib, sys
sys.path.insert(0, sys.argv[1])
from tools.android_files_adapter import adapt, extra_files
base = pathlib.Path(sys.argv[2])
names = ['index.html', 'product-backup.js', 'product-loudness-ui.js']
result = {name: adapt(name, (base / (sys.argv[3] if name == 'index.html' else name)).read_bytes()).decode('utf-8') for name in names}
result.update({name: data.decode('utf-8') for name, data in extra_files().items()})
print(json.dumps(result))
`, root, baseline, pageFile], { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 })) : {};
const bridge = fs.readFileSync(path.join(__dirname, "files-mobile.js"), "utf8");
const page = assets["index.html"];
function functionSource(name) {
  const start = page.indexOf(`async function ${name}(`);
  assert.ok(start >= 0);
  return page.slice(start, page.indexOf("\n}", start) + 2);
}
function context(save) {
  const c = vm.createContext({ TextEncoder, btoa: text => Buffer.from(text, "binary").toString("base64") });
  c.window = c;
  if (save) c.Capacitor = {
    isNativePlatform: () => true, isPluginAvailable: name => name === "FileSave",
    Plugins: { FileSave: { saveFile: save } },
  };
  vm.runInContext(bridge, c);
  c.save = (name, text) => c.HyperRigNative.saveFile(name, "application/json", text);
  if (hasBaseline) vm.runInContext(functionSource("pioSaveFile"), c);
  return c;
}

test("page loads the bridge before its save function; extra asset matches", integration, () => {
  assert.ok(page.indexOf('<script src="files-mobile.js"></script>') < page.indexOf("async function pioSaveFile("));
  assert.equal(assets["files-mobile.js"], bridge);
});
test("save waits for native acknowledgement and preserves UTF-8 data", async () => {
  let finish, seen;
  const c = context(options => { seen = options; return new Promise(resolve => { finish = resolve; }); });
  assert.equal(c.Capacitor.registerPlugin, undefined);
  let settled = false;
  const save = c.save("preset.json", "{\"name\":\"caf\u00e9\"}").then(result => { settled = true; return result; });
  await Promise.resolve();
  assert.equal(settled, false);
  assert.equal(Buffer.from(seen.data, "base64").toString("utf8"), '{"name":"caf\u00e9"}');
  assert.equal(seen.mimeType, "application/json");
  await assert.rejects(c.save("second.json", "{}"), /already open/);
  finish({ status: "saved" });
  assert.equal(await save, "saved");
});
test("cancel is explicit and permits another save", async () => {
  let count = 0;
  const c = context(async () => ({ status: ++count === 1 ? "cancel" : "saved" }));
  assert.equal(await c.save("preset.json", "{}"), "cancel");
  assert.equal(await c.save("preset.json", "{}"), "saved");
});
test("write failure and missing acknowledgement reject", async () => {
  const c = context(async () => { throw new Error("provider close failed"); });
  await assert.rejects(c.save("preset.json", "{}"), /provider close failed/);
  const unknown = context(async () => ({}));
  await assert.rejects(unknown.save("preset.json", "{}"), /did not confirm/);
});
test("missing native plugin never falls back to blob or share", async () => {
  const c = context();
  await assert.rejects(c.save("preset.json", "{}"), /unavailable/);
});
test("missing injected plugin or save method fails closed", async () => {
  for (const plugins of [undefined, {}, { FileSave: {} }, { FileSave: { saveFile: true } }]) {
    const c = context(() => assert.fail("native save must not run"));
    c.Capacitor.Plugins = plugins;
    await assert.rejects(c.save("preset.json", "{}"), /unavailable/);
  }
  const c = context(() => assert.fail("unavailable plugin must not run"));
  c.Capacitor.isPluginAvailable = () => false;
  await assert.rejects(c.save("preset.json", "{}"), /unavailable/);
});
test("missing bridge rejects the derived page save", integration, async () => {
  const c = context();
  delete c.HyperRigNative;
  await assert.rejects(c.pioSaveFile("preset.json", "{}"), /unavailable/);
});
test("oversized UTF-8 data never reaches native save", async () => {
  const c = context(() => assert.fail("native save must not run"));
  await assert.rejects(c.save("preset.json", "a".repeat(4 * 1024 * 1024 + 1)), /too large/);
  await assert.rejects(c.save("preset.json", "\u00e9".repeat(2 * 1024 * 1024 + 1)), /too large/);
});
function exportContext(c) {
  const notices = [], logs = [];
  Object.assign(c, {
    pioFileName: x => x, all: false, meta: { name: "Preset" }, now: "2026-12-02", presets: [{ meta: { name: "Preset" } }],
    doc: {}, att: { list: {} }, warn: ["a note"], Log: { act: (...args) => logs.push(args) },
    toast: (...args) => notices.push(args), uiAlert: (...args) => notices.push(args),
    errText: x => x, T: x => x,
  });
  const body = functionSource("pioExport");
  const start = body.indexOf("  const file = pioFileName(");
  vm.runInContext(`async function exportTail() {\n${body.slice(start)}`, c);
  return { notices, logs };
}
for (const status of ["saved", "cancel", "failure", "missing"]) {
  test(`export reports success only after acknowledgement: ${status}`, integration, async () => {
    const c = context(status === "missing" ? null : async () => {
      if (status === "failure") throw new Error("write failed");
      return { status };
    });
    const { notices, logs } = exportContext(c);
    await c.exportTail();
    assert.equal(notices.some(n => n[1] === "ok"), status === "saved");
    assert.equal(logs.some(l => l[0] === "preset_export_done"), status === "saved");
    if (status === "cancel") assert.equal(notices.length, 0);
    if (status === "failure" || status === "missing") assert.equal(notices[0][1], "err");
  });
}
function backupContext(status) {
  const c = context(async () => {
    if (status === "failure") throw new Error("write failed");
    return { status };
  });
  const logs = [], notices = [], mutations = [];
  const parsed = { ok: true, warn: [], presets: [], captures: [], irs: [], settings: {}, doc: { attachments: {} } };
  Object.assign(c, {
    pioBusy: false, txn: 0, S: { snap: -1, connected: true, types: [] }, hrState: () => ({ kind: "saved" }),
    edClear: () => {}, pioNow: () => "2026-12-02T00:00:00Z", pioSource: () => ({ app: "test" }),
    readPlist: async () => ({ ok: true, list: [], cur: -1 }), busy: () => {}, pioUnmute: async () => {},
    pioSendLive: async () => [], PIO_LIBEND: x => x, pioLib: () => ({ full: true, list: [] }),
    pioDoc: () => ({}), pioFileName: x => x,
    HyperRigPresetFile: { backup: () => parsed, settingsOf: x => x },
    Log: { act: (...args) => logs.push(args) }, toast: (...args) => notices.push(args), errText: x => x,
    uiAlert: async () => {}, uiConfirm: async () => { mutations.push("restore confirmation"); return true; },
    pioMute: async () => { mutations.push("restore started"); throw new Error("restore must not start"); },
  });
  vm.runInContext(assets["product-backup.js"].split("/* In Settings,")[0], c);
  vm.runInContext(`
    hrBookCan = () => true;
    hrBookSettings = async () => ({});
    hrBookFresh = async () => {};
    hrBookForm = async () => ({ first: true, settings: true });
  `, c);
  return { c, logs, notices, mutations };
}
for (const status of ["cancel", "failure"]) {
  test(`pre-restore backup ${status} prevents all restore mutation and confirmation`, integration, async () => {
    const { c, logs, notices, mutations } = backupContext(status);
    assert.equal(await c.hrRestore("{}"), false);
    assert.deepEqual(mutations, []);
    assert.equal(logs.some(l => l[0] === "backup_done" || l[0] === "restore"), false);
    assert.equal(notices.some(n => n[1] === "ok"), false);
  });
}
test("acknowledged backup returns true and reports success", integration, async () => {
  const { c, logs } = backupContext("saved");
  assert.equal(await c.hrBackup(), true);
  assert.ok(logs.some(l => l[0] === "backup_done"));
});
test("Android USB-only Level volumes controls cannot call pedal commands", integration, () => {
  const controls = [], notices = [];
  const target = { after: (...nodes) => controls.push(...nodes), append: node => controls.push(node) };
  const c = vm.createContext({
    document: { getElementById: () => target, createElement: () => ({ setAttribute() {} }) },
    toast: (...args) => notices.push(args), Pedal: { cmd: () => assert.fail("USB-only command invoked") },
  });
  vm.runInContext(assets["product-loudness-ui.js"], c);
  const buttons = controls.filter(x => x.type === "button");
  assert.equal(buttons.length, 2);
  for (const b of buttons) { assert.equal(b.disabled, true); assert.match(b.title, /desktop editor over USB/); b.onclick(); }
  assert.equal(notices.length, 2);
  assert.doesNotMatch(assets["product-loudness-ui.js"], /\b(?:REC|RECD|INJBEGIN|INJB)\b/);
});
