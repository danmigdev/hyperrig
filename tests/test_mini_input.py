"""The shared fixed input and the editor's calibration, without a sound card."""
import subprocess
import unittest
from pathlib import Path

from tools import build_mini_dev_editor as editor


ROOT = Path(__file__).resolve().parents[1]


def test_input_editor_in_bundle():
    for name in ('product-input.js', 'product-input.css'):
        assert name in editor.PRODUCT_FILES
        assert sum(name in new for _, new in editor.PRODUCT_PAGE) == 1


@unittest.skipUnless(editor.BASE.is_dir(), 'the v4 editor package is not here')
def test_capture_controls_in_shared_editor():
    files = editor.files_of({'area_sha256': 'a' * 64, 'record_sha256': 'b' * 64, 'source_files': 1,
                             'product': {'version': '1.5.0', 'build_id': 'a' * 16}})
    page = files['editor/web/index.html'].decode()
    amp = page[page.index('function renderAmpEditor('):page.index('function renderEditor()')]
    calibration = amp.split('<details ', 1)[1].split('</details>', 1)[0]
    for label in ('<summary>Calibration</summary>', 'id="ampKnobs"', 'id="trimRead"', 'id="ampCal"'):
        assert label in calibration
    assert 'id="ampEqKnobs"' in amp and 'ampEqKnobs' not in calibration
    assert 'val: S.trimH2 || 0, def: 0, unit: "trim", label: "Capture trim"' in amp
    assert 'hrCaptureCalibration(ed, mt ? tk : null)' in amp


def test_capture_meter_only_runs_while_expanded():
    code = """
    const assert = require("node:assert/strict");
    const calls = [], TMv = {}, tmDraw = () => calls.push("draw"), tmKick = () => calls.push("kick");
    const ed = { querySelector: () => "note" }, meter = { el: { setAttribute() {} } };
    const panel = { open: false, isConnected: true, append() {}, parentElement: { append() {} } };
    const $ = id => id === "ampCalibration" && panel;
    globalThis.setInterval = () => {};
    require("node:vm").runInThisContext(require("node:fs").readFileSync("app/mini/product-globals.js", "utf8"));
    hrCaptureCalibration(ed, meter);
    assert.equal(TMv.k, null);
    assert.deepEqual(calls, []);
    panel.open = true; panel.ontoggle();
    assert.equal(TMv.k, meter);
    assert.deepEqual(calls, ["draw", "kick"]);
    panel.open = false; panel.ontoggle();
    assert.equal(TMv.k, null);
    panel.isConnected = false; panel.open = true; panel.ontoggle();
    assert.equal(TMv.k, null);
    """
    subprocess.run(['node', '-e', code], cwd=ROOT, check=True, timeout=10)


def test_pedal_input_uses_shared_controls_without_pi_commands():
    code = """
    const assert = require("node:assert/strict"), fs = require("node:fs"), vm = require("node:vm");
    const fields = {}, find = key => fields[key] ||= {
      add() {}, firstElementChild: {style: {}}, nextElementSibling: {classList: {toggle() {}}}, textContent: ""
    };
    let tick, dial, now = 0;
    const calls = [], writes = [];
    const panel = { querySelector: find, isConnected: true };
    const ctx = { S: { connected: true, hpf: 80 }, Pedal: { gen: 1 }, SHEETBAR: "",
      hrPiPlace: () => null, HR_SET: { is: { lpf: 8000 } }, HR_LPF_STEPS: [], HR_GTR_GATES: [],
      HR_GTR: { is: { active: 0, profiles: [{ name: "Strat", gate: -60, offset: -2 }] } },
      $: find, gdDirty: false, gdRestoring: false, setTimeout(f) { tick = f; },
      document: { hidden: false }, performance: { now: () => now },
      knob: (_, opt) => { dial = opt; return {el: {}, show() {}}; },
      hrPollCommand: async c => { calls.push(c); return ["HRSET peak=4194304,4194304"]; },
      hrInputTrimTurn: async db => { writes.push(db); ctx.HR_SET.is.trim = db; return true; } };
    vm.runInNewContext(fs.readFileSync("app/mini/product-input.js", "utf8"), ctx);
    ctx.hrInputEditor({ dataset: {}, querySelector: () => panel });
    assert.equal(find(".in-level").hidden, true);
    assert.deepEqual(calls, []);
    assert.equal(find("#inHigh").value, "80");
    assert.equal(find("#inLow").value, "8000");
    assert.equal(find("#inGate").value, "-60");
    assert.match(find("#inProfile").textContent, /Strat.*-2 dB/);
    (async () => {
      await new Promise(setImmediate);
      ctx.HR_SET.is.trim = 0;
      await tick();
      assert.equal(find(".in-level").hidden, false);
      assert.deepEqual([dial.min, dial.max, dial.def], [-30, 12, 0]);
      assert.equal(find("#inMeasure").disabled, false);
      find("#inMeasure").onclick();
      for (let i = 0; i < 26; i++) { now += 200; await tick(); }
      assert.equal(calls.length, 27);
      assert.ok(calls.every(c => c === "HRSET peak"));
      assert.equal(find("#inApply").textContent, "Apply -6 dB");
      assert.deepEqual(writes, []);
      find("#inApply").onclick();
      await new Promise(setImmediate);
      assert.deepEqual(writes, [-6]);
      await dial.onChange(3);
      assert.deepEqual(writes, [-6, 3]);
      assert.equal(ctx.HR_SET.is.lpf, 8000);
    })().catch(e => { console.error(e); process.exitCode = 1; });
    """
    subprocess.run(['node', '-e', code], cwd=ROOT, check=True, timeout=10)


def test_pedal_trim_protocol_and_cpu_budget():
    code = """
    const assert = require("node:assert/strict"), fs = require("node:fs"), vm = require("node:vm");
    const writes = [], notices = [];
    const ctx = { S: { connected: true, cpu: [951, 2350] }, DEMO: false,
      document: { getElementById: () => null }, setInterval() {}, toast: msg => notices.push(msg),
      Pedal: { async cmd(line) {
        writes.push(line);
        return ["HRSET press=0 lpf=6000 " + line.split(" ")[1]];
      }} };
    vm.runInNewContext(fs.readFileSync("app/mini/product-options.js", "utf8"), ctx);
    const parse = s => ctx.hrSetParse(["HRSET press=0 lpf=6000" + s]);
    assert.equal(parse("").lpf, 6000);
    assert.equal(parse("").trim, undefined);
    for (const bad of ["-31", "13", "01", "-0", "0.5"]) assert.equal(parse(" trim=" + bad), null);
    ctx.hrPiPlace = () => "pi";
    assert.equal(parse(" trim=-6").trim, undefined);
    ctx.hrPiPlace = () => "";
    vm.runInNewContext('HR_SET.is = hrSetParse(["HRSET press=0 lpf=6000 trim=0"])', ctx);
    (async () => {
      assert.equal(await ctx.hrInputTrimTurn(-6), false);
      assert.equal(notices.length, 1);
      assert.deepEqual(writes, []);
      ctx.S.cpu[0]--;
      assert.equal(await ctx.hrInputTrimTurn(-6), true);
      ctx.S.cpu[0] = 2350;
      assert.equal(await ctx.hrInputTrimTurn(3), true);
      assert.equal(await ctx.hrInputTrimTurn(0), true);
      assert.deepEqual(writes, ["HRSET trim=-6", "HRSET trim=3", "HRSET trim=0"]);
      assert.deepEqual([...ctx.hrSetLines()], ["HRSET press=0", "HRSET lpf=6000", "HRSET trim=0"]);
    })().catch(e => { console.error(e); process.exitCode = 1; });
    """
    subprocess.run(['node', '-e', code], cwd=ROOT, check=True, timeout=10)


def test_input_trim_suggestion():
    # The target uses the raw sample peak, so applying the same measurement
    # twice cannot add the current trim again. Clipping requires analog gain.
    code = """
    const assert = require("node:assert/strict");
    const { suggestion } = require("./app/mini/product-input.js");
    for (const [peak, db] of [[4194304, -6], [2097152, 0], [1048576, 6], [524288, 12], [10000, 12]]) {
      assert.equal(suggestion(peak).value, db);
    }
    for (const peak of [0, 100, -1, NaN, 8388607, 8388608])
      assert.equal(suggestion(peak).value, undefined);
    assert.match(suggestion(8388607).text, /clipped/);
    assert.match(suggestion(0).text, /too low/);
    """
    subprocess.run(['node', '-e', code], cwd=ROOT, check=True, timeout=10)
