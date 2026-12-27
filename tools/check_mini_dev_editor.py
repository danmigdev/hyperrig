"""Use the development editor's page in an isolated headless browser with a simulated pedal. No device is opened.

The page of tools/build_mini_dev_editor.py runs unmodified. navigator.serial is replaced, before any page script, by a
simulated port whose pedal answers with the lines recorded from MINI v4 (tests/data/pedal_answers.json), an empty preset
store, and a chain, presets, scenes, stereo and footswitch settings that follow the commands. The check connects, taps the tempo,
types one, uses the tuner and the amp switch, makes presets, adds and moves blocks, follows a footswitch, uses scenes,
stereo, the footswitch panel and the stage view, as a person would, and reads back what the page sent and shows.
For the editor of a product build the pedal answers HRID and keeps captures and IRs; the check also looks at the three switches and at
banks above nine, measures every control of every view, uploads a .nam and a .wav, adds the block that was waiting for it, reads an IR back and deletes it, and connects a
second, a third and a fourth time, to a pedal with another build, to one without HRID and to a newer one: the page says so in plain words, and nothing that changes the pedal may be sent.

This says that the page and its policy do what they should with the firmware's documented answers. It is no test of a
pedal, its audio or its switches.

Usage, from the repository root:
    python -B tools/check_mini_dev_editor.py --bundle build/hyperrig-mini-dev-editor-NN --output build/CHECK-NN
"""
from __future__ import annotations

import argparse
from functools import partial
import http.server
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_mini_dev_editor as editor  # noqa: E402
from tools import page_driver as browser  # noqa: E402
from tools import simulated_globals  # noqa: E402
from tools import browser_ports  # noqa: E402
from tools import effects_reference  # noqa: E402

RECORDED = ROOT / 'tests/data/pedal_answers.json'          # {query: lines}, as a TANK-MINI with MINI v4 answered
require = editor.require
PEDAL = r'''
(() => {
  const recorded = __RECORDED__;
__GLOBALS__  const pedal = {amp: 1, ampeq: [0, 0, 0, 0, 0, 0], gain: [0, 0], bpm: 1200, tuner: [0, 1, 440], presets: {}, current: -1,
    scenes: "0".repeat(__SCENES__), scene: -1, names: Array(__SCENES__).fill(""), stereo: 0, chain: {P: [], Q: []}, store: {}, changes: 5, sent: [], opened: 0,
    layout: "factory", mode: "preset", fsa: [0, 1, 2, 3].map(f => [[1, f, 255], [[4, 9, 7, 3][f], 0, 255], [0, 0, 255]]), press_bits: [1, 1, 1, 1], saved_settings: 0,
    /* A footswitch selects a stored preset: the pedal changes by itself. */
    press(n) { if (!this.store[n]) return; this.load(n); this.changes++; this.events.push(n); },
    events: [],
    keep() { return JSON.parse(JSON.stringify({amp: this.amp, ampeq: this.ampeq, gain: this.gain, bpm: this.bpm, scenes: this.scenes,
      scene: this.scene, names: this.names, stereo: this.stereo, chain: this.chain, ampx: this.ampx ?? 1, mix: this.mix, xo: this.xo, outs: this.outs,
      ...(this.snapcap.some(v => v >= 0) ? {snapcap: this.snapcap, c_slot: this.alone() ? this.capOwn : this.cap_slot} : {})})); },
    /* A capture for each scene, as the firmware has it (mini/product/scenes.c). */
    snapcap: Array(8).fill(-1), capOver: 0, capOwn: -1,
    alone() { if (this.cap_slot !== this.capOver - 1) this.capOver = 0; return this.capOver; },
    sceneCapture(k) { if (this.scenes[k] !== "1") return; const own = this.alone() ? this.capOwn : this.cap_slot, want = this.snapcap[k] >= 0 ? this.snapcap[k] : own;
      if (want < 0 || want !== this.cap_slot && !this.caps[want]) return;
      if (want !== this.cap_slot) { this.cap = this.caps[want]; this.cap_slot = want; this.swaps = (this.swaps || 0) + 1; } this.capOwn = own; this.capOver = want === own ? 0 : want + 1; },
    outs: {}, at: "start",          // the output gains of scenes, where a check gave them some; what plays: a scene, or what a preset starts with
    load(n) { const s = this.store[n]; this.snapcap = Array(8).fill(-1); this.capOver = 0; Object.assign(this, JSON.parse(JSON.stringify(s))); this.current = n; this.outs = this.outs || {}; this.at = "start";
      if (s.snapcap) { const own = s.c_slot, over = this.scene >= 0 ? s.snapcap[this.scene] : -1, want = over >= 0 ? over : own;
        if (this.caps[want]) { this.cap = this.caps[want]; this.cap_slot = want; } this.capOwn = own; this.capOver = over >= 0 && over !== own ? over + 1 : 0; } }};
  const types = {}; { let cur = null; for (const line of recorded["FXT"] || []) {
    let m = /^FXT (\d+) (\S+) cost=(\d+)(?:.* mem=(\d+))?/.exec(line); if (m) { cur = types[m[2]] = {id: +m[1], cost: +m[3], mem: +(m[4] || 0), p: [0, 0, 0, 0, 0, 0, 0]}; continue; }
    m = /^FXT\s+(\d+) (\S+) -?\d+\.\.-?\d+ \((-?\d+)\)$/.exec(line); if (m && cur) { cur.p[+m[1]] = +m[3]; if (m[2] === "os_n") cur.os = +m[1]; } } }
  const find = id => { for (const b of ["P", "Q"]) { const i = pedal.chain[b].findIndex(x => x.id === id); if (i >= 0) return [b, i, pedal.chain[b][i]]; } return null; };
  pedal.bank = 1;
  pedal.budget = pedal.room = Infinity; pedal.shown = "0/22718";      // what FXC finds room in, and what LVL says
  // the settings for every preset: the answers of tools/simulated_globals.py; a wrong answer instead of one, the load of the pedal beside the EQ
  pedal.globals = makeGlobals(); pedal.kept = ""; pedal.wrong = null; pedal.ticks = 0; pedal.refused_globals = 0;
  pedal.live = () => ({gain: pedal.gain[0], trim: Math.round(2 * (pedal.cap ? pedal.cap.trim : 0)), level: null, slot: pedal.cap_slot, audio: pedal.audio});
  pedal.reading = (peak, rms) => calibWindow(pedal.globals, pedal.live(), peak, rms);
  pedal.midi = {wanted: 0, port: 0, takes: 2, set: "010001141516171807" + "66" + "ff00000064".repeat(4),
    get(i) { return parseInt(this.set.slice(2 * i, 2 * i + 2), 16); }, knob(k) { return [0, 1, 2, 3, 4].map(i => this.get(10 + 5 * k + i)).join(); }};
  // The processor's clock (the application's CLKSTATE and CLKTEST): the speed, and what each step gave.
  pedal.clock = {mhz: 360, steps: ["ok", "untested", "untested", "untested"], test: [396, "ok", "ok", "ok"],
    line() { const best = this.mhz, tested = this.steps.some((s, i) => i && s !== "untested");
      return `CLKSTATE mhz=${this.mhz} state=${tested ? "ok" : "untested"} why=${tested ? "test" : "none"} target=${this.mhz} hi=396 safe=0 boot=0 prev=c148618c prev_ok=1 ` +
        `ck=c1ac6168 cr=00000000 best=${best} steps=${[360, 372, 384, 396].map((m, i) => m + ":" + this.steps[i]).join(",")} crash_step=0 bud=12715 lim=154950 base=142235 eng=1`; }};
  // The parts wished for the pedal's start (mini/product/features.c, HRFEAT): bit 1 USB audio on, bit 2 Bluetooth off.
  pedal.features = {want: 0, now: 0, can: 3};
  pedal.music = 0;                          // whether music plays over Bluetooth, as BTAUDIO says it (mini/product/hyperrig.c)
  // Global pedal settings, including input trim in dB. Peak reads are transient.
  pedal.hrset = {press: 0, lpf: 0, trim: 0};
  pedal.inputPeak = [0, 0];
  pedal.ramps = "00".repeat(18);           // the ramps of A, B and C (mini/product/ramp.c)
  pedal.pairs = "00".repeat(12);           // A+B and B+C in Custom (mini/product/pairs.c)
  pedal.tiles = "";                         // the stage view's rows, the editor's bytes (mini/product/own.c); "" for none
  pedal.gtr = "01ff00000000000000000000000000000080000000000000000000000000000000800000000000000000000000000000008000000000000000000000000000000080";   // the guitar profiles as GTR says them (mini/product/profiles.c): format, in use, four
  pedal.map = Array(24).fill("00".repeat(8)); pedal.mapLast = ["00", "00", "00", 0];      // MIDI's map (mini/product/map.c)
  /* MIDI's map as the firmware answers it. */
  function mapAnswer(a) {
    if (a[0] === "last") return [`MAP last ${pedal.mapLast.join(" ")}`];
    if (a.length === 2 && /^\d+$/.test(a[0]) && +a[0] < 24 && /^=[0-9a-f]{16}$/.test(a[1])) { pedal.map[+a[0]] = a[1].slice(1); return [`MAP ${a[0]} ${pedal.map[+a[0]]}`]; }
    return [...pedal.map.map((e, k) => [k, e]).filter(([, e]) => e.slice(0, 2) !== "00").map(([k, e]) => `MAP ${k} ${e}`), "MAP end"];
  }
  /* A stored preset read and written whole (mini/product/records.c): here the record's payload is the preset as this pedal keeps it, as JSON. */
  const crc32 = bytes => { let c = ~0; for (const b of bytes) { c ^= b; for (let k = 0; k < 8; k++) c = c >>> 1 ^ (0xedb88320 & -(c & 1)); } return (~c >>> 0); };
  const hex8 = n => n.toString(16).padStart(8, "0");
  function recordOf(n) {
    const s = pedal.store[n]; if (!s) return null;
    const payload = [...new TextEncoder().encode(JSON.stringify({name: pedal.presets[n], store: s}))], head = Array(40).fill(0), put = (at, v) => { for (let k = 0; k < 4; k++) head[at + k] = v >>> 8 * k & 255; };
    put(0, 0x51474b54); put(4, payload.length); put(8, crc32(payload));
    [...new TextEncoder().encode(String(pedal.presets[n]).slice(0, 23))].forEach((b, k) => { head[16 + k] = b; });
    return [...head, ...payload];
  }
  function recordAnswer(a) {
    const n = +a[0];
    if (!/^\d+$/.test(a[0] || "") || n >= 30) return ["PREC bad"];
    if (a.length <= 2 && (!a[1] || a[1] === "head")) {
      const r = recordOf(n), len = r ? r.length - 40 : 0, sum = r ? r[8] | r[9] << 8 | r[10] << 16 | r[11] << 24 : 0, first = `PREC ${n} ${len} ${hex8(sum >>> 0)}`;
      if (a[1] === "head") return [first];
      const lines = [first];
      for (let k = 0; r && k < r.length; k += 64) lines.push(`PREC ${n} +` + r.slice(k, k + 64).map(b => b.toString(16).padStart(2, "0")).join(""));
      return [...lines, "PREC end"];
    }
    if (a[1] === "begin") { pedal.rec = {n, len: +a[2], sum: a[3], bytes: []}; return [`PREC ${n} begin`]; }
    if (/^\+/.test(a[1] || "") && pedal.rec && pedal.rec.n === n) { pedal.rec.bytes.push(...a[1].slice(1).match(/../g).map(x => parseInt(x, 16))); return [`PREC ${n} ${pedal.rec.bytes.length}`]; }
    if (a[1] === "end" && pedal.rec && pedal.rec.n === n) {
      const r = pedal.rec, payload = r.bytes.slice(40); pedal.rec = null;
      if (payload.length !== r.len || hex8(crc32(payload)) !== r.sum) return [`PREC ${n} bad`];
      const kept = JSON.parse(new TextDecoder().decode(new Uint8Array(payload))); pedal.store[n] = kept.store; pedal.presets[n] = kept.name; pedal.recWrites = (pedal.recWrites || 0) + 1;
      return [`PREC ${n} ok`];
    }
    pedal.rec = null; return [`PREC ${n} bad`];
  }
  /* MIDI as the firmware answers it (mini/product/midi.c); takes: what becomes of the port when it is turned on. */
  function midiAnswer(a) {
    const m = pedal.midi, word = a[0] || "";
    if (word === "on" || word === "off") { m.port = word === "off" ? 0 : m.takes; m.wanted = m.port === 2 ? 1 : 0; }
    else if (/^=[0-9a-f]{60}$/.test(word)) m.set = word.slice(1);
    return [`MIDI ${m.port} ${m.wanted} ${m.set} 0 0`];
  }
  const settings = () => `FSMODE layout=${pedal.layout} mode=${pedal.mode} bank=${pedal.bank} bypass=0`;
  function panelAnswer(word, a) {
    if (word === "FSA") {
      if (a.length) { const [f, g, ...r] = a.map(Number); pedal.fsa[f][g] = r; return [`FSA end ok ${a.join(" ")}`]; }
      return [...pedal.fsa.flatMap((x, f) => x.map((r, g) => `FSA ${f} ${g} ${r.join(" ")}`)), "FSA end"];
    }
    if (word === "FSMODE") { const m = /^layout=(\w+)$/.exec(a[0] || ""); if (m) { if (pedal.layout !== m[1]) pedal.mode = "preset"; pedal.layout = m[1]; }
      const k = /^mode=(\w+)$/.exec(a[0] || ""); if (k) pedal.mode = k[1]; return [settings()]; }
    if (word === "FSPRESS") { if (a.length) pedal.press_bits[+a[0]] = +a[1]; return [`FSPRESS ${pedal.press_bits.join(" ")}`]; }
    if (word === "FSLED") { const of = f => `FSLED ${f} ` + (pedal.leds[f] ? `custom on=${pedal.leds[f][0]} off=${pedal.leds[f][1]}` : "auto on=ffffff off=202020");
      if (a.length) { pedal.leds[+a[0]] = a[1] === "auto" ? null : a.slice(1, 3); return [of(+a[0])]; } return [...[0, 1, 2, 3].map(of), "FSLED end"]; }
    if (word === "LEDCFG") { const m = /^(\w+)=(\w+)$/.exec(a[0] || ""); if (m) pedal.light[m[1]] = m[2];
      return ["LEDCFG " + Object.entries(pedal.light).map(([k, v]) => `${k}=${v}`).join(" ")]; }
    if (word === "FSDO") { const n = "abcd".indexOf(a[0]); if (n >= 0 && pedal.store[n]) pedal.press(n); return [settings()]; }
    if (word === "GSAVE") { pedal.saved_settings++; pedal.kept = JSON.stringify({...pedal.globals, pages: 0, cal: 0}); return globalAnswer(pedal.globals, pedal.live(), word, a); }
  }
  pedal.leds = [null, null, null, null]; pedal.light = {bright: "100", tuner: "needle", tap: "1", meter: "edit", hold: "1", anim: "1", idle: "0"};
  pedal.irs = {}; pedal.ir = null; pedal.ir_slot = -1; pedal.up = null;
  // a byte of a line lost on the way, as the pedal did on 2026-11-24: once at these places, or every time at one
  pedal.lose = []; pedal.loseAlways = -1;
  const lost = at => { if (at === pedal.loseAlways) return 1; const i = pedal.lose.indexOf(at); if (i < 0) return 0; pedal.lose.splice(i, 1); return 1; };
  const crc = data => { let c = -1; for (const b of data) { c ^= b; for (let k = 0; k < 8; k++) c = c & 1 ? c >>> 1 ^ 0xedb88320 : c >>> 1; } return ((c ^ -1) >>> 0).toString(16).padStart(8, "0"); };
  function irAnswer(word, a) {
    if (word === "IRBEGIN") { const n = +a[0]; pedal.up = n ? {n, gain: +a[1], fs: +a[2], data: new Uint8Array(2 * n)} : null; return [`OK IRBEGIN ${n}`]; }
    if (word === "IRB") { let k = 0; const at = +a[0], all = a[1].match(/../g).map(x => parseInt(x, 16)), part = all.slice(0, all.length - lost(at));
      if (pedal.up) for (; k < part.length && at + k < pedal.up.data.length; k++) pedal.up.data[at + k] = part[k]; return [`OK IRB ${at} ${k}`]; }
    if (word === "IREND") { const has = crc(pedal.up.data); if (has !== a[0]) return [`ERR IREND crc ${has} != ${a[0]}`];
      pedal.ir = pedal.up; pedal.ir_slot = -1; pedal.up = null; return [`IR ok ${pedal.ir.n} samples gain ${pedal.ir.gain} mdB fs ${pedal.ir.fs}`]; }
    if (word === "ILIST") return [...Object.entries(pedal.irs).map(([k, x]) => `IRS ${k} ${x.data.length} '${x.name}' fs=${x.fs}`), `ILIST end current=${pedal.ir_slot} slots=8`];
    if (word === "ISAVE") { if (!pedal.ir) return ["ERR ISAVE IR missing"]; const name = a.slice(1).join(" "); pedal.irs[a[0]] = {...pedal.ir, name}; pedal.ir_slot = +a[0];
      return [`ISAVE ok ${a[0]} '${name}' ${pedal.ir.n} samples fs=${pedal.ir.fs}`]; }
    const x = pedal.irs[word === "FXIR" ? a[1] : a[0]];
    if (!x) return [`ERR ${word} empty or invalid slot`];
    if (word === "ILOAD") { pedal.ir = x; pedal.ir_slot = +a[0]; return [`ILOAD ok ${a[0]}`]; }
    if (word === "IDEL") { delete pedal.irs[a[0]]; if (pedal.ir_slot === +a[0]) pedal.ir_slot = -1; return [`IDEL ok ${a[0]}`]; }
    if (word === "FXIR") { find(+a[0])[2].p[2] = +a[1] + 1; return [`FXIR ok ${a[0]} ${a[1]}`]; }
    if (word === "IREAD" && a.length === 1) return [`IREAD ${a[0]} len=${x.data.length} crc=${crc(x.data)} id=00000000 aux=${x.gain} fs=${x.fs} name='${x.name}'`];
    if (word === "IREAD") { const part = x.data.subarray(+a[1], +a[1] + 96); return [`IREAD ${a[0]} ${a[1]} ${part.length} ${crc(part)} ${btoa(String.fromCharCode(...part))}`]; }
  }
  // the pedal's own capture, kept in the library: what the sounds of the page are made of
  pedal.cap = {data: new Uint8Array(4892), trim: 0, name: "A2"}; pedal.caps = {9: pedal.cap}; pedal.cap_slot = 9; pedal.audio = 2; pedal.stops = 0;
  function captureAnswer(word, a) {
    if (word === "AUDIO") { if (a[0] === "OFF") { pedal.audio = 0; pedal.stops++; } if (a[0] === "A2L") pedal.audio = 2; return [`AUDIO ${pedal.audio} rc=0 ms=40`]; }
    if (word === "LDBEGIN") { const n = +a[0]; if (!n || n > 8192) return [`ERR LDBEGIN length ${n} (max 8192)`]; pedal.up = {n, data: new Uint8Array(n)}; return [`OK LDBEGIN ${n}`]; }
    if (word === "LDB") { let k = 0; const at = +a[0], part = a[1].match(/../g).map(x => parseInt(x, 16));
      if (pedal.up) for (; k < part.length && at + k < pedal.up.data.length; k++) pedal.up.data[at + k] = part[k]; return [`OK LDB ${at} ${k}`]; }
    if (word === "LDEND") { const has = crc(pedal.up.data); if (has !== a[0]) return [`ERR LDEND crc ${has} != ${a[0]}`];
      if (String.fromCharCode(...pedal.up.data.slice(0, 4)) !== "A2L1") return [`LOAD rc=-2 name='' audio=${pedal.audio}`];
      pedal.cap = {data: pedal.up.data, trim: 0}; pedal.cap_slot = -1; pedal.up = null; return [`LOAD rc=0 name='A2' layers=23 channels=3 audio=${pedal.audio} engine=A2L ms=30`]; }
    if (word === "CLIST") return [...Object.entries(pedal.caps).map(([k, x]) => `CAP ${k} ${x.data.length} '${x.name}' trim=${x.trim.toFixed(1)}`), `CLIST end current=${pedal.cap_slot} slots=15`];
    if (word === "CSAVE") { const live = pedal.cap || {data: new Uint8Array(4892), trim: 0}; const name = a.slice(1).join(" "); pedal.caps[a[0]] = {...live, name}; pedal.cap = pedal.caps[a[0]]; pedal.cap_slot = +a[0];
      return [`CSAVE ok ${a[0]} '${name}' ${live.data.length} B`]; }
    if (word === "CTRIM") { const k = a[0] === "live" ? pedal.cap_slot : +a[0], x = a[0] === "live" ? pedal.cap : pedal.caps[k]; if (!x) return ["ERR CTRIM"]; x.trim = +a[1];
      return [`CTRIM ok slot=${k} trim=${x.trim.toFixed(1)} saved=${a[0] === "live" ? 0 : 1}`]; }
    const x = pedal.caps[a[0]];
    if (!x) return [`ERR ${word} empty or invalid slot (-1)`];
    if (word === "CLOAD") { pedal.cap = x; pedal.cap_slot = +a[0]; return [`CLOAD ok ${a[0]} audio=${pedal.audio}`]; }
    if (word === "CDEL") { delete pedal.caps[a[0]]; if (pedal.cap_slot === +a[0]) pedal.cap_slot = -1; return [`CDEL ok ${a[0]}`]; }
    if (word === "CREAD" && a.length === 1) return [`CREAD ${a[0]} len=${x.data.length} crc=${crc(x.data)} id=00000000 aux=0 fs=0 name='${x.name}'`];
    if (word === "CREAD") { const part = x.data.subarray(+a[1], +a[1] + 96); return [`CREAD ${a[0]} ${a[1]} ${part.length} ${crc(part)} ${btoa(String.fromCharCode(...part))}`]; }
  }
  // The chain as the firmware keeps it (tools/check_mini_places.py): ten blocks in a section and sixteen in all, three splits in a section, a level and a
  // crossover for each place of a split. What it refuses is kept in "refusals".
  const none = () => ({P: [[0, 0], [0, 0], [0, 0]], Q: [[0, 0], [0, 0], [0, 0]]});
  pedal.mix = none(); pedal.xo = none(); pedal.refusals = [];
  const refused = text => { pedal.refusals.push(text); return [text]; };
  const splits = b => { let n = -1, before = false; return pedal.chain[b].map(x => { const on = x.lane > 0; if (on && !before) n++; before = on; return on ? n : -1; }); };
  // the knobs of the capture that plays, from what is behind it (docs/PARAMETRIC_NAM.md)
  function ampKnobs() {
    const d = pedal.cap && pedal.cap.data, out = [], v = d && new DataView(d.buffer, d.byteOffset, d.length), n = d ? d.length : 0;
    if (n > 60 && v.getUint16(n - 6, true) === 0x5041) {
      const at = n - v.getUint16(n - 8, true);
      for (let k = 0; k < d[at + 5]; k++) out.push("AMPK " + [...d.slice(at + 12 + 26 * k, at + 38 + 26 * k)].map(x => x.toString(16).padStart(2, "0")).join(""));
    }
    return [...out, "AMPK end"];
  }
  // the measure of loudness (mini/product/loudness.c) in the memory of REC and INJ: how loud each preset and scene is stands in pedal.loud, "preset,scene" or "preset,start"
  pedal.loud = {}; pedal.level = null; pedal.rec = null; pedal.inj = null; pedal.guitar = null; pedal.played = 0; pedal.strokes = 0; pedal.late = null; pedal.full = false; pedal.busy = 0;
  const endLevel = () => {
    const l = pedal.level; if (!l) return;
    pedal.level = pedal.rec = pedal.inj = null;
    if (l.preset !== pedal.current && pedal.store[l.preset]) { pedal.load(l.preset); pedal.changes++; }
    if (l.scene >= 0 && l.preset === pedal.current && l.scene !== pedal.scene) { pedal.scene = pedal.at = l.scene; if (pedal.outs[l.scene] !== undefined) pedal.gain = [pedal.gain[0], pedal.outs[l.scene]]; }
  };
  pedal.stopLevel = endLevel;                                  // a footswitch, or the pedal by itself
  function levelAnswer(word, a) {
    const r = pedal.rec, floatOf = v => new Uint32Array(Float32Array.of(v).buffer)[0];
    if (word === "REC") { if (pedal.full) return ["ERR REC out of memory"]; pedal.rec = {words: new Array(+a[1]).fill(0xdeadbeef)}; return [`REC tap=4 n=${a[1]} pos=0 scale=26 fs=48077`]; }
    if (word === "RECD") { if (!r || +a[0] >= r.words.length) return [`ERR RECD nothing at ${a[0]} (recorded 0)`];
      return [`RECD ${a[0]} ` + r.words.slice(+a[0], +a[0] + 24).map(w => (w >>> 0).toString(16).padStart(8, "0")).join("")]; }
    if (word === "INJBEGIN") { pedal.inj = new Uint8Array(2 * a[0]); return [`OK INJBEGIN ${a[0]}`]; }
    if (word === "INJB") { let k = 0; const at = +a[0], all = a[1].match(/../g), part = all.slice(0, all.length - lost(at)); if (!at) pedal.strokes++;
      if (pedal.inj) for (; k < part.length && at + k < pedal.inj.length; k++) pedal.inj[at + k] = parseInt(part[k], 16); return [`OK INJB ${at} ${k}`]; }
    const b = (a[0] || "").match(/../g)?.map(x => parseInt(x, 16)) || [], signed = v => v << 24 >> 24;
    if (b[0] === 1) { endLevel(); return ["HRLV 0 -1"]; }
    if (b[0] === 2) {
      const s = pedal.store[b[1]]; if (b.length !== 11 || !s) return [`HRLV ${s ? 2 : -4} -1`];
      if (b[2] !== 127) s.gain[1] = signed(b[2]);
      for (let k = 0; k < 8; k++) if (b[3 + k] !== 127) s.outs = {...s.outs, [k]: signed(b[3 + k])};
      return ["HRLV 0 -1"];
    }
    if (!pedal.level) pedal.level = {preset: pedal.current, scene: pedal.scene};
    if (b[0] >= 5 && (!r || r.words.length < (b[0] === 5 ? 1142 : 32 + b[4]))) return [`HRLV ${b[0]} ${r ? r.words[0] : -1}`];
    if (b[0] === 5) { r.mode = 5; r.words[0] = 0; return ["HRLV 0 0"]; }
    if (b[0] === 6) {
      const [, length, plays, before, total] = b, what = `${pedal.current},${pedal.at}`, base = pedal.loud[what] ?? -20, unsettled = pedal.unsettled === what && plays < 3;
      const part = v => floatOf(10 ** ((v + 0.691) / 10)), level = base + [0, 1.5, -1.5][(pedal.strokes - 1) % 3];
      r.mode = 6; r.heard = pedal.inj;
      if (pedal.late === what) pedal.und = (pedal.und || 0) + 1;
      r.words.splice(0, 3, total, Math.round(2 ** 26 * 10 ** (((pedal.peaks || {})[what] ?? base + 10) / 20)), 0);
      const echo = pedal.echo > 0 && pedal.echo--;
      for (let i = 0; i < total; i++) r.words[32 + i] = i < before / 4 ? echo ? part(level - 9) : 0 : part(echo ? level + 3 : i < (before + length) / 4 && unsettled ? level - 3 : level);
      return ["HRLV 0 0"];
    }
    if (r && r.mode === 5) {                                   // time goes by: a third of a second, or more than the ring holds
      const count = pedal.busy && pedal.played > 60000 ? (pedal.busy--, 9600) : 3840;
      for (let i = 0; i < count; i += 8, r.words[0] += 8, pedal.played += 8) { let w = 0; for (let k = 7; k >= 0; k--) w = w << 4 | parseInt(pedal.guitar[pedal.played + k] || "0", 16); r.words[32 + r.words[0] / 8 % 1024] = w >>> 0; }
    }
    return [`HRLV 0 ${r ? r.words[0] : -1}`];
  }
  function chainAnswer(word, a) {
    if (word === "FXA") {
      if (!types[a[2]]) return ["ERR FXA unknown effect"];
      if (a[2] === "ir" && !pedal.ir) return ["ERR FXA ir: no IR loaded (tankg_load_ir.py)"];
      if (pedal.chain[a[0]].length >= 10 || pedal.chain.P.length + pedal.chain.Q.length >= 16) return refused("ERR FXA bank full");
      const used = new Set([...pedal.chain.P, ...pedal.chain.Q].map(x => x.id)); let id = 0; while (used.has(id)) id++;
      pedal.chain[a[0]].splice(Math.min(+a[1], pedal.chain[a[0]].length), 0, {id, type: a[2], on: 1, p: types[a[2]].p.slice()});
      return [`FXA id=${id} ${a[2]}`, "FX cpu=490/21418 ticks (2%) mem_fx=0 B"];
    }
    if (word === "FXMIX" || word === "FXXO") {
      const of = word === "FXMIX" ? pedal.mix : pedal.xo, say = (b, g) => `${word} ${b} ${g} ${of[b][g].join(" ")}`;
      if (!a.length) return [...["P", "Q"].flatMap(b => [...Array(Math.max(...splits(b), -1) + 1).keys()].map(g => say(b, g))), word + " end"];
      if (+a[1] > 2) return [`ERR ${word} usage`];
      of[a[0]][+a[1]] = [+a[2], a[3] === undefined ? of[a[0]][+a[1]][1] : +a[3]];
      return [say(a[0], +a[1])];
    }
    if (word === "FXS") return [...["P", "Q"].flatMap(b => pedal.chain[b].map((x, i) =>
      `FX ${b}${i} id=${x.id} ${x.type} on=${x.on} p=${x.p.join(",")} ticks=${x.on ? 695 : 1857} l=${x.lane || 0} g=${splits(b)[i]} fu=0 mem=0`)),
      ...chainAnswer("FXMIX", []).slice(0, -1), ...chainAnswer("FXXO", []).slice(0, -1),
      `FXS amp=${pedal.ampx ?? 1} on=${pedal.amp}`, "FXS cpu=738/21418 ticks (3%) mem_fx=0 B", "FXS c1=0 a=0 wait=0/0 jobs=0 to=0 seq=0 skip=0 laneB par=0",
      "FXS eng=0 posts=0 takes=0 canc=0 lat=0/0 run=0",
      "FXS lockq=0 locks=1 spinfull=0 spinmax_us=2443 heavy=0 hspinfull=0 hspinmax_us=0 hsettle=0", "FXS peak=4406 ticks skipped=0"];
    if (word === "PNEW") { pedal.snapcap = Array(8).fill(-1); pedal.capOver = 0; Object.assign(pedal, {chain: {P: [], Q: []}, current: -1, scenes: "0".repeat(__SCENES__), scene: -1, names: Array(__SCENES__).fill(""), amp: 1, ampx: 1, ampeq: [0, 0, 0, 0, 0, 0]}); return ["PNEW ok"]; }
    if (word === "FXC") {              // as mini/product/replace.c: the preset and the block are compared first, and what does not fit changes nothing
      const at = find(+a[1]), all = [...pedal.chain.P, ...pedal.chain.Q], sum = k => all.reduce((n, x) => n + (x !== at[2] && (x.on || k === "mem") ? types[x.type][k] : 0), 0);
      if (a.length !== 4) return ["ERR FXC <preset> <id> <type> <new type>"];
      if (+a[0] !== pedal.current) return ["ERR FXC another preset"];
      if (!at || at[2].type !== a[2]) return ["ERR FXC another block"];
      if (!types[a[3]]) return ["ERR FXC unknown effect"];
      if (a[3] === "ir" && !pedal.ir) return ["ERR FXC no IR loaded"];
      if (at[2].on && sum("cost") + types[a[3]].cost > pedal.budget) return ["ERR FXC not enough CPU"];
      if (at[2].on && sum("mem") + types[a[3]].mem > pedal.room) return [`ERR FXC out of memory (needs ${Math.ceil(types[a[3]].mem / 1024)} kB)`];
      const used = new Set(all.map(x => x.id)); let id = 0; while (used.has(id)) id++;
      if (id > 15) id = at[2].id;
      pedal.chain[at[0]][at[1]] = {id, type: a[3], on: at[2].on, lane: at[2].lane, p: types[a[3]].p.slice()};
      return [`FXC id=${id} ${a[3]}`, "FX cpu=490/21418 ticks (2%) mem_fx=0 B"];
    }
    const at = find(+a[0]);
    if (!at) return [`ERR ${word} no such block`];
    const [bank, index, block] = at;
    if (word === "FXP") { block.p[+a[1]] = +a[2]; return [`FXP ok ${a[2]}`]; }
    const many = () => ["P", "Q"].some(b => Math.max(...splits(b), -1) > 2);
    if (word === "FXL") { const was = block.lane; block.lane = +a[1]; if (many()) { block.lane = was; return refused("ERR FXL too many parallel groups (max 3 per bank)"); } return [`FXL ok ${a[0]} ${a[1]}`]; }
    if (word === "FXE") { block.on = +a[1]; return ["FXE ok cpu=0/20903 ticks (0%) mem_fx=0 B"]; }
    if (word === "FXR") { pedal.chain[bank].splice(index, 1); return ["FXR ok cpu=0/20762 ticks (0%) mem_fx=0 B"]; }
    if (word === "FXM") {
      if (bank !== a[1] && pedal.chain[a[1]].length >= 10) return refused("ERR FXM bank full");
      const was = JSON.stringify(pedal.chain);
      pedal.chain[bank].splice(index, 1); pedal.chain[a[1]].splice(Math.min(+a[2], pedal.chain[a[1]].length), 0, block);
      if (many()) { pedal.chain = JSON.parse(was); return refused("ERR FXM too many parallel groups (max 3 per bank)"); }
      return ["FXM ok"];
    }
  }
  function answer(line) {
    const word = line.split(" ")[0], a = line.split(" ").slice(1);
    if (pedal.hook) pedal.hook(line);
    { const own = pedal.before && pedal.before(line); if (own) return own; }
    if (line === "PING") return ["PONG tankm_fw M5.71 rel ble Nov 12 2026 16:04:11"];
    if (line === "HRID") { const identity = __IDENTITY__; return [identity || "ERR unknown command"]; }
    if (word === "BPM") {
      if (a.length) pedal.bpm = +a[0];
      return [`BPM ${Math.floor(pedal.bpm / 10)}.${pedal.bpm % 10}`];
    }
    if (word === "TUNER") {
      a.forEach((v, i) => { pedal.tuner[i] = +v; });
      return [`TUNER ${pedal.tuner[0]} mute=${pedal.tuner[1]} ref=${pedal.tuner[2]}`];
    }
    if (line === "AMP" || word === "AMP") { if (a.length) pedal.amp = +a[0]; return [`AMP ${pedal.amp}`]; }
    if (word === "AMPX") { if (a.length) pedal.ampx = +a[0]; return [`AMPX ${pedal.ampx ?? 1} 0`]; }
    if (line === "AMPK") return ampKnobs();
    if (line === "AMPEQ info") return ["AMPEQ info volume=-2400..1200 bass=-1200..1200@100 mid=-1200..1200@650 treble=-1200..1200@2000 " +
      "presence=-1200..1200@4500 drive=-2400..2400"];
    if (word === "AMPEQ") {
      if (a.length === 2) pedal.ampeq[+a[0]] = +a[1]; else a.forEach((v, i) => { pedal.ampeq[i] = +v; });
      const [volume, bass, mid, treble, presence, drive] = pedal.ampeq;
      return [`AMPEQ volume=${volume} bass=${bass} mid=${mid} treble=${treble} presence=${presence} drive=${drive}`];
    }
    if (line === "TUNE" && pedal.tuner[0] && pedal.full) return ["TUNE - n=0 level=-1440 ons=0 nomem"];
    if (line === "HRST" && __IDENTITY__) return [`HRST wheel=512 level=60 volume=15344 battery=${pedal.battery ?? 53} raw=600`];
    if (line === "TUNE") return pedal.tuner[0] ? ["TUNE A4 hz=440.00 cents=+0.0 conf=98 n=5 level=-200 ons=1"] : ["TUNE off"];
    if (["FSA", "FSMODE", "FSPRESS", "FSLED", "LEDCFG", "FSDO", "GSAVE"].includes(word)) return panelAnswer(word, a);
    if (["GEQ", "HPF", "LIM", "SPILL", "GLIDE", "SPUR", "CALIB"].includes(word)) {
      if (pedal.wrong && a.length) return [pedal.wrong];
      const lines = globalAnswer(pedal.globals, pedal.live(), word, a); if (lines[0].startsWith("ERR")) pedal.refused_globals++; return lines;
    }
    if (word === "FXOS") { const at = find(+a[0]), i = at && types[at[2].type].os; if (!at || i === undefined) return ["ERR FXOS bad argument"];
      at[2].p[i] = +a[1]; pedal.changes++; return [`FXOS ok ${a[0]} ${at[2].type} os=${a[1]}`]; }
    if (word === "MIDI") return midiAnswer(a);
    if (word === "RAMP") { if (/^=[0-9a-f]{36}$/.test(a[0] || "")) pedal.ramps = a[0].slice(1); return [`RAMP ${pedal.ramps} 0`]; }
    if (word === "PAIRS") { if (/^=[0-9a-f]{24}$/.test(a[0] || "")) pedal.pairs = a[0].slice(1); return [`PAIRS ${pedal.pairs}`]; }
    if (word === "GTR") {
      const x = a[0] || "";
      if (a.length === 1 && /^=01(?:ff|0[0-3])(?:[0-9a-f]{2}){64}$/.test(x)) pedal.gtr = x.slice(1);
      else if (a.length === 1 && /^(?:-1|[0-3])$/.test(x)) pedal.gtr = "01" + ((+x + 256) % 256).toString(16).padStart(2, "0") + pedal.gtr.slice(4);
      const k = parseInt(pedal.gtr.slice(2, 4), 16);
      return [`GTR ${k > 127 ? k - 256 : k} ${pedal.gtr}`];
    }
    if (word === "TILES") { if (/^=(?:[0-9a-f]{2}){0,64}$/.test(a[0] || "") && a.length === 1) pedal.tiles = a[0].slice(1); return [`TILES ${pedal.tiles || "none"}`]; }
    if (word === "MAP") return mapAnswer(a);
    if (word === "PREC") return recordAnswer(a);
    if (word === "STW") { if (a.length) pedal.stereo = +a[0]; return [`STW w=${pedal.stereo} cur=${pedal.stereo} live=0 cpu=0/21391 deg=0`]; }
    if (word === "SNAPNAME" && a.length) { pedal.names[+a[0]] = a.slice(1).join(" "); if (pedal.current >= 0 && pedal.store[pedal.current]) pedal.store[pedal.current].names = pedal.names.slice(); return [`SNAPNAME ok ${a[0]} '${pedal.names[+a[0]]}' preset=${pedal.current}`]; }
    if (word === "SNAPNAME") return [...pedal.names.map((x, k) => `SNAPNAME ${k} '${x}'`), "SNAPNAME end"];
    if (word === "SNAPDEL") { const s = pedal.scenes.split(""); s[+a[0]] = "0"; pedal.scenes = s.join(""); return [`SNAPDEL ok ${a[0]} preset=${pedal.current}`]; }
    if (line === "PNAME") return ["ERR PNAME 0..31 <name>"];
    if (word === "PNAME") { pedal.presets[a[0]] = a.slice(1).join(" "); return [`PNAME ok ${a[0]} '${pedal.presets[a[0]]}'`]; }
    if (word === "PDEL") { delete pedal.presets[a[0]]; delete pedal.store[a[0]]; return [`PDEL ok ${a[0]}`]; }
    if (word === "PCOLOR") return [`PCOLOR ${a[0] || "none"} preset=${pedal.current}`];
    if (["FXA", "FXR", "FXC", "FXP", "FXE", "FXM", "FXL", "FXS", "FXMIX", "FXXO", "PNEW"].includes(word) && (a.length || ["FXS", "FXMIX", "FXXO", "PNEW"].includes(word)))
      return chainAnswer(word, a);
    if (line === "PLIST") return [...Object.entries(pedal.presets).map(([n, name]) => { const s = pedal.store[n], fx =
        ["P", "Q"].flatMap(b => s.chain[b].map(x => b.toLowerCase() + types[x.type].id + ["", "a", "b"][x.lane || 0])).join(",");
      return `PRE ${n} ${s.chain.P.length + s.chain.Q.length} ${s.c_slot ?? -1} ${s.i_slot ?? -1} '${name}' t=${fx || "-"} s=${parseInt(s.scenes.split("").reverse().join(""), 2)}${s.ampx === 0 ? " amp=0" : ""}`; }),
                                  `PLIST end current=${pedal.current}`];
    if (word === "PSAVE") {
      pedal.presets[a[0]] = a.slice(1).join(" "); pedal.current = +a[0]; pedal.store[a[0]] = pedal.keep();
      return [`PSAVE ok ${a[0]} '${pedal.presets[a[0]]}' ${pedal.chain.P.length + pedal.chain.Q.length} blocks capture=${pedal.cap_slot} ir=-1`];
    }
    if (word === "PLOAD") {
      if (!pedal.store[a[0]]) return ["ERR PLOAD empty"];
      pedal.load(+a[0]); pedal.changes++;
      return [`PLOAD ok ${a[0]} '${pedal.presets[a[0]]}' missing=${pedal.misses === +a[0] ? 1 : 0} capture=-1 ir=-1 ms=0`];
    }
    if (/^SNAP \d$/.test(line)) { if (pedal.scenes[+a[0]] !== "1") return ["ERR SNAP empty"]; pedal.sceneCapture(+a[0]); pedal.scene = +a[0]; pedal.at = +a[0];
      if (pedal.outs[a[0]] !== undefined) pedal.gain = [pedal.gain[0], pedal.outs[a[0]]]; return [`SNAP ok ${a[0]} missing=0 ms=0`]; }
    if (["HRLV", "REC", "RECD", "INJBEGIN", "INJB"].includes(word)) return levelAnswer(word, a);
    if (line === "SNAPS") return [`SNAPS ${pedal.scenes} current=${pedal.scene}`];
    if (word === "SNAPCAP" && (pedal.noSnapcap || !__IDENTITY__)) return ["ERR unknown command"];
    if (word === "SNAPCAP") {
      if (a.length) { const k = +a[0], v = +a[1]; if (a.length !== 2 || !(k >= 0 && k < 8) || !(v >= -1 && v < 15) || pedal.scenes[k] !== "1") return ["ERR SNAPCAP"];
        pedal.snapcap[k] = v; if (pedal.scene === k) pedal.sceneCapture(k); }
      return [`SNAPCAP ${pedal.snapcap.join(" ")} preset=${pedal.alone() ? pedal.capOwn : pedal.cap_slot}`];
    }
    if (word === "SNAPSAVE" && pedal.noRoom) return ["ERR SNAPSAVE no room for these scenes: take a block or a scene away"];
    if (word === "SNAPSAVE") {
      const s = pedal.scenes.split(""); s[+a[0]] = "1"; pedal.scenes = s.join(""); pedal.snapcap[+a[0]] = pedal.alone() - 1; pedal.scene = +a[0];
      if (pedal.current >= 0) pedal.store[pedal.current] = pedal.keep();
      return [`SNAPSAVE ok ${a[0]} preset=${pedal.current}`];
    }
    if (word === "GAIN") { if (a.length) pedal.gain = a.map(Number); return [`GAIN in=${pedal.gain[0]} out=${pedal.gain[1]} dB`]; }
    if (word === "HRSET" && __IDENTITY__) {
      const s = pedal.hrset, m = /^(press|lpf)=(0|[1-9]\d*)$/.exec(a.length === 1 ? a[0] : "");
      if (m && m[1] === "press" && +m[2] <= 1) s.press = +m[2];
      else if (m && m[1] === "lpf" && (+m[2] === 0 || +m[2] >= 3000 && +m[2] <= 12000 && +m[2] % 500 === 0)) s.lpf = +m[2];
      else if (a.length === 1 && a[0] === "peak") return ["HRSET peak=" + pedal.inputPeak.join(",")];
      else if (a.length === 1 && /^trim=(0|-?[1-9]\d?)$/.test(a[0])) {
        const db = +a[0].slice(5);
        if (db >= -30 && db <= 12) s.trim = db;
      }
      return ["HRSET press=" + s.press + " lpf=" + s.lpf + " trim=" + s.trim];
    }
    if (word === "HRFEAT" && __IDENTITY__) {
      const f = pedal.features;
      // The restart: the answer, and the wishes in force when the pedal is back (the check takes the port away and brings it back).
      if (line === "HRFEAT go") { f.now = f.want; return ["HRFEAT go"]; }
      if (/^HRFEAT [0-9]$/.test(line) && !(+a[0] & ~f.can)) f.want = +a[0];
      else if (line !== "HRFEAT") return [`ERR HRFEAT <bits within ${f.can}> | go`];
      return [`HRFEAT want=${f.want} now=${f.now} can=${f.can} kept=0`];
    }
    if (line === "BTAUDIO" && __IDENTITY__) return [`BTAUDIO phase=3 err=0 scan=0 name='HyperRig' playing=${pedal.music ? 1 : 0} pkt=0 samples=0 vm=0`];
    if ((word === "CLKSTATE" || word === "CLKTEST") && __IDENTITY__) {
      const c = pedal.clock;
      if (line === "CLKSTATE") return [c.line()];
      if (line === "CLKSTATE RESET") { c.mhz = 360; c.steps = ["ok", "untested", "untested", "untested"]; return [c.line()]; }
      // The test: the answer, and what the pedal says when it is back (the check takes the port away and brings it back).
      if (/^CLKTEST (?:[1-9]|[1-5]\d|60)$/.test(line)) { c.mhz = c.test[0]; c.steps = ["ok", ...c.test.slice(1)];
        return ["CLKTEST started (the USB port goes away during the test and comes back at the end)"]; }
      return [word === "CLKTEST" ? "ERR CLKTEST" : "ERR CLKSTATE bad argument (BAD|RESET|RETRY|CRASH)"];
    }
    if (["CLIST", "LDBEGIN", "LDB", "LDEND", "CSAVE", "CLOAD", "CDEL", "CREAD", "CTRIM", "AUDIO"].includes(word)) return captureAnswer(word, a);
    if (["ILIST", "IRBEGIN", "IRB", "IREND", "ISAVE", "ILOAD", "IDEL", "IREAD", "FXIR"].includes(word)) return irAnswer(word, a);
    if (line === "LVL") return [`LVL in=-240 out=-253 ci=0 co=0 fx=${pedal.shown !== "0/22718" ? pedal.shown : pedal.ticks + pedal.globals.geq.reduce((x, v, b) => x + (v ? b ? 580 : 635 : 0), 0) + (pedal.hrset.lpf ? 760 : 0) + "/22718"} mem=0 sk=${pedal.sk || 0} m=${pedal.engine ?? 2} g=${pedal.gain.join("/")} b=${pedal.bpm} s=${pedal.scene} a=${pedal.amp} ` +
      `e=131732/154950 am=118688 c=${pedal.changes} p=${pedal.current} tu=${pedal.tuner[0]} lim=0 ce=0 und=${pedal.und || 0} ovl=0 cin=-241 ctg=-180 fm=${["factory", "scenes", "custom"].indexOf(pedal.layout)},${pedal.mode === "live" ? 1 : 0},${pedal.bank},${pedal.bypass || 0} stuck=0 bat=-1,0,1`];
    if (recorded[line]) return recorded[line];
    return ["ERR unknown command"];
  }
  class SerialPort extends EventTarget {
    getInfo() { return {usbVendorId: __VENDOR__, usbProductId: 0x5155}; }
    async open() {
      pedal.opened++;
      let push; const decoder = new TextDecoder(), encoder = new TextEncoder(); let partial = "";
      pedal.tell = line => push.enqueue(encoder.encode(line + "\n"));          // what the pedal says by itself
      this.readable = new ReadableStream({start: c => { push = c; }});
      pedal.unplug = () => { try { push.error(new Error("The device has been lost.")); } catch (e) {} };
      this.writable = new WritableStream({write: chunk => {
        partial += decoder.decode(chunk);
        for (let i; (i = partial.search(/[\r\n]/)) >= 0; partial = partial.slice(i + 1)) {
          const line = partial.slice(0, i).trim(); if (!line) continue;
          pedal.sent.push(line);
          setTimeout(() => { try { const said = answer(line); if (!(pedal.silent && pedal.silent.test(line))) push.enqueue(encoder.encode(said.join("\n") + "\n")); } catch (e) {} }, 5);
        }
      }});
    }
    async close() {} async forget() {} async setSignals() {} async getSignals() { return {}; }
  }
  globalThis.SerialPort = SerialPort;
  const port = new SerialPort(), serial = new EventTarget();
  serial.requestPort = async o => { pedal.asked = o; return port; }; serial.getPorts = async () => [];
  Object.defineProperty(navigator, "serial", {configurable: true, value: serial});
  for (const name of ["usb", "hid", "bluetooth"])
    Object.defineProperty(navigator, name, {configurable: true, value: undefined});
  globalThis.__pedal = pedal;
  // With where it came from: an error seen once under load is found by its stack.
  const told = (x, plain) => x && x.stack ? String(x.stack) : plain;
  globalThis.__errors = []; addEventListener("error", e => __errors.push(told(e.error, String(e.message))));
  addEventListener("unhandledrejection", e => __errors.push(told(e.reason, String(e.reason))));
  // A file of the page that did not load (a script, a style, a picture): its error does not bubble, so it is caught on the way down.
  globalThis.__notLoaded = []; addEventListener("error", e => { const t = e.target;
    if (t instanceof Element) __notLoaded.push(String(t.src || t.href || t.tagName)); }, true);
  window.open = () => null;
})();
'''


def recorded():
    """{query: lines} of the recorded v4 answers."""
    return json.loads(RECORDED.read_bytes())


# What a product build lists and MINI v4 does not: the lines the firmware sends for the acoustic block (tools/check_mini_effect_block.py) and for the
# harmonizer (tools/check_mini_harmonizer.py).
ACOUSTIC = ['FXT 6 acoustic cost=12500 cat=other mem=8896', 'FXT  0 strings 0..1 (0)', 'FXT  1 body_pct 0..100 (70)', 'FXT  2 top_db -12..12 (0)', 'FXT  3 decay_pct 0..100 (60)',
            'FXT  4 air_pct 0..100 (25)', 'FXT  5 doubles_pct 0..100 (60)', 'FXT  6 nivel_db -12..12 (0)']
HARMONIZER = ['FXT 24 harmonizer cost=11000 cat=mod mem=12632', 'FXT  0 key 0..11 (0)', 'FXT  1 scale 0..10 (0)', 'FXT  2 voice1 -7..7 (2)', 'FXT  3 voice2 -7..7 (0)',
              'FXT  4 balance_pct 0..100 (50)', 'FXT  5 mezcla_pct 0..100 (50)', 'FXT  6 nivel_db -12..12 (0)']


# The lines for the effects from the id 40 on (tools/check_mini_effects.py has them from the firmware), and how the page has to show each: its name, its group, its knobs.
CAB_CUTS = ['FXT  4 lowcut_hz 0..800 (0)', 'FXT  5 hicut_hz 0..18000 (0)']
# The level of the chorus, the flanger, the phaser and the tremolo (mini/product/modlevel.c), as tools/check_mini_modlevel.py has it from the firmware.
MOD_LEVELS = [('FXT 12 ', 'FXT  6 nivel_db -12..12 (0)'), ('FXT 13 ', 'FXT  6 nivel_db -12..12 (0)'), ('FXT 14 ', 'FXT  5 nivel_db -12..12 (0)'),
              ('FXT 15 ', 'FXT  5 nivel_db -12..12 (0)')]
OWN_EFFECTS = {'octaver': (40, 8000, 'drive', 772, 'Octaver', 'Pitch', ['Octave -1', 'Octave -2', 'Octave +1', 'Fuzz', 'Tone', 'Clean', 'Level']),
               'swell': (41, 4000, 'dynamics', 1364, 'Swell', 'Dynamics', ['Attack', 'Sensitivity', 'Depth', 'Level']),
               'reverse': (42, 6500, 'delay', 33384, 'Reverse Delay', 'Delay', ['Time', 'Feedback', 'Mix', 'Damping', 'Level']),
               'ensemble': (43, 6000, 'mod', 4580, 'Ensemble', 'Modulation', ['Rate', 'Depth', 'Tone', 'Mix', 'Level']),
               'vintage': (44, 7200, 'delay', 33384, 'Vintage Delay', 'Delay', ['Time', 'Feedback', 'Mix', 'Damping', 'Depth', 'Level'])}
OWN_LINES = [line for name, (ident, cost, group, memory, *_) in OWN_EFFECTS.items()
             for line in [f'FXT {ident} {name} cost={cost} cat={group} mem={memory}'] + [f'FXT  {k} {n} {a}..{b} ({d})' for k, (a, b, d, n) in enumerate(effects_reference.EFFECTS[name].ROWS)]]


def answers(identity):
    """The recorded answers, with what a product build has more."""
    out = recorded()
    if identity:
        for before, lines in (('FXT 7 ', ACOUSTIC), ('FXT 25 ', HARMONIZER)):
            i = next(k for k, line in enumerate(out['FXT']) if line.startswith(before))
            out['FXT'] = out['FXT'][:i] + lines + out['FXT'][i:]
        i = out['FXT'].index('FXT  3 largo_ms 0..85 (21)') + 1
        out['FXT'][i:i] = CAB_CUTS
        for after, line in MOD_LEVELS:              # behind the last row of each: before the next effect's line
            out['FXT'].insert(next(k for k, x in enumerate(out['FXT']) if x.startswith(after)), line)
        out['FXT'] = out['FXT'][:-1] + OWN_LINES + out['FXT'][-1:]
    return out


def pedal_source(identity):
    """The simulated pedal, with the answers and the USB numbers of the build it stands for."""
    return PEDAL.replace('__GLOBALS__', simulated_globals.GLOBALS).replace('__RECORDED__', json.dumps(answers(identity))).replace('__IDENTITY__', json.dumps(identity)).replace('__VENDOR__', '0x4c4a' if identity else '0x3654').replace('__SCENES__', '8' if identity else '4')


def cab_cuts(page, output):
    """The cab's two cuts: their names, off at 0, what they say, and what is sent."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    sent = lambda: cdp.evaluate('__pedal.sent')
    said = cdp.evaluate('[["lowcut_hz", 0], ["lowcut_hz", 120], ["hicut_hz", 0], ["hicut_hz", 12000], ["hicut_hz", 18000]].map(([n, v]) => plabel(n).lab + ": " + fmtVal(v, plabel(n).unit))')
    require(said == ['Low cut: Off', 'Low cut: 120 Hz', 'High cut: Off', 'High cut: 8.0 kHz', 'High cut: 2.0 kHz'], f'the cuts of the cab: {said}')
    n = len(sent())
    cdp.evaluate('void addFx("ir")')
    page.wait('/Low cut/i.test(document.getElementById("edKnobs")?.innerText || "") && ' + quiet, 'the knobs of the cab', 20)
    knobs = cdp.evaluate('document.getElementById("edKnobs").innerText.replace(/\\s+/g, " ")')
    require(re.search(r'low cut', knobs, re.I) and re.search(r'high cut', knobs, re.I) and len(re.findall(r'\bOff\b', knobs, re.I)) >= 2, f'the knobs of the cab: {knobs}')
    cdp.screenshot(output / 'cab-cuts.png')
    ident = next(c for c in cdp.evaluate('__pedal.chain.P.concat(__pedal.chain.Q).map(x => x.type + " " + x.id)') if c.startswith('ir ')).split()[1]
    require(any(c.startswith('FXA ') and c.endswith(' ir') for c in sent()[n:]), f'what was sent: {sent()[n:]}')
    cdp.evaluate(f'void Pedal.cmd("FXR {ident}", "FXR").then(() => syncGen && loadChain())')
    page.wait(quiet, 'the cab taken away', 20)
    return {'said': said, 'knobs': knobs}


def mod_levels(page, output):
    """The level of the chorus, the flanger, the phaser and the tremolo: a knob of each, 0 dB at first, its tip, what a turn sends and what the rules refuse."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    out = {}
    for name, row in (('chorus', 6), ('flanger', 6), ('phaser', 5), ('tremolo', 5)):
        cdp.evaluate(f'void addFx("{name}")')
        page.wait(f'__pedal.chain.P.concat(__pedal.chain.Q).some(x => x.type === "{name}") && /Level/i.test(document.getElementById("edKnobs")?.innerText || "") && ' + quiet,
                  f'the knobs of the {name}', 20)
        ident = cdp.evaluate(f'__pedal.chain.P.concat(__pedal.chain.Q).find(x => x.type === "{name}").id')
        value = lambda: cdp.evaluate(f'__pedal.chain.P.concat(__pedal.chain.Q).find(x => x.type === "{name}").p[{row}]')  # noqa: E731
        seen = {'rows': cdp.evaluate(f'S.types.{name}.params.map(p => p.name)'), 'first': value(), 'label': cdp.evaluate('plabel("nivel_db").lab + " " + fmtVal(-3, plabel("nivel_db").unit)'),
                'tip': cdp.evaluate(f'KNOB_TIP["{name}.nivel_db"]'), 'room': cdp.evaluate(f'fxpRes("{name}", "nivel_db")')}
        cdp.evaluate(f'window.__lv = null; void Pedal.cmd("FXP {ident} {row} 6", "FXP").then(() => {{ window.__lv = true; }}, () => {{ window.__lv = false; }})')
        page.wait('window.__lv !== null && ' + quiet, f'the level of the {name} sent', 20)
        seen['set'] = [cdp.evaluate('window.__lv'), value()]
        # the rules answer a number beyond the knob's end themselves, with a line that begins with ERR, and the pedal never hears it
        said = cdp.evaluate(f'Pedal.cmd("FXP {ident} {row} 13", "FXP").then(r => r.join(" "), e => "refused: " + e.message)')
        page.wait(quiet, f'a level of the {name} beyond its end', 20)
        seen['beyond'] = [said, value()]
        out[name] = seen
        require(seen['rows'][row] == 'nivel_db' and len(seen['rows']) == row + 1 and not seen['first'] and seen['label'].startswith('Level') and 'dB' in seen['label']
                and 'as loud as it has always been' in (seen['tip'] or '') and seen['room'] == 'cpu' and seen['set'] == [True, 6] and str(seen['beyond'][0]).startswith(('ERR', 'refused')) and seen['beyond'][1] == 6,
                f'the level of the {name}: {seen}')
        if name == 'chorus':
            cdp.screenshot(output / 'mod-level.png')
        cdp.evaluate(f'void Pedal.cmd("FXR {ident}", "FXR").then(() => syncGen && loadChain())')
        page.wait(f'!__pedal.chain.P.concat(__pedal.chain.Q).some(x => x.type === "{name}") && ' + quiet, f'the {name} taken away', 20)
    return out


def battery(page, output):
    """The gauge of the battery: what the pedal says, red when there is little, hidden when it says nothing."""
    cdp, out = page.cdp, {}
    look = ('(() => { const e = document.getElementById("batt"); return {hidden: e.hidden, text: document.getElementById("battTxt").textContent, low: e.classList.contains("low"), '
            'usb: e.classList.contains("usb"), on: e.querySelectorAll(".seg.on").length, title: e.title}; })()')
    for said, wait in ((53, '!document.getElementById("batt").hidden && document.getElementById("battTxt").textContent === "53 %"'),
                       (8, 'document.getElementById("battTxt").textContent === "8 %"'), (-1, 'document.getElementById("batt").hidden'),
                       (100, '!document.getElementById("batt").hidden && document.getElementById("battTxt").textContent === "100 %"')):
        cdp.evaluate(f'__pedal.battery = {said}; hrBatteryNext = 0')
        page.wait(wait, f'the battery at {said}', 20)
        out[said] = cdp.evaluate(look)
        if said == 53:
            cdp.screenshot(output / 'battery.png')
    require([(out[k]['low'], out[k]['usb'], out[k]['on']) for k in (53, 8, 100)] == [(False, False, 2), (True, False, 0), (False, False, 4)], f'the gauge: {out}')
    require(out[53]['title'] == 'Battery: 53 %, as the pedal reads it', f'the gauge: {out}')
    return out


def overload(page, quiet, output):
    """The pedal switched a block off because it had no time for it: the message says which one, and switches it on again; for a lower oversampling there is
    nothing to press."""
    cdp, out = page.cdp, {}
    sent = lambda n: cdp.evaluate('__pedal.sent')[n:]
    cdp.evaluate('void addFx("plate")')
    page.wait('S.chain.P.concat(S.chain.Q).some(x => x.type === "plate" && x.on) && ' + quiet, 'a plate', 20)
    ident = cdp.evaluate('S.chain.P.concat(S.chain.Q).find(x => x.type === "plate").id')
    cdp.evaluate(f'__pedal.chain.P.concat(__pedal.chain.Q).find(x => x.id === {ident}).on = 0; void loadChain()')
    page.wait(f'!findInst({ident}).inst.on && ' + quiet, 'the plate that is off', 20)
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); S.ovlN = 4; noteOvl("LVL x ovl=5 ovx=' + str(ident) + ',plate,off,0")')
    page.wait(TOASTS + '.some(e => /Turn it on/.test(e.innerText))', 'the way back', 10)
    out['says'] = cdp.evaluate(TOASTS + '.map(e => e.innerText.replace(/\\s+/g, " ")).join(" | ")')
    require('overload' in out['says'].lower() and 'plate' in out['says'].lower(), f"the overload: {out['says']}")
    require('music' not in out['says'].lower(), f"music that does not play: {out['says']}")
    cdp.screenshot(output / 'overload.png')
    page.wait(quiet, 'a quiet page', 20)
    n = len(sent(0))
    cdp.evaluate(TOASTS + '.flatMap(e => [...e.querySelectorAll("button")]).find(b => /Turn it on/.test(b.innerText)).click()')
    page.wait(f'findInst({ident}).inst.on && ' + quiet, 'the plate that is on again', 20)
    require(f'FXE {ident} 1' in sent(n), f'what switched it on: {sent(n)}')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); S.ovlN = 5; noteOvl("LVL x ovl=6 ovx=' + str(ident) + ',plate,os,1")')
    page.wait(TOASTS + '.some(e => /lowered|quality/i.test(e.innerText))', 'the message of a lower oversampling', 10)
    require(not cdp.evaluate(TOASTS + '.some(e => /Turn it on/.test(e.innerText))'), 'a way back that there is not')
    # While music plays over Bluetooth the message says so: the editor asks the pedal (BTAUDIO) each time.
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.music = 1; S.ovlN = 6; noteOvl("LVL x ovl=7 ovx=' + str(ident) + ',plate,os,0")')
    page.wait(TOASTS + '.some(e => /oversampling turned off/i.test(e.innerText))', 'the message of an overload while music plays', 10)
    out['with_music'] = cdp.evaluate(TOASTS + '.map(e => e.innerText.replace(/[ ]+/g, " ")).join(" | ")')
    require('Music is playing over Bluetooth' in out['with_music'] and 'BTAUDIO' in cdp.evaluate('__pedal.sent'), f"the overload while music plays: {out['with_music']}")
    cdp.evaluate('__pedal.music = 0')
    page.wait(quiet, 'a quiet page', 20)
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate(f'void Pedal.cmd("FXR {ident}", "FXR").then(() => loadChain())')
    page.wait(f'!findInst({ident}) && ' + quiet, 'the plate taken away', 20)
    return out


def replugged(page, quiet, output):
    """A pedal that comes and goes twice: the port that is there is opened, not the one of the first time; where the system names none, the one it came with."""
    cdp = page.cdp
    page.wait(quiet, 'a quiet page', 20)
    cdp.evaluate("""window.__tried = null; void (async () => {
      const was = [connect, Pedal.disconnect, navigator.serial.getPorts, S.connected, Pedal.tr.known], of = name => Object.assign(Object.create(SerialPort.prototype), { name, getInfo: () => ({ usbVendorId: 0x4c4a, usbProductId: 0x5155 }) }), out = [];
      try {
        for (const there of [[of("new")], []]) {
          let got = null;
          connect = async p => { got = p && p.name; S.connected = true; }; Pedal.disconnect = async () => {}; navigator.serial.getPorts = async () => there;
          S.connected = false; autoRe = { t: Date.now(), timer: null };
          portBack(of("old"));
          for (let k = 0; k < 120 && !got; k++) await new Promise(r => setTimeout(r, 50));
          out.push(got);
        }
      } catch (e) { out.push(String(e)); }
      [connect, Pedal.disconnect, navigator.serial.getPorts, S.connected] = was; autoRe = null;
      window.__tried = out;
    })()""")
    page.wait('window.__tried !== null', 'both ports tried', 25)
    tried = cdp.evaluate('__tried')
    require(tried == ['new', 'old'], f'the port that is opened: {tried}')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    return {'opened': tried}


def scene_cabs(page, quiet, output):
    """A scene can have another cab than the block has otherwise. In a preset file, and back: what each scene has, what the file must bring, and the commands."""
    cdp = page.cdp
    made = json.loads(cdp.evaluate("""(() => {
      const ir = v => ({ id: 3, type: "ir", on: true, lane: 0, p: [100, 0, v, 85, 0, 0, 0, 0] }), chain = v => ({ P: [], Q: [ir(v)] });
      const scene = v => ({ chain: chain(v), gain: [0, 3], amp: { on: true, present: 1 }, aeq: null });
      const irs = { cur: 0, full: true, list: [{ slot: 0, name: "Shared cab", bytes: 2000 }, { slot: 1, name: "Own cab", bytes: 2200 }, { slot: 4, name: "Third cab", bytes: 2400 }] };
      const st = { live: { chain: chain(2), mix: { P: [], Q: [] }, xo: { P: [], Q: [] }, xeq: { P: [], Q: [] }, amp: { present: 0, on: true }, gain: [0, 3], aeq: null }, caps: { cur: -1, list: [], full: true }, irs,
        scenes: [scene(0), scene(2), scene(5), null, null, null, null, null], names: Array(8).fill(""), active: 1, bpm10: 1200, color: null, stereo: false };
      const pre = pioPresetOut(st, S.types, { name: "Cabs", att: {} }), doc = JSON.parse(JSON.stringify(pioDoc("preset", [pre], {}))), read = pioParse(JSON.stringify(doc));
      const ctx = pioCtxOf({ cur: -1, list: [], full: true }, irs), plan = pioPlan(read.presets[0], ctx), less = pioPlan(read.presets[0], pioCtxOf({ cur: -1, list: [], full: true }, { ...irs, list: irs.list.slice(0, 2) }));
      const key = Object.keys(pre.sound.scenes[0].blocks)[0], safe = HyperRigPresetFile.clean(JSON.stringify(doc));
      const old = JSON.parse(JSON.stringify(doc));
      for (const s of old.presets[0].sound.scenes) for (const b of Object.values(s.blocks)) delete b.ir;
      const lines = p => p.cmds.map(c => c.line).filter(l => /^(FXIR|SNAPSAVE|ILOAD)/.test(l));
      return JSON.stringify({ block: pre.sound.chain.find(b => b.type === "ir").ir.name, scenes: pre.sound.scenes.map(s => "ir" in s.blocks[key] ? s.blocks[key].ir && s.blocks[key].ir.name : "-"), used: pioUsed(st, S.types).irs,
        needs: pre.compat.needs.irs.map(x => x.name), lines: lines(plan), warn: plan.warn.length, less: [lines(less), less.warn.map(w => w.name || "")], old: lines(pioPlan(pioParse(JSON.stringify(old)).presets[0], ctx)), safe: JSON.stringify(safe).split("Third cab").length });
    })()"""))
    require(made['block'] == 'Own cab' and made['scenes'] == [None, '-', 'Third cab'], f'the cabs of the scenes in a file: {made}')
    require(made['used'] == [0, 1, 4] and sorted(made['needs']) == ['Own cab', 'Shared cab', 'Third cab'] and made['safe'] > 1, f'what the file must bring: {made}')
    require(made['lines'] == ['ILOAD 0', 'FXIR {0} 1', 'FXIR {0} -1', 'SNAPSAVE 0', 'FXIR {0} 4', 'SNAPSAVE 2', 'FXIR {0} 1', 'SNAPSAVE 1'] and made['warn'] == 0, f"and back: {made['lines']}, {made['warn']}")
    require('FXIR {0} 4' not in made['less'][0] and 'FXIR {0} -1' in made['less'][0] and 'Third cab' in made['less'][1], f"a cab that is not there: {made['less']}")
    require(made['old'] == ['ILOAD 0', 'FXIR {0} 1', 'SNAPSAVE 0', 'SNAPSAVE 2', 'SNAPSAVE 1'], f"a file of before: {made['old']}")
    return made


def acoustic(page, output):
    """The acoustic block: offered by its name, added, 6 and 12 strings as two buttons, a knob, its removal."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    sent = lambda: cdp.evaluate('__pedal.sent')
    offered = cdp.evaluate('(() => { const t = S.types.acoustic, k = catKey("acoustic", t.cat); return [CATS.find(c => c.key === k).name, t.params.map(p => p.name).join()]; })()')
    require(offered == ['Acoustic', 'strings,body_pct,top_db,decay_pct,air_pct,doubles_pct,nivel_db'], f'how the block is offered: {offered}')
    n = len(sent())
    cdp.evaluate('void addFx("acoustic")')
    page.wait('[...document.querySelectorAll("#edOs .segsel")].some(e => /strings/i.test(e.innerText))', 'the choice of the strings', 20)
    page.wait(quiet, 'the block added', 20)
    require('FXA Q 99 acoustic' in sent()[n:] or 'FXA P 99 acoustic' in sent()[n:], f'what was sent: {sent()[n:]}')
    choice = '[...document.querySelectorAll("#edOs .segsel")].find(e => /strings/i.test(e.innerText))'
    labels = cdp.evaluate(choice + '.innerText.replace(/\\s+/g, " ").trim().toUpperCase()')
    require(labels == 'STRINGS 6 12', f'the choice of the strings: {labels}')
    cdp.screenshot(output / 'acoustic-6.png')
    n = len(sent())
    cdp.evaluate(choice + '.querySelectorAll("button")[1].click()')
    page.wait(choice + '.querySelectorAll("button")[1].classList.contains("on") && ' + quiet, '12 strings', 20)
    put = [c for c in sent()[n:] if c.startswith('FXP ')]
    require(len(put) == 1 and re.fullmatch(r'FXP [0-9]+ 0 1', put[0]), f'12 strings: {put}')
    cdp.screenshot(output / 'acoustic-12.png')
    knobs = cdp.evaluate('[...document.querySelectorAll("#editor .knob, #editor .kn, #editor [role=slider]")].map(e => (e.closest("[title]") || e).getAttribute("title") || e.getAttribute("aria-label") || "").filter(Boolean)')
    cdp.evaluate(choice + '.querySelectorAll("button")[0].click()')
    page.wait(choice + '.querySelectorAll("button")[0].classList.contains("on") && ' + quiet, '6 strings again', 20)
    n = len(sent())
    ident = put[0].split()[1]
    cdp.evaluate(f'void Pedal.cmd("FXR {ident}", "FXR").then(() => syncGen && loadChain())')
    page.wait(quiet, 'the block taken away', 20)
    return {'offered': offered, 'labels': labels, 'sent': put, 'tips': knobs[:8]}


def harmonizer(page, output):
    """The harmonizer: offered in the group of the pitch, added, its key, scale and intervals chosen by their names, its three knobs, its removal."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    sent = lambda: cdp.evaluate('__pedal.sent')
    offered = cdp.evaluate('(() => { const t = S.types.harmonizer, k = catKey("harmonizer", t.cat); return [CATS.find(c => c.key === k).name, lookOf("harmonizer").name, t.params.map(p => p.name).join()]; })()')
    require(offered == ['Pitch', 'Harmonizer', 'key,scale,voice1,voice2,balance_pct,mezcla_pct,nivel_db'], f'how the block is offered: {offered}')
    n = len(sent())
    cdp.evaluate('void addFx("harmonizer")')
    page.wait('document.querySelectorAll("#edOs .hrlist").length === 4', 'the choices of the harmonizer', 20)
    page.wait(quiet, 'the block added', 20)
    require('FXA Q 99 harmonizer' in sent()[n:] or 'FXA P 99 harmonizer' in sent()[n:], f'what was sent: {sent()[n:]}')
    lists = cdp.evaluate('[...document.querySelectorAll("#edOs .hrlist")].map(e => { const s = e.querySelector("select"), r = s.getBoundingClientRect(); return [e.querySelector(".lbl").textContent, s.options.length, '
                         's.selectedOptions[0].textContent, Math.round(r.height) >= 40 && r.width > 80]; })')
    require(lists == [['Key', 12, 'C', True], ['Scale', 11, 'Major', True], ['Voice 1', 15, '3rd above', True], ['Voice 2', 15, 'Off', True]], f'the choices: {lists}')
    cdp.screenshot(output / 'harmonizer.png')
    put = []
    for k, name, wanted in ((0, 'A', '0 9'), (1, 'Harmonic minor', '1 7'), (2, '6th above', '2 5'), (3, '4th below', '3 -3'), (3, 'Off', '3 0'), (3, 'Octave below', '3 -7')):
        n = len(sent())
        cdp.evaluate(f'(() => {{ const s = document.querySelectorAll("#edOs .hrlist select")[{k}]; s.value = [...s.options].find(o => o.textContent === "{name}").value; s.dispatchEvent(new Event("change")); }})()')
        page.wait(quiet + f' && !document.querySelectorAll("#edOs .hrlist select")[{k}].disabled', name, 20)
        new = [c for c in sent()[n:] if c.startswith('FXP ')]
        require(len(new) == 1 and re.fullmatch(r'FXP [0-9]+ ' + re.escape(wanted), new[0]), f'{name}: {new}')
        require(cdp.evaluate(f'document.querySelectorAll("#edOs .hrlist select")[{k}].selectedOptions[0].textContent') == name, f'{name} is not shown')
        put.append(new[0])
    words = cdp.evaluate('[fmtVal(9, "hrkey"), fmtVal(7, "hrscale"), fmtVal(-7, "hrvoice"), fmtVal(0, "hrvoice"), plabel("voice2").lab]')
    require(words == ['A', 'Harmonic minor', 'Octave below', 'Off', 'Voice 2'], f'the values in words: {words}')
    knobs = cdp.evaluate('[...document.querySelectorAll("#edKnobs > *")].map(e => e.innerText.replace(/\\s+/g, " ").trim().toUpperCase())')
    require(len(knobs) == 3 and all(a in b for a, b in zip(('BALANCE', 'MIX', 'LEVEL'), knobs)), f'the knobs: {knobs}')
    cdp.screenshot(output / 'harmonizer-set.png')
    ident = put[0].split()[1]
    cdp.evaluate(f'void Pedal.cmd("FXR {ident}", "FXR").then(() => syncGen && loadChain())')
    page.wait(quiet, 'the block taken away', 20)
    return {'offered': offered, 'choices': lists, 'sent': put, 'knobs': knobs}


def own_effects(page, output):
    """The effects from the id 40 on: offered in their groups with a picture, added, their knobs with their words, formats and tips, one turned, and taken away."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    sent = lambda: cdp.evaluate('__pedal.sent')
    seen = {}
    for name, (_, _, _, _, title, group, knobs) in OWN_EFFECTS.items():
        offered = cdp.evaluate(f'(() => {{ const t = S.types.{name}, k = catKey("{name}", t.cat), l = LOOK.{name}; return [CATS.find(c => c.key === k).name, l.name, /^<path /.test(l.ico), /^#[0-9a-f]{{6}}$/.test(l.c), '
                               't.params.map(p => plabel(p.name).lab)]; })()')
        require(offered == [group, title, True, True, knobs], f'how {name} is offered: {offered}')
        n = len(sent())
        cdp.evaluate(f'void addFx("{name}")')
        page.wait(f'[...S.chain.P, ...S.chain.Q].some(x => x.type === "{name}") && ' + quiet, f'{name} added', 20)
        require(f'FXA Q 99 {name}' in sent()[n:] or f'FXA P 99 {name}' in sent()[n:], f'what was sent: {sent()[n:]}')
        ident = cdp.evaluate(f'[...S.chain.P, ...S.chain.Q].find(x => x.type === "{name}").id')
        page.wait('document.getElementById("editor").innerText.length > 10', 'the editor of the block', 20)
        words = ' '.join(cdp.evaluate('document.getElementById("editor").innerText').split()).upper()
        require(all(k.upper() in words for k in knobs), f'{name}: the words of its knobs: {words[:400]}')
        faces = cdp.evaluate(f'(() => {{ const it = [...S.chain.P, ...S.chain.Q].find(x => x.type === "{name}"); return pedalValues(it); }})()')
        tips = cdp.evaluate(f'S.types.{name}.params.map(p => KNOB_TIP["{name}." + p.name] || "")')
        require(all(t.startswith(k + ':') for t, k in zip(tips, knobs) if t) and sum(bool(t) for t in tips) >= len(knobs) - 1, f'{name}: its tips: {tips}')
        n = len(sent())
        low, high = cdp.evaluate(f'[S.types.{name}.params[0].min, S.types.{name}.params[0].max]')
        answer = cdp.evaluate(f'Pedal.cmd("FXP {ident} 0 {high}", "FXP").then(r => r.join(" "))')
        require(answer == f'FXP ok {high}' and f'FXP {ident} 0 {high}' in sent()[n:], f'{name}: a knob turned to {high}: {answer}')
        refused = cdp.evaluate(f'Pedal.cmd("FXP {ident} {len(knobs)} 1", "FXP").then(r => r.join(" "))') if len(knobs) < 7 else 'ERR'
        require(refused.startswith('ERR'), f'{name}: a knob that it does not have: {refused}')
        cdp.screenshot(output / f'effect-{name}.png')
        cdp.evaluate(f'void Pedal.cmd("FXR {ident}", "FXR").then(() => syncGen && loadChain())')
        page.wait(quiet + f' && ![...S.chain.P, ...S.chain.Q].some(x => x.type === "{name}")', f'{name} taken away', 20)
        seen[name] = {'offered': offered[:2], 'faces': faces, 'range': [low, high]}
    return seen


# Random changes of a chain, with a capture and without, by the page's own functions and by the rules of the firmware: no section overflows on the way, the
# result is what was asked for, in the order that was asked for, and without a capture the sections meet where they should.
CHANGES_OF_A_CHAIN = r'''((seed, turns, splits) => {
  const was = [S.chain, S.mix, S.xo, S.xeq, S.ampPresent, S.xoOk, hrNew], quietly = hrNoPlace, saidBefore = toast, out = {turns: 0, refused: 0, moved: 0, long: 0, amp: 0, splits: 0, wrong: []};
  hrNoPlace = () => { out.refused++; }; toast = () => {};
  const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 2147483648 * n); };
  const kinds = ["boost", "ts9", "ds1", "chorus", "klon", "muff", "eq"], block = (id, lane) => { const type = kinds[rnd(kinds.length)], t = S.types[type], p = [0, 0, 0, 0, 0, 0, 0];
    for (const q of t.params) p[q.idx] = q.def; return {id, type, on: 1, p, lane: lane || 0, ticks: 0}; };
  const groups = l => { let n = 0, b = 0; for (const x of l) { if (x.lane > 0 && !b) n++; b = x.lane > 0; } return n; };
  const bare = segs => JSON.stringify(segs.filter(s => s.k !== "amp").map(s => s.k === "fx" ? s.id : [s.A, s.B]));
  const count = () => S.chain.P.length + S.chain.Q.length;
  try {
    S.chain = {P: [], Q: []}; S.mix = {P: [], Q: []}; S.xo = {P: [], Q: []}; S.xeq = {P: [], Q: []}; S.ampPresent = 0; let next = 0;
    for (let turn = 0; turn < turns; turn++) {
      const cur = flatCurrent(S.chain), segs = cloneSegs(curSegs()), n = count(), ids = [...S.chain.P, ...S.chain.Q].map(x => x.id), any = ids[rnd(ids.length)];
      const at = () => { const si = rnd(segs.length + 1), g = segs.findIndex(s => s.k === "grp"); return g >= 0 && rnd(3) === 0 ? {t: "lane", si: g, lane: "AB"[rnd(2)], idx: rnd(3)} : {t: "serial", si: segs[si] && segs[si].k === "amp" && !S.ampPresent ? si + 1 : si}; };
      let op = rnd(10), added = null;
      if (n < 4) op = 0;
      if (op < 4) {                                                             // a block is added
        if (n >= 16) continue;
        const loc = splits && rnd(6) === 0 ? {...at(), t: "newgrp"} : at();
        if (loc.t === "newgrp" && loc.lane) continue;
        if (!hrFits(loc)) continue;
        const b = hrBank(curSegs(), loc);
        if (S.chain[b].length >= 10) { if (S.ampPresent) continue; out.wrong.push(["no section", turn]); break; }
        added = block(next++); hrNew = added; cur[b].push({id: added.id, lane: 0});
        if (!placeNode(segs, added.id, loc)) continue;
        const ns0 = hrArrange(segs);
        if (!ns0 || (S.ampPresent && (grpCount(ns0).P > 3 || grpCount(ns0).Q > 3))) { if (!S.ampPresent) { out.wrong.push(["fits, and does not", turn]); break; } hrNew = null; continue; }
        S.chain[b].push(added);
      } else if (op < 7) {                                                      // moved
        const loc = at();
        if (joinsSplits(segs, any, loc) || !moveId(segs, any, loc)) continue;
      } else if (op === 7) {                                                    // into a split, or out of it
        if (!splits) continue;
        if (!setLane(segs, any, ["S", "A", "B"][rnd(3)])) continue;
      } else if (op === 8) {                                                    // taken away
        for (const b of PQ) { S.chain[b] = S.chain[b].filter(x => x.id !== any); cur[b] = cur[b].filter(x => x.id !== any); }
        if (S.ampPresent || !S.chain.P.length) { turn++; continue; }
        segs.splice(0, segs.length, ...cloneSegs(curSegs()));
      } else {                                                                  // the capture is taken out, or put in
        if (S.ampPresent) { S.ampPresent = 0; out.amp++; continue; }
        const loc = {t: "serial", si: 1 + rnd(segs.length)}, k = hrAmpPlace(loc);
        if (k == null) continue;
        const shown = bare(curSegs());
        S.ampPresent = 1; out.amp++;
        segs.splice(0, segs.length, ...cloneSegs(curSegs())); moveId(segs, "amp", hrAmpLoc(k));
        if (bare(segs) !== shown || segs.findIndex(s => s.k === "amp") !== k) { out.wrong.push(["the capture's place", turn]); break; }
      }
      const ns = hrArrange(segs);
      if (!ns) { if (S.ampPresent) out.wrong.push(["no place with a capture", turn]); out.refused++; continue; }
      const tgt = flatten(ns, cur), g = grpCount(ns), want = bare(normalize(segs));
      if (tgt.P.length > 10 || tgt.Q.length > 10 || g.P > 3 || g.Q > 3) { if (S.ampPresent) { out.refused++; continue; } out.wrong.push(["too many", turn, tgt]); break; }
      if (bare(ns) !== want) { out.wrong.push(["another chain", turn, want, bare(ns)]); break; }
      const pedal = {P: cur.P.map(x => ({...x})), Q: cur.Q.map(x => ({...x}))}, cmds = planCommands(cur, tgt);
      let bad = null;
      for (const c of cmds) {                                                   // the firmware, command by command
        const w = c.split(" "), b = PQ.find(x => pedal[x].some(y => y.id === +w[1])), x = pedal[b].find(y => y.id === +w[1]);
        if (w[0] === "FXL") x.lane = +w[2];
        else { if (b !== w[2] && pedal[w[2]].length >= 10) { bad = c; break; } pedal[b].splice(pedal[b].indexOf(x), 1); pedal[w[2]].splice(+w[3], 0, x); }
        if (groups(pedal.P) > 3 || groups(pedal.Q) > 3) { out.splits++; break; }        // a fourth on the way, where a section has three: refused by the firmware, as ever
      }
      if (bad) { out.wrong.push(["refused", turn, bad, cmds]); break; }
      out.moved += cmds.filter(c => c.startsWith("FXM")).length; out.turns++; if (tgt.P.length + tgt.Q.length > 10) out.long++;
      const flat = JSON.stringify(tgt);
      if (groups(pedal.P) <= 3 && groups(pedal.Q) <= 3 && JSON.stringify(pedal) !== flat && cmds.length) { out.wrong.push(["not what was asked", turn, pedal, tgt, cmds]); break; }
      S.chain = applyFlat(S.chain, tgt);
      const all = [...S.chain.P, ...S.chain.Q], least = Math.max(0, all.length - 10);
      if (!S.ampPresent && all.every(x => !x.lane)) {                           // the first place from the start that is allowed, and does not part drives if there is one
        const places = [...Array(all.length + 1).keys()].filter(k => k >= least && k <= 10), good = places.filter(k => !k || k === all.length || !hrTogether(hrDrive(all[k - 1].id), hrDrive(all[k].id)));
        if (S.chain.P.length !== (good.length ? good : places)[0]) { out.wrong.push(["the place", turn, S.chain.P.length, good, places]); break; }
        out.serial = (out.serial || 0) + 1;
      }
    }
  } finally { [S.chain, S.mix, S.xo, S.xeq, S.ampPresent, S.xoOk, hrNew] = was; hrNoPlace = quietly; toast = saidBefore; }
  return out;
})'''


def one_chain(page, output, types):
    """A chain without a capture, up to sixteen blocks: added, moved, split, taken away, saved, loaded, to a file and back; with a capture put in and taken out. The
    simulated pedal refuses what the firmware refuses, and nothing may be refused; the order that is shown is the order that was made."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !Pedal.busy'
    out = {}

    def edit(call, refused=False):
        cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.refusals = []; window.__said = []')
        n = cdp.evaluate('__pedal.sent.length')
        cdp.evaluate(f'window.__ended = false; void (async () => {{ try {{ window.__answer = await ({call}); }} finally {{ window.__ended = true; }} }})()')
        page.wait('window.__ended && ' + quiet, call, 30)
        time.sleep(0.15)
        page.wait(quiet, call, 20)
        sent = [c for c in cdp.evaluate(f'__pedal.sent.slice({n})') if c.split()[0] in ('FXA', 'FXM', 'FXL', 'FXR', 'AMPX', 'FXMIX', 'FXXO') and len(c.split()) > 1]
        said = cdp.evaluate(TOASTS + '.map(e => [e.querySelector(".tst-ttl")?.textContent || "", e.querySelector(".tst-msg")?.textContent || ""])')
        require(not cdp.evaluate('__pedal.refusals') and not any('Couldn' in x[0] + x[1] for x in said), f"{call}: {sent}, the pedal refuses {cdp.evaluate('__pedal.refusals')}, {said}")
        require(not refused or (not sent and len(said) == 1), f'{call}: sent {sent}, said {said}')
        chain = cdp.evaluate('["P", "Q"].map(b => __pedal.chain[b].map(x => [x.id, x.lane || 0]))')
        require(cdp.evaluate('["P", "Q"].map(b => S.chain[b].map(x => [x.id, x.lane || 0]))') == chain and max(len(x) for x in chain) <= 10, f'{call}: the page and the pedal {chain}')
        return sent, (said[0] if said else None)

    def order():
        shown = cdp.evaluate('[...document.querySelectorAll("#chain .blk[data-id]")].map(e => +e.dataset.id)')
        segs = cdp.evaluate('curSegs().flatMap(s => s.k === "fx" ? [s.id] : s.k === "grp" ? [...s.A, ...s.B] : [])')
        require(shown == segs, f'shown {shown}, kept {segs}')
        return shown

    def sizes():
        return cdp.evaluate('["P", "Q"].map(b => __pedal.chain[b].length)')

    def state(p, q, amp=0):
        """A chain by the pedal itself: types, or (type, lane)."""
        ids = iter(range(16))
        one = lambda x: {'id': next(ids), 'type': x if isinstance(x, str) else x[0], 'on': 1, 'p': types[x if isinstance(x, str) else x[0]], **({} if isinstance(x, str) else {'lane': x[1]})}
        chain = {'P': [one(x) for x in p], 'Q': [one(x) for x in q]}
        edit(f'(() => {{ __pedal.chain = {json.dumps(chain)}; __pedal.ampx = {amp}; __pedal.changes++; __pedal.mix = {{P: [[0, 0], [0, 0], [0, 0]], Q: [[0, 0], [0, 0], [0, 0]]}}; '
             f'__pedal.xo = JSON.parse(JSON.stringify(__pedal.mix)); return loadChain(); }})()')
        require(cdp.evaluate('S.ampPresent') == amp and sizes() == [len(p), len(q)], f'the chain of {p} and {q}')

    end = '{t: "serial", si: curSegs().length}'
    names = ['gate', 'comp', 'boost', 'eq', 'chorus', 'phaser', 'tremolo', 'delay', 'geq', 'hum', 'vibrato', 'flanger', 'basseq', 'envfilter', 'doubler', 'rotary']
    # ten blocks: sent and stored as before there were more
    state([], [])
    for name in names[:10]:
        sent, said = edit(f'addFx("{name}")')
        require(sent == [f'FXA Q 99 {name}'] and said is None, f'a chain of ten: {sent}, {said}')
    require(order() == list(range(10)) and sizes() == [0, 10], f'a chain of ten: {order()}, {sizes()}')
    edit('loadPresets()')
    edit('Pedal.cmd("PSAVE 28 Ten", "PSAVE", 4000)')
    out['ten'] = cdp.evaluate('__pedal.store[28]')
    want = [{'id': i, 'type': n, 'on': 1, 'p': types[n]} for i, n in enumerate(names[:10])]
    require(out['ten']['chain'] == {'P': [], 'Q': want} and out['ten']['ampx'] == 0 and out['ten']['mix'] == out['ten']['xo'] == {b: [[0, 0]] * 3 for b in 'PQ'}, f"a chain of ten is stored as {out['ten']}")
    out['ten'] = [f'{len(want)} blocks after', out['ten']['ampx']]
    # up to sixteen, each at the end; the seventeenth is refused
    page.wait('S.cpu[1] === 22718', 'the load that the levels say', 10)               # and not the one of the chain, from which one less may fit
    room = cdp.evaluate('document.getElementById("cpuFree").textContent')
    for k, name in enumerate(names[10:], 11):
        sent, said = edit(f'addFx("{name}")')
        require(order() == list(range(k)) and sizes() == [k - 10, 10] and sent[0] == f'FXA P 99 {name}' and len(sent) == 3, f'a chain of {k}: {order()}, {sizes()}, {sent}')
    out['eleventh'] = sent
    require(edit('addFx("boost")', True)[1] == ['This preset is full', '16 blocks are the most the pedal can hold. Remove one to add another.'], 'a seventeenth')
    require([room, cdp.evaluate('document.getElementById("cpuFree").textContent')] == ['~6 more', 'full'], f'the places that are left: {room}')
    cdp.screenshot(output / 'one-chain.png')
    edit('Pedal.cmd("PSAVE 29 Sixteen", "PSAVE", 4000)')
    kept = cdp.evaluate('JSON.stringify(__pedal.store[29].chain)')
    # moved: the order is the one that is asked for, whatever section a block is in
    now = list(range(16))
    for what, change in (('moveBlock(15, {t: "serial", si: 1})', lambda x: [15, *x[:15]]), (f'moveBlock(15, {end})', lambda x: [*x[1:], 15]), ('moveBlock(3, {t: "serial", si: 12})', lambda x: [*x[:3], *x[4:11], 3, *x[11:]]),
                         ('moveBlock(9, {t: "serial", si: 3})', lambda x: [*x[:2], 9, *[y for y in x[2:] if y != 9]])):
        edit(what)
        now = change(now)
        require(order() == now and sizes() == [6, 10], f'{what}: {order()}, {now}, {sizes()}')
    for ident, before in ((now[8], now[3]), (now[10], now[1])):     # by the hand: a block of the first row is taken at its grip and left before another of it
        n = cdp.evaluate('__pedal.sent.length')
        mouse = lambda kind, x, y: cdp.call('Input.dispatchMouseEvent', {'type': kind, 'x': x, 'y': y, 'button': 'left', 'buttons': 1, 'clickCount': 1})
        there = f'''(() => {{ const of = id => document.querySelector('#chain .blk[data-id="' + id + '"]').getBoundingClientRect(), g = document.querySelector('#chain .blk[data-id="{ident}"] .grip').getBoundingClientRect(),
            b = of({ident}), r = of({before}), y = g.y + g.height / 2; return [g.x + g.width / 2, y, r.x + r.width * .1, r.y + y - b.y]; }})()'''
        x0, y0, x1, y1 = cdp.evaluate(there)
        mouse('mousePressed', x0, y0)
        for k in range(1, 9):
            mouse('mouseMoved', x0 + (x1 - x0) * k / 8, y0 + (y1 - y0) * k / 8)
            time.sleep(0.04)
        time.sleep(0.4)
        mouse('mouseMoved', x1, y1)
        time.sleep(0.2)
        mouse('mouseReleased', x1, y1)
        cdp.call('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': 2, 'y': 2})      # away from what shows under the hand only
        time.sleep(0.5)
        page.wait(quiet, f'{ident} dragged before {before}', 20)
        now.remove(ident)
        now.insert(now.index(before), ident)
        require(order() == now and sizes() == [6, 10] and not cdp.evaluate('__pedal.refusals'), f"{ident} dragged before {before}: {order()}, {now}, {sizes()}, {cdp.evaluate(f'__pedal.sent.slice({n})')}")
    require(cdp.evaluate('[...document.querySelectorAll("#chain .cell")].filter(c => c.querySelector(".blk")).map(c => +c.querySelector(".gap").dataset.si)') == list(range(1, 17)), 'the places between the blocks')
    for step in (-1, 1):                                        # one step at a time, over the place where the sections meet
        for ident in ([now[6], now[7]] if step < 0 else [now[5], now[4]]):
            edit(f'(moveStep({ident}, {step}), new Promise(r => setTimeout(r, 400)))')
            i = now.index(ident)
            now.insert(i + step, now.pop(i))
            require(order() == now and sizes() == [6, 10], f'a step of {ident}: {order()}, {now}, {sizes()}')
    for ident, step, text in ((now[0], -1, 'first'), (now[-1], 1, 'last')):
        sent, said = edit(f'(window.__t = toast, toast = m => {{ __said.push(m); }}, moveStep({ident}, {step}), toast = __t, 0)')
        require(not sent and cdp.evaluate('__said') == [f'Already the {text} block.'], f"a step beyond the {text} block: {sent}, {cdp.evaluate('__said')}")
    # taken away, from either part, down to ten and less: as if there had never been more
    for ident in (now[8], now[0], now[15], now[3], now[9], now[5], now[12]):
        edit(f'removeFx({ident})')
        now.remove(ident)
        require(order() == now and sizes() == [max(0, len(now) - 10), min(10, len(now))], f'{ident} taken away: {order()}, {now}, {sizes()}')
    # added at the start, in the middle and at the end again
    for name, si in (('boost', 1), ('eq', 6), ('gate', 12), ('comp', 3), ('hum', 99)):
        edit(f'addFx("{name}", {{t: "serial", si: Math.min({si}, curSegs().length)}})')
        new = next(i for i in order() if i not in now)
        now.insert(min(si - 1, len(now)), new)
        require(order() == now and sizes() == [max(0, len(now) - 10), min(10, len(now))], f'{name} at {si}: {order()}, {now}, {sizes()}')
    # loaded again, the stored ones are what they were
    for n, size in ((28, [0, 10]), (29, [6, 10])):
        edit(f'(edClear(), loadPreset({n}))')
        require(sizes() == size and order() == list(range(sum(size))) and cdp.evaluate('S.ampPresent') == 0, f'preset {n}: {sizes()}, {order()}')
    require(cdp.evaluate('JSON.stringify(__pedal.chain)') == kept, 'a preset of sixteen comes back changed')
    # splits: made where the sections meet, with levels and a crossover that go with it from one to the other; never divided
    state(['gate'], names[1:11])
    edit('dropParallel(0, 1, "A")')
    require(sizes() == [2, 9] and cdp.evaluate('__pedal.chain.P.map(x => x.lane)') == [1, 2], f"a split where they meet: {sizes()}, {cdp.evaluate('__pedal.chain')}")
    edit('(setGroupMix("P", 0, 0, -3), setGroupXo("P", 0, 200), new Promise(r => setTimeout(r, 500)))')
    edit('removeFx(10)')
    require(sizes() == [0, 10] and cdp.evaluate('[__pedal.mix.Q[0], __pedal.xo.Q[0][0], __pedal.chain.Q.slice(0, 3).map(x => x.lane || 0)]') == [[-3, 0], 200, [1, 2, 0]], f"a split goes with its levels: {cdp.evaluate('[__pedal.chain, __pedal.mix, __pedal.xo]')}")
    edit('addFx("boost")')
    require(sizes() == [2, 9] and cdp.evaluate('[__pedal.mix.P[0], __pedal.xo.P[0][0]]') == [[-3, 0], 200] and order()[:2] == [0, 1], f"and back: {sizes()}, {cdp.evaluate('[__pedal.mix, __pedal.xo]')}")
    state([('gate', 1)] * 4 + [('eq', 2)] * 4, ['boost'] * 8)
    for k in (15, 14):
        edit(f'moveBlock({k}, {{t: "serial", si: 1}})')
    out['too large'] = edit('moveBlock(13, {t: "serial", si: 1})', True)[1]
    require(out['too large'] == ['No room here', 'A split cannot be divided, and this one is too large for this place. Choose another place, or take a block out of the split.'] and sizes() == [10, 6],
            f"a split that is too large: {out['too large']}, {sizes()}")
    state(['boost'] * 4, ['boost'] * 10)
    for k in (0, 2, 4, 6, 8, 10):
        edit(f'splitBlock({k})')
        require(order() == list(range(14)), f'a split at {k}: {order()}')
    out['splits'] = [sizes(), cdp.evaluate('["P", "Q"].map(b => curSegs().filter(s => s.k === "grp" && s.bank === b).length)')]
    require(out['splits'][1] == [3, 3], f"six splits: {out['splits']}")
    out['seventh'] = edit('splitBlock(12)', True)[1]
    require(out['seventh'] == ['Too many splits', 'A chain holds 6 splits at most. Merge one first.'], f"a seventh split: {out['seventh']}")
    # drives with oversampling side by side stay together
    state([], ['gate', 'ts9', 'ds1', 'comp', *['boost'] * 6])
    edit('addFx("eq")')
    require(sizes() == [1, 10], f'a chain of eleven with two drives: {sizes()}')
    edit('addFx("eq")')
    require(sizes() == [3, 9] and cdp.evaluate('__pedal.chain.P.map(x => x.type)') == ['gate', 'ts9', 'ds1'], f'two drives where the sections meet: {sizes()}')
    # a capture: put in where the sections hold it, refused where not; taken out again
    state(['gate', 'comp'], names[2:12])
    before = order()
    out['capture'] = [edit(f'addAmp({end})', True)[1], edit('addAmp({t: "serial", si: 1})', True)[1]]
    require(out['capture'] == [['No room before the AMP block', 'At most 10 blocks fit before it, and here there would be 12. Add it nearer the start of the chain.'],
                               ['No room after the AMP block', 'At most 10 blocks fit after it, and here there would be 12. Add it nearer the end of the chain.']], f"a capture without room: {out['capture']}")
    for at, size in ((7, [6, 6]), (3, [2, 10]), (11, [10, 2])):
        sent, _ = edit(f'addAmp({{t: "serial", si: {at}}})')
        require(sizes() == size and order() == before and cdp.evaluate('S.ampPresent') == 1 and sent[0] == 'AMPX 1' and cdp.evaluate('ampIdx(curSegs())') == size[0], f'a capture at {at}: {sizes()}, {order()}, {sent}')
        edit('removeAmp()')
        require(sizes() == [2, 10] and order() == before and cdp.evaluate('S.ampPresent') == 0, f'the capture at {at} taken out: {sizes()}, {order()}')
    edit(f'moveBlock({before[0]}, {end})')
    require(sizes() == [2, 10] and order() == [*before[1:], before[0]], f'moved afterwards: {sizes()}, {order()}')
    # a short chain: all of it in the second section, when its capture is taken out, or with the next change when it was so before
    state(names[:4], names[4:8], 1)
    sent, _ = edit('removeAmp()')
    require(sizes() == [0, 8] and order() == list(range(8)) and sent[0] == 'AMPX 0' and len(sent) == 5, f'a capture taken out of a short chain: {sizes()}, {sent}')
    state(names[:4], names[4:8])
    edit('addFx("eq")')
    require(sizes() == [0, 9] and order() == list(range(9)), f'a short chain with a capture taken out before: {sizes()}')
    # in stereo the first blocks of a long chain are mono: it is said
    state([], ['chorus', *['eq'] * 9])
    edit('(S.stw = {...(S.stw || {}), w: 100, deg: 0}, render(true), 0)')
    said = edit('addFx("eq")')[1]
    out['mono'] = said
    require(said == ['Mono at the start of the chain', 'In a chain of more than 10 blocks only the last ten are in stereo. Now in mono: Chorus.'], f'a block that is mono now: {said}')
    edit('(S.sel = 0, render(true), 0)')
    require('Mono here: without a capture, the last ten blocks of a chain are in stereo.' in cdp.evaluate('document.getElementById("edStHint")?.textContent || ""'), 'the block does not say that it is mono')
    edit('(S.stw = {...S.stw, w: 0}, S.sel = null, render(true), 0)')
    # to a file and back, with scenes; and files that say nothing of sections
    edit('(edClear(), loadPreset(29))')
    cdp.evaluate('window.__files = []; window.__save = pioSaveFile; pioSaveFile = async (name, text) => { __files.push([name, text]); return "file"; };')
    cdp.evaluate('void pioExport(false)')
    deadline = time.monotonic() + 40
    while not cdp.evaluate('__files.length'):
        require(time.monotonic() < deadline, 'the export of sixteen blocks does not end')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    page.wait(quiet, 'the end of the export', 20)
    edit('(async () => { await Pedal.cmd("PNEW", "PNEW", 4000); await loadChain(); await loadSnaps(); })()')
    cdp.evaluate('window.__imported = undefined; void pioImport(__files[0][1]).then(v => { window.__imported = v; })')
    deadline = time.monotonic() + 60
    while cdp.evaluate('window.__imported === undefined || !!document.querySelector(".mdlg")'):
        require(time.monotonic() < deadline, 'the import of sixteen blocks does not end')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    page.wait(quiet, 'the end of the import', 20)
    require(sizes() == [6, 10] and cdp.evaluate('[...__pedal.chain.P, ...__pedal.chain.Q].map(x => x.type)') == names and cdp.evaluate('__pedal.ampx') == 0, f"from a file: {sizes()}, {cdp.evaluate('__pedal.chain')}")
    cdp.evaluate('pioSaveFile = window.__save')
    plan = lambda chain, amp: cdp.evaluate(f'(() => {{ const p = pioPlan({{meta: {{name: "x"}}, sound: {{chain: {json.dumps(chain)}, amp: {{present: {amp}}}}}}}, pioCtxOf({{list: []}}, {{list: []}})); '
                                           'return [p.cmds.filter(c => /^FXA/.test(c.line)).map(c => c.line.split(" ").filter((x, i) => i !== 2).slice(1).join(" ")), p.warn.map(w => w.k).filter(x => /left out|joined/.test(x)), p.cmds.some(c => c.line === "AMPX 0")]; })()')
    many = [{'type': n} for n in names]
    for chain in (many, [{'amp': True}, *many], [*many, {'amp': True}]):
        got = plan(chain, 'false')
        require(got == [[f'P {n}' for n in names[:6]] + [f'Q {n}' for n in names[6:]], [], True], f'sixteen blocks of a file without a capture: {got}')
    require(plan([*many[:3], {'amp': True}, *many[3:8]], 'false')[0] == [f'P {n}' for n in names[:3]] + [f'Q {n}' for n in names[3:8]], 'a file of eight blocks is taken as it is')
    got = plan([{'amp': True}, *many], 'true')
    require(len(got[0]) == 10 and got[1] and not got[2], f'a file with a capture and sixteen blocks after it: {got}')
    out['changes'] = [cdp.evaluate(f'{CHANGES_OF_A_CHAIN}({seed}, 6000, {splits})') for seed, splits in ((11, 0), (12, 0), (2026, 1), (2027, 1))]
    require(all(not x['wrong'] and x['turns'] > 1000 and x['long'] > 300 and x['amp'] > 100 and x['splits'] <= x['turns'] / 20 for x in out['changes']) and
            all(x['splits'] == 0 and x['serial'] > 300 for x in out['changes'][:2]), f"random changes of a chain: {json.dumps(out['changes'])[:1500]}")
    return out


def full_chain(page, output):
    """A chain without room: what it says, with a capture in the chain, for a block that is added and for one that is moved; and nothing is sent. And a chain without a
    capture, which uses all the places (one_chain)."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    cdp.evaluate('''__pedal.kept = JSON.stringify(Object.fromEntries(["chain", "ampx", "mix", "xo", "presets", "store", "current", "scenes", "scene", "names", "stereo", "amp", "ampeq", "gain", "bpm"].map(k => [k, __pedal[k]])));
                    window.__stw = JSON.stringify(S.stw)''')

    def chain(p, q, amp):
        cdp.evaluate(f"""(() => {{ const one = id => ({{id, type: "boost", on: 1, p: Array.from({{length: 7}}, (_, i) => (S.types.boost.params[i] || {{def: 0}}).def)}});
            __pedal.chain = {{P: [...Array({p}).keys()].map(one), Q: [...Array({q}).keys()].map(k => one({p} + k))}}; __pedal.ampx = {amp}; void loadChain(); }})()""")
        page.wait(f'S.chain.P.length === {p} && S.chain.Q.length === {q} && S.ampPresent === {amp} && ' + quiet, f'a chain of {p} and {q}', 20)
        time.sleep(0.3)
        require(cdp.evaluate('HyperRigMini.commandPolicy("FXE 0 1", "usb-cdc").allowed'), f'the rules do not know the chain of {p} and {q}')
        page.wait('S.cpu[1] === 22718', 'the load that the levels say', 10)
        room[f'{p}+{q}' + (' amp' if amp else '')] = cdp.evaluate('document.getElementById("cpuFree").textContent')

    def said(what):
        cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
        n = cdp.evaluate('__pedal.sent.length')
        cdp.evaluate(f'void {what}')
        page.wait(TOASTS + '.length > 0', f'what is said of {what}', 10)
        time.sleep(0.4)
        page.wait(quiet, what, 10)
        sent = [c for c in cdp.evaluate(f'__pedal.sent.slice({n})') if c.split()[0] in ('FXA', 'FXM', 'FXL', 'FXR')]
        text = cdp.evaluate(TOASTS + '.map(e => [e.querySelector(".tst-ttl").textContent, e.querySelector(".tst-msg").textContent])')
        require(not sent and len(text) == 1, f'{what}: sent {sent}, said {text}')
        return text[0]

    out, room = {}, {}
    chain(2, 10, 1)
    out['two and ten'] = said('addFx("boost", {t: "serial", si: 13})')
    cdp.screenshot(output / 'full-chain.png')
    out['one moved after'] = said('moveBlock(0, {t: "serial", si: 13})')
    chain(10, 2, 1)
    out['ten and two'] = said('addFx("boost", {t: "serial", si: 0})')
    chain(6, 10, 1)
    out['sixteen'] = said('addFx("boost", {t: "serial", si: 0})')
    out['anything else'] = said('toast("Couldn\'t add the block: ERR MINI_APP command is outside the current FXT/FXS/PLIST/SNAPS data", "err")')
    chain(8, 8, 0)
    out['sixteen, no capture'] = said('addFx("boost")')
    want = {'sixteen, no capture': ['This preset is full', '16 blocks are the most the pedal can hold. Remove one to add another.'],
            'two and ten': ['No room after the AMP block', 'At most 10 blocks fit after it. Remove one, or add this one before it.'],
            'one moved after': ['No room after the AMP block', 'At most 10 blocks fit after it. Remove one there first.'],
            'ten and two': ['No room before the AMP block', 'At most 10 blocks fit before it. Remove one, or add this one after it.'],
            'sixteen': ['This preset is full', '16 blocks are the most the pedal can hold. Remove one to add another.'],
            'anything else': ['Nothing was changed', 'The editor and the pedal are out of step. Disconnect, connect again and retry.']}
    require(out == want, f'what is said: {json.dumps({k: v for k, v in out.items() if v != want[k]})}')
    # there is room again: the block is added
    chain(0, 9, 0)
    cdp.evaluate('void addFx("boost", {t: "serial", si: 10})')
    page.wait('S.chain.Q.length === 10 && ' + quiet, 'the tenth block', 15)
    chain(2, 10, 0)
    require(room == {'2+10': '~4 more', '2+10 amp': '~4 more', '10+2 amp': '~4 more', '6+10 amp': 'full', '8+8': 'full', '0+9': '~6 more'}, f'the places that are left: {room}')
    cdp.evaluate('void blockMenu({clientX: 500, clientY: 320}, S.chain.Q[0])')
    page.wait('!!document.getElementById("menu")', 'the menu of a block', 10)
    menu = cdp.evaluate('document.getElementById("menu").innerText')
    cdp.evaluate('closeMenu()')
    require(all(x in menu for x in ('Move left', 'Move right', 'Remove Boost', 'Split here')), f'the menu of a block: {menu!r}')
    types = cdp.evaluate('Object.fromEntries(Object.entries(S.types).map(([n, t]) => [n, Array.from({length: 7}, (_, i) => (t.params.find(q => q.idx === i) || {def: 0}).def)]))')
    one = one_chain(page, output, types)
    cdp.evaluate('window.__back = false; void (async () => { Object.assign(__pedal, JSON.parse(__pedal.kept)); __pedal.ampx ??= 1; __pedal.changes++; S.stw = JSON.parse(__stw); edClear(); S.pendName = ""; '
                 'await loadPresets(); await loadChain(); await loadSnaps(); await Pedal.cmd("GAIN", "GAIN"); render(true); window.__back = true; })()')
    page.wait('window.__back && S.chain.P.length === __pedal.chain.P.length && S.chain.Q.length === __pedal.chain.Q.length && S.ampPresent === __pedal.ampx && curPreset === __pedal.current && ' + quiet,
              'the chain as it was', 20)
    asked = -1                                          # the page reads the pedal again when it notices the change itself: until it asks no more than its levels
    while asked != (asked := cdp.evaluate('__pedal.sent.filter(c => !/^(LVL|EVT)/.test(c)).length')):
        time.sleep(3)
        page.wait(quiet, 'the page at rest', 20)
    cdp.evaluate('edClear(); ' + TOASTS + '.forEach(e => e.remove())')
    return {'said': out, 'room': room, 'menu': menu, 'one_chain': one}


REPLACE = r'''
  window.__one = (id, t, lane, on) => ({id, type: t, on: on ?? 1, lane: lane || 0, p: Array.from({length: 7}, (_, i) => ((S.types[t].params || []).find(q => q.idx === i) || {def: 0}).def)});
  window.__make = (n, name, p, q) => { const k = __pedal, was = JSON.parse(JSON.stringify([k.chain, k.scenes, k.scene, k.names, k.amp])); let id = 0;
    k.chain = {P: p.map(x => __one(id++, ...x)), Q: q.map(x => __one(id++, ...x))}; k.scenes = "11000000"; k.scene = 0; k.names = Array(8).fill(""); k.amp = 1; k.presets[n] = name; k.store[n] = k.keep();
    [k.chain, k.scenes, k.scene, k.names, k.amp] = was; };
  window.__view = c => ["P", "Q"].map(b => c[b].map(x => [x.id, x.type, x.on ? 1 : 0, x.lane || 0]));
  __pedal.ampx = 1;'''


def replace(page, output):
    """A block in the place of another, from its menu: by mouse and by keys, in series, on a branch, first, last, off, in a full section; what does not fit, with the words that
    say why; a footswitch, a scene and a disconnection in the middle; then moved, saved, and given back by Discard."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !hrSaving && !Pedal.busy'
    start, (one, two) = cdp.evaluate('curPreset'), [k for k in range(29, 0, -1) if not cdp.evaluate(f'!!__pedal.store[{k}]')][:2]      # 11A and 11B are HyperRig's settings
    count = lambda: cdp.evaluate('__pedal.sent.length')
    sent = lambda since: [c for c in cdp.evaluate(f'__pedal.sent.slice({since})') if ' ' in c and re.match(r'FX|PNEW|PLOAD|PSAVE|SNAP|AMPX', c)]
    pedal, shown = (lambda: cdp.evaluate('__view(__pedal.chain)')), (lambda: cdp.evaluate('__view(S.chain)'))
    clear = lambda: cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    said = lambda: (time.sleep(0.2), cdp.evaluate(TOASTS + '.map(e => [e.querySelector(".tst-ttl")?.textContent || "", e.querySelector(".tst-msg")?.textContent || ""])'))[1]      # a message has its text 30 ms after it is there
    state = lambda: cdp.evaluate('[hrState().kind, document.getElementById("saveTxt").innerText.replace(/\\s+/g, " ")]')
    out = {'sent': [], 'said': {}}

    def load(n, dirty=False):
        cdp.evaluate('closeMenu(); ' + ('' if dirty else 'edClear(); ') + f'window.__ready = false; void (async () => {{ await loadPresets(); await loadPreset({n}); window.__ready = true; }})()')
        page.wait(f'window.__ready === true && curPreset === {n} && JSON.stringify(__view(S.chain)) === JSON.stringify(__view(__pedal.store[{n}].chain)) && ' + quiet, f'preset {n}', 20)
        time.sleep(0.3)
        clear()

    def fresh(p, q):
        cdp.evaluate(f'__make({one}, "Replace", {json.dumps(p)}, {json.dumps(q)})')
        load(one)

    def settle(what):
        time.sleep(0.2)
        page.wait(quiet, what, 20)
        page.wait('JSON.stringify(__view(S.chain)) === JSON.stringify(__view(__pedal.chain))', f'{what}: the page shows what is on the pedal', 10)

    def swap(what, bank, k, name, do=None, fits=True):
        """Replace the block; (its id, the new one's). Nothing else is sent, and nothing else changes."""
        before, n = pedal(), count()
        row = 'PQ'.index(bank)
        ident, old = before[row][k][:2]
        clear()
        cdp.evaluate(do(ident) if do else f'window.__new = undefined; void replaceFx({ident}, "{name}").then(v => {{ window.__new = v; }})')
        page.wait(f'__pedal.sent.slice({n}).some(c => /^FXC /.test(c))', f'{what}: the command', 10)
        settle(what)
        now, commands = pedal(), sent(n)
        require(commands == [f'FXC {cdp.evaluate("curPreset")} {ident} {old} {name}'], f'{what}: sent {commands}')
        out['sent'] += commands
        want = json.loads(json.dumps(before))
        if fits:
            want[row][k][:2] = [now[row][k][0], name]
            require(now == want and cdp.evaluate('S.sel') == now[row][k][0] and not said(), f'{what}: {now}, not {want}; {said()}')
            require(state()[0] == 'changed' and state()[1].endswith(', for all its scenes'), f'{what}: the line says {state()}')
        else:
            require(now == before, f'{what}: {now}, not {before}')
            out['said'][what] = said()
        return ident, now[row][k][0]

    cdp.evaluate(REPLACE)
    # the menu: the category of the block first, what fits, sizes; by mouse
    series = ([['boost'], ['ts9'], ['eq']], [['gate'], ['delay'], ['rat']])
    fresh(*series)
    cdp.evaluate('__pedal.shown = "22000/22718"')
    page.wait('S.cpu[0] === 22000', 'what the pedal has left', 10)
    cdp.evaluate('(() => { const d = document.querySelector("#chain .blk[data-id=\'1\']"), r = d.getBoundingClientRect(); '
                 'd.dispatchEvent(new MouseEvent("contextmenu", {bubbles: true, cancelable: true, clientX: r.left + 20, clientY: r.top + 20})); })()')
    page.wait('!!document.querySelector("#menu .mcr")', 'the menu of a block', 10)
    menu = cdp.evaluate('(() => { const cat = t => catKey(t, S.types[t].cat), m = document.getElementById("menu").getBoundingClientRect(); return {'
                        'head: [...document.querySelectorAll("#menu .mhd")].map(e => e.innerText).join(" | "), cats: [...document.querySelectorAll("#menu .mcr")].map(e => [e.dataset.cat, e.classList.contains("here")]), '
                        'own: cat("ts9"), all: CATS.map(c => c.key).filter(k => Object.keys(S.types).some(t => t !== "ts9" && cat(t) === k)), '
                        'least: Math.min(...[...document.querySelectorAll("#menu button")].map(e => e.getBoundingClientRect().height)), inside: m.top >= 0 && m.bottom <= innerHeight}; })()')
    require('REPLACE WITH' in menu['head'].upper() and menu['cats'] == [[menu['own'], True]] + [[k, False] for k in menu['all'] if k != menu['own']] and menu['least'] >= 40 and menu['inside'], f'the menu: {menu}')
    cdp.click('#menu .mcr[data-cat="dynamics"]')
    page.wait('!!document.getElementById("menuSub")', 'the blocks of a category', 10)
    cdp.screenshot(output / 'replace-menu.png')
    cdp.click('#menu .mcr')
    page.wait('document.getElementById("menuSub")?.getAttribute("aria-label") === CATS.find(c => c.key === "drive").name', 'the blocks of the same category', 10)
    listed = ('(() => { const c = fitCtx(findInst(1).inst), by = Object.fromEntries(Object.keys(S.types).map(t => [lookOf(t).name, t])); '
                        'return [...document.querySelectorAll("#menuSub button:not(.mcat)")].map(e => { const t = by[(e.querySelector(".mnm") || e).innerText.replace(e.querySelector("small")?.innerText || "~", "").trim()], f = t && fitOf(S.types[t], c); '
                        'return [t, e.className, e.querySelector(".mwhy")?.innerText || "", f ? f.why || f.note || "" : null, e.getBoundingClientRect().height, e.disabled]; }); })()')
    fits = cdp.evaluate(listed)
    cdp.click('#menu .mcr[data-cat="delay"]')
    page.wait('document.getElementById("menuSub")?.getAttribute("aria-label") === CATS.find(c => c.key === "delay").name', 'the blocks of another category', 10)
    fits += cdp.evaluate(listed)
    require(len(fits) > 4 and 'ts9' not in [x[0] for x in fits] and all(x[0] and x[2] == x[3] and x[4] >= 40 and not x[5] for x in fits) and any('fit-no' in x[1] and 'needs' in x[2] for x in fits) and
            any(x[1] == '' for x in fits), f'what fits: {fits}')
    out['fits'] = [[x[0], x[2]] for x in fits]
    cdp.evaluate('closeMenu(); __pedal.shown = "0/22718"')
    page.wait('S.cpu[0] === 0', 'what the pedal has left', 10)
    open_menu = '(() => {{ document.querySelector("#chain .blk[data-id=\'{0}\']").focus(); }})()'

    def by_mouse(ident):
        cdp.evaluate(f'(() => {{ const d = document.querySelector("#chain .blk[data-id=\'{ident}\']"), r = d.getBoundingClientRect(); '
                     'd.dispatchEvent(new MouseEvent("contextmenu", {bubbles: true, cancelable: true, clientX: r.left + 20, clientY: r.top + 20})); })()')
        page.wait('!!document.querySelector("#menu .mcr")', 'the menu', 10)
        cdp.click('#menu .mcr')
        page.wait('!!document.getElementById("menuSub")', 'the blocks of the same category', 10)
        cdp.evaluate('[...document.querySelectorAll("#menuSub button")].find(e => e.innerText.includes(lookOf("klon").name)).id = "pick"')
        cdp.click('#pick')
        return '0'

    def by_keys(ident):
        cdp.evaluate(open_menu.format(ident))
        for key, code, number, modifiers in (('F10', 'F10', 121, 8), *[('ArrowDown', 'ArrowDown', 40, 0)] * 5, ('ArrowRight', 'ArrowRight', 39, 0), ('Enter', 'Enter', 13, 0)):
            for kind in ('rawKeyDown', 'keyUp'):
                cdp.call('Input.dispatchKeyEvent', {'type': kind, 'key': key, 'code': code, 'windowsVirtualKeyCode': number, 'modifiers': modifiers})
            time.sleep(0.4 if key == 'F10' else 0.1)
        return '0'

    ident, new = swap('by mouse, between two', 'P', 1, 'klon', by_mouse)
    require(ident == 1 and new == 6, f'the ids: {ident}, {new}')
    page.wait(f'document.activeElement && document.activeElement.dataset.id === "{new}"', 'the new block has the focus', 5)
    cdp.screenshot(output / 'replaced.png')
    first = cdp.evaluate('(() => { const cat = t => catKey(t, S.types[t].cat); return Object.keys(S.types).find(t => t !== "gate" && cat(t) === cat("gate")); })()')
    ident, new = swap('by keys, first after the amp', 'Q', 0, first, by_keys)
    page.wait(f'document.activeElement && document.activeElement.dataset.id === "{new}"', 'the new block has the focus after the keys', 5)
    swap('first', 'P', 0, 'comp')
    swap('last before the amp', 'P', 2, 'chorus')
    swap('last', 'Q', 2, 'reverb2')
    cdp.evaluate(f'void toggle({pedal()[1][1][0]})')
    page.wait('__pedal.chain.Q[1].on === 0 && ' + quiet, 'a block off', 10)
    settle('a block off')
    swap('off', 'Q', 1, 'phaser')
    require(pedal()[1][1][2] == 0, 'a block that was off plays')
    # branches
    fresh([['boost', 1], ['ts9', 2], ['eq'], ['rat', 2]], [['gate', 1], ['delay', 1], ['rat', 2], ['comp']])
    segs = 'curSegs().map(s => s.k === "grp" ? [s.bank, s.ord, s.A.length, s.B.length] : s.k)'
    groups = cdp.evaluate(segs)
    for what, bank, k, name in (('on branch A, alone on it', 'P', 0, 'comp'), ('on branch B', 'P', 1, 'klon'), ('between two splits', 'P', 2, 'geq'), ('alone in a split', 'P', 3, 'muff'), ('first of two on branch A', 'Q', 0, 'chorus'),
                                ('second of two on branch A', 'Q', 1, 'hum'), ('behind a split', 'Q', 3, 'reverb2')):
        swap(what, bank, k, name)
        require(cdp.evaluate(segs) == groups, f'{what}: the splits are {cdp.evaluate(segs)}, not {groups}')
    # full: ten in a section, sixteen
    fresh([], [['boost']] * 10)
    swap('ten in a section', 'Q', 9, 'eq')
    fresh([['gate']] * 6, [['boost']] * 10)
    _, new = swap('sixteen', 'Q', 4, 'ts9')
    require(new == 10, f'the id in a chain of sixteen: {new}')
    # what does not fit: nothing is marked, and a knob that was turned stays turned
    fresh(*series)
    cdp.evaluate('__pedal.budget = 9000')
    ident, _ = swap('not enough CPU', 'P', 1, 'amp_hi', fits=False)
    require(state()[0] == 'saved', f'refused, and the line says {state()}')
    cdp.evaluate(f'void (async () => {{ await Pedal.cmd("FXP {ident} 0 77", "FXP"); edMark("p", {{id: {ident}, idx: 0, v: 77}}); await loadChain(); }})()')
    page.wait('ED.p.size === 1 && findInst(1).inst.p[0] === 77 && ' + quiet, 'a knob', 10)
    cdp.evaluate('__pedal.budget = Infinity; __pedal.room = 40000')
    swap('not enough memory', 'P', 1, 'reverb2', fits=False)
    require(cdp.evaluate(f'[ED.p.size, ED.other, __pedal.chain.P[1].p[0], findInst({ident}).inst.p[0]]') == [1, False, 77, 77], 'refused, and the knob is not as it was')
    cdp.evaluate('__pedal.room = Infinity')
    swap('then it fits', 'P', 1, 'reverb2')
    require(cdp.evaluate('[ED.p.size, ED.other]') == [0, True], 'the knob of a block that is gone is still to be saved')
    cdp.evaluate('__pedal.ir = null; __pedal.ir_slot = -1; if (!Object.keys(__pedal.irs).length) __pedal.irs[0] = {n: 256, gain: 0, fs: 48, data: new Uint8Array(512), name: "Cab"}')
    fresh(*series)
    swap('no IR', 'Q', 1, 'ir', fits=False)
    page.wait('document.getElementById("lib").classList.contains("on")', 'the library of IRs', 10)
    require(state()[0] == 'saved', f'without an IR the line says {state()}')
    page.wait('!!document.querySelector(\'#libL [data-a="l"]\') && ' + quiet, 'an IR to pick', 10)
    cdp.click('#libL [data-a="l"]')
    page.wait('__pedal.chain.Q[1].type === "ir" && ' + quiet, 'the block that was waiting for the IR', 15)
    settle('the IR')
    cdp.evaluate('if (document.getElementById("lib").classList.contains("on")) closeLib()')
    require([x[1] for x in pedal()[1]] == ['gate', 'ir', 'rat'], f'with the IR: {pedal()}')
    # a footswitch in the middle: when the command arrives; seen by the rules before the page; and a scene
    cdp.evaluate(f'__make({two}, "Other", [["eq"], ["ts9"]], [["gate"]])')
    fresh(*series)
    stores = lambda: cdp.evaluate(f'JSON.stringify([{one}, {two}].map(n => __pedal.store[n].chain))')
    kept = stores()
    for what, do in (('a footswitch before the command arrives', f'__pedal.hook = line => {{ if (/^FXC /.test(line)) {{ __pedal.hook = null; __pedal.press({two}); }} }}; void replaceFx(1, "muff")'),
                     ('a footswitch that the rules have seen', f'void (async () => {{ __pedal.press({two}); await edFresh(); await replaceFx(1, "muff"); }})()')):
        n = count()
        cdp.evaluate(do)
        page.wait(f'curPreset === {two} && {TOASTS}.length > 0 && ' + quiet, what, 20)
        settle(what)
        page.wait('hrState().kind === "saved"', f'{what}: nothing to save', 10)
        out['said'][what] = said()
        commands = [c for c in sent(n) if not c.startswith(('FXC', 'SNAPNAME'))]
        require(not commands and stores() == kept and pedal() == [[[0, 'eq', 1, 0], [1, 'ts9', 1, 0]], [[2, 'gate', 1, 0]]], f'{what}: {commands}, {pedal()}')
        require(len([c for c in sent(n) if c.startswith('FXC')]) == (1 if 'arrives' in what else 0), f'{what}: {sent(n)}')
        swap('the next one', 'P', 1, 'klon')
        load(one)
    cdp.evaluate('__pedal.hook = line => { if (/^FXC /.test(line)) { __pedal.hook = null; __pedal.scene = 1; __pedal.changes++; } }')
    swap('a scene in the middle', 'P', 1, 'muff')
    page.wait('S.snap === 1 && ' + quiet, 'the scene that was chosen', 10)
    require(cdp.evaluate(f'curPreset === {one} && hrState().kind') == 'changed', 'after a scene in the middle there is nothing to save')
    # no answer, and a disconnection: the page shows what is on the pedal, and that it may not be saved
    for what, do, changed in (('no answer', '__pedal.silent = /^FXC /; void replaceFx(1, "muff")', True),
                              ('a disconnection before it arrives', '__pedal.hook = line => { if (/^FXC /.test(line)) { __pedal.hook = null; __pedal.unplug(); throw new Error("gone"); } }; void replaceFx(1, "muff")', False),
                              ('a disconnection after it', '__pedal.silent = /^FXC /; __pedal.hook = line => { if (/^FXC /.test(line)) { __pedal.hook = null; setTimeout(() => __pedal.unplug(), 10); } }; void replaceFx(1, "muff")', True)):
        fresh(*series)
        cdp.evaluate('window.__marked = null; { const was = onDisconnected; onDisconnected = e => { window.__marked = ED.other; onDisconnected = was; was(e); }; }' if 'disconnection' in what else 'window.__marked = null')
        cdp.evaluate(do)
        page.wait(f'JSON.stringify(__view(__pedal.chain)).includes("muff") === {str(changed).lower()} && ' + ('!S.connected' if 'disconnection' in what else TOASTS + '.length > 0 && ' + quiet), what, 20)
        cdp.evaluate('__pedal.silent = null')
        if 'disconnection' in what:
            require(cdp.evaluate('window.__marked') is True, f'{what}: it was not marked before it was sent')
            time.sleep(0.5)
            cdp.evaluate('void connect()')
            page.wait('S.connected && typeof lvlTimer !== "undefined" && !!lvlTimer && ' + quiet, 'connected again', 60)
            cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
        else:
            require(state()[0] == 'changed', f'{what}: the line says {state()}')
            out['said'][what] = said()
        settle(what)
        require([x[1] for x in pedal()[0]] == ['boost', 'muff' if changed else 'ts9', 'eq'] and [x[1] for x in pedal()[1]] == ['gate', 'delay', 'rat'], f'{what}: {pedal()}')
        load(one)
    # moved, saved, given back
    fresh(*series)
    _, new = swap('to move', 'P', 1, 'muff')
    cdp.evaluate(f'void moveBlock({new}, {{t: "serial", si: 0}})')
    page.wait('__pedal.chain.P[0].type === "muff" && ' + quiet, 'the new block moved', 10)
    cdp.evaluate(f'void moveBlock({new}, {{t: "newgrp", si: 5}})')
    page.wait('__pedal.chain.Q.some(x => x.type === "muff" && x.lane === 1) && ' + quiet, 'and on a branch', 10)
    settle('moved')
    swap('on its new branch', 'Q', next(k for k, x in enumerate(pedal()[1]) if x[1] == 'muff'), 'phaser')
    cdp.click('#saveDiscard')
    page.wait('/Discard changes/i.test(document.querySelector(".mdlg")?.innerText || "")', 'the question', 10)
    cdp.evaluate('document.querySelector(".mdlg .mdlg-ok").click()')
    page.wait(f'edCount() === 0 && JSON.stringify(__view(__pedal.chain)) === JSON.stringify(__view(__pedal.store[{one}].chain)) && ' + quiet, 'Discard brings the old blocks back', 15)
    require([x[1] for x in pedal()[0]] == ['boost', 'ts9', 'eq'], f'after Discard: {pedal()}')
    settle('given back')
    swap('to save', 'P', 1, 'muff')
    cdp.click('#saveGo')
    page.wait(f'edCount() === 0 && __pedal.store[{one}].chain.P[1].type === "muff" && ' + quiet, 'saved', 15)
    # a chain that has no preset yet
    free = next(k for k in range(29, 0, -1) if k not in (one, two) and not cdp.evaluate(f'!!__pedal.store[{k}]'))
    cdp.evaluate(f'void (async () => {{ const p = newPedalboard({free}); await new Promise(r => setTimeout(r, 400)); '
                 'const b = [...document.querySelectorAll("button")].find(e => e.offsetParent && e.innerText.trim() === "Start new"); if (b) b.click(); await p; await addFx("boost"); })()')
    page.wait('curPreset === -1 && [...__pedal.chain.P, ...__pedal.chain.Q].length === 1 && ' + quiet, 'a new preset', 20)
    swap_new = count()
    cdp.evaluate('void replaceFx([...S.chain.P, ...S.chain.Q][0].id, "comp")')
    page.wait('[...__pedal.chain.P, ...__pedal.chain.Q][0].type === "comp" && ' + quiet, 'in a preset without a slot', 10)
    require(state()[0] == 'new', f'a preset without a slot: the line says {state()}')
    require([c for c in sent(swap_new) if c.startswith('FXC')] == ['FXC -1 0 boost comp'], f'without a preset: {sent(swap_new)}')
    want = {'not enough CPU': ['Not enough CPU', 'Not enough CPU for'], 'not enough memory': ['Not enough memory', 'Not enough memory for'], 'no IR': ['No cab IR yet', 'Pick one from the library, or load a .wav.'],
            'a footswitch before the command arrives': ['Not replaced', 'The pedal has another preset now. Nothing was replaced.'], 'a footswitch that the rules have seen': ['Not replaced', 'The pedal has another preset now. Nothing was replaced.'],
            'no answer': ['The pedal did not answer', 'The chain shows what is on it.']}
    for what, (title, text) in want.items():
        got = out['said'].get(what) or [['', '']]
        require(len(got) == 1 and got[0][0] == title and got[0][1].startswith(text) and 'ERR' not in got[0][1], f'{what}: said {got}')
    require(all(out['said'][k][0][1].count('stays as it was.') == 1 for k in ('not enough CPU', 'not enough memory', 'no IR')), f"it is not said that the old block stays: {out['said']}")
    cdp.evaluate(f'edClear(); __pedal.hook = __pedal.silent = null; void (async () => {{ for (const n of [{one}, {two}]) await Pedal.cmd("PDEL " + n, "PDEL"); await loadPresets(); window.__gone = true; }})()')
    page.wait('window.__gone === true && ' + quiet, 'the presets of this step taken away', 20)
    if start >= 0:
        load(start)
    clear()
    return out


def preset_files(page):
    """A preset and all of them go to a file and come back: what is sent, what the files hold, and the pedal as it was afterwards."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !Pedal.busy'
    cdp.evaluate('void (async () => { if (edCount()) { const n = curPreset >= 0 ? curPreset : 0; await loadPreset(n); } })()')
    page.wait(quiet, 'a quiet page', 20)
    cdp.evaluate('window.__files = []; pioSaveFile = async (name, text) => { __files.push([name, text]); return "file"; };')
    before = cdp.evaluate('JSON.stringify([__pedal.store, __pedal.presets, curPreset, S.snap])')
    out = {}
    # another scene than the first is on: the export reads them all, and must leave the pedal on this one
    two = [int(k) for k in cdp.evaluate('Object.keys(__pedal.store).filter(k => __pedal.store[k] && /^11/.test(__pedal.store[k].scenes))')]
    require(two, 'no preset has two scenes')
    cdp.evaluate(f'void (async () => {{ await loadPreset({two[0]}); await goSnap(1); window.__on = true; }})()')
    page.wait(f'window.__on === true && curPreset === {two[0]} && S.snap === 1 && __pedal.scene === 1 && ' + quiet, 'the second scene', 20)
    before = cdp.evaluate('JSON.stringify([__pedal.store, __pedal.presets, curPreset, S.snap])')
    out = {}
    for name, call in (('one', 'pioExport(false)'), ('all', 'pioExport(true)')):
        n = len(cdp.evaluate('__pedal.sent'))
        cdp.evaluate('void ' + call)
        done = 'window.__files.length === ' + str(1 if name == 'one' else 2)
        deadline = time.monotonic() + 60
        while not cdp.evaluate(done):                                       # its questions are answered as they come: the name, what to include
            require(time.monotonic() < deadline, 'the export of ' + name + ' does not end: ' + str(cdp.evaluate(TOASTS)))
            cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
            time.sleep(0.4)
        page.wait(quiet, 'the end of the export', 20)
        sent = cdp.evaluate('__pedal.sent')[n:]
        words = {c.split(' ')[0] for c in sent}
        require(not words & {'PSAVE', 'SNAPSAVE', 'PDEL', 'PNEW', 'FXA', 'FXR', 'FXP', 'FXM', 'CSAVE', 'ISAVE', 'GSAVE', 'PCOLOR ', 'PNAME'}, f'an export changes the pedal: {sent}')
        file, text = cdp.evaluate('__files[__files.length - 1]')
        doc = json.loads(text)
        out[name] = {'file': file, 'presets': len(doc['presets']), 'kinds': sorted(words)}
        require('ERR' not in text and file.endswith('.json'), 'the file of ' + name)
    kept = cdp.evaluate('Object.keys(__pedal.store).filter(k => __pedal.store[k]).length')
    require(out['one']['presets'] == 1 and out['all']['presets'] == kept, f'the presets of the files: {out}, of the pedal: {kept}')
    require(cdp.evaluate('JSON.stringify([__pedal.store, __pedal.presets, curPreset, S.snap])') == before, 'the pedal is not as it was')
    require(cdp.evaluate('__pedal.scene') == 1, f"after the export the pedal is on scene {cdp.evaluate('__pedal.scene')}")
    require(not cdp.evaluate('[...document.querySelectorAll("#toasts > *")].some(e => /Couldn/.test(e.innerText))'), 'an export complained: ' + str(cdp.evaluate(TOASTS)))
    # the chain of the file is the chain of the pedal, block by block
    doc = json.loads(cdp.evaluate('__files[1][1]'))
    stored = cdp.evaluate('Object.entries(__pedal.store).filter(([k, v]) => v).map(([k, v]) => [...v.chain.P, ...v.chain.Q].map(x => x.type))')
    def blocks(preset):
        found = []
        for part in preset['sound']['chain']:
            found += [b['type'] for b in ([part] if 'type' in part else [*part['split']['a'], *part['split']['b']] if 'split' in part else [])]
        return found
    in_file = [blocks(p) for p in doc['presets']]
    require(in_file == stored, f'the blocks of the file {in_file}, of the pedal {stored}')
    # and back: the file of one preset, over an empty chain
    one = blocks(json.loads(cdp.evaluate('__files[0][1]'))['presets'][0])
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate('void (async () => { await Pedal.cmd("PNEW", "PNEW", 4000); await loadChain(); await loadSnaps(); window.__cleared = true; })()')
    page.wait('window.__cleared === true && __pedal.chain.P.length + __pedal.chain.Q.length === 0 && __pedal.scenes === "00000000" && ' + quiet, 'an empty chain before the import', 20)
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('window.__imported = undefined; void pioImport(__files[0][1]).then(v => { window.__imported = v; })')
    deadline = time.monotonic() + 60
    while cdp.evaluate('[...__pedal.chain.P, ...__pedal.chain.Q].map(x => x.type)') != one:
        require(time.monotonic() < deadline, f"the import does not bring {one}: {cdp.evaluate('[...__pedal.chain.P, ...__pedal.chain.Q].map(x => x.type)')}, {cdp.evaluate(TOASTS + '.map(e => e.innerText)')}")
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.4)
    page.wait('!document.querySelector(".mdlg") && window.__imported !== undefined && ' + quiet, 'the end of the import', 30)
    time.sleep(1.0)
    require(not [c for c in cdp.evaluate('__pedal.sent')[n:] if c.split(' ')[0] in ('PSAVE', 'PDEL', 'CSAVE', 'GSAVE')], 'an import of one preset writes to the pedal')
    out['imported'] = one
    # with its scenes, all of them, in the pedal's memory, and nothing left out; they go to the slot with the preset
    sound = json.loads(cdp.evaluate('__files[0][1]'))['presets'][0]['sound']
    scenes = ''.join('1' if k in [x['index'] for x in sound['scenes']] else '0' for k in range(8))
    said = [' '.join(x.split()) for x in cdp.evaluate(TOASTS + '.map(e => e.innerText)')] + [cdp.evaluate('document.querySelector(".mdlg")?.innerText || ""')]
    require(scenes.count('1') > 1 and cdp.evaluate('__pedal.scenes') == scenes, f"the scenes of the file {scenes}, of the pedal {cdp.evaluate('__pedal.scenes')}: {said}")
    require(not any('apply' in x or 'with some changes' in x for x in said), f'the import was changed: {said}')
    # it has no slot yet: the pencil names it, and it is saved with that name
    page.wait('!document.getElementById("hrNameP").hidden && document.getElementById("hrNameP").title === "Name this preset"', 'the pencil of a preset without a slot', 10)
    cdp.evaluate('document.getElementById("hrNameP").click()')
    page.wait('!!document.querySelector("input.ied")', 'the field of the name', 10)
    cdp.evaluate('(() => { const i = document.querySelector("input.ied"); i.value = "L\u00e0 mia"; i.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true})); })()')
    page.wait('S.pendName === "La mia" && /LA MIA/i.test(document.getElementById("presetLbl").innerText)', 'the name, in plain letters', 10)
    kept_before = cdp.evaluate('Object.keys(__pedal.store).filter(k => __pedal.store[k]).length')
    free = next(k for k in range(20, 32) if not cdp.evaluate(f'!!__pedal.store[{k}]'))
    cdp.evaluate(f'void savePreset({free})')
    deadline = time.monotonic() + 40
    while not cdp.evaluate(f'!!__pedal.store[{free}] && {quiet}'):                 # its questions: the name, and whether to keep the capture
        require(time.monotonic() < deadline, f"the imported preset is not saved: {cdp.evaluate(TOASTS + '.map(e => e.innerText)')}")
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.4)
    stored = cdp.evaluate(f'[__pedal.store[{free}].scenes, Object.keys(__pedal.store).filter(k => __pedal.store[k]).length]')
    require(stored == [scenes, kept_before + 1], f'the saved preset has the scenes {stored}, the file {scenes}')
    require(cdp.evaluate(f'__pedal.presets[{free}]') == 'La mia', f"the preset is saved as {cdp.evaluate(f'__pedal.presets[{free}]')}")
    out['scenes'] = scenes
    out['blocks'] = in_file
    return out


def names(page, output):
    """A preset and a scene are renamed with the pencils, and other presets can be loaded afterwards; the names come back with the preset."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !Pedal.busy'
    slots = [int(k) for k in cdp.evaluate('Object.keys(__pedal.store).filter(k => __pedal.store[k])')]
    first, second = slots[0], slots[1]
    cdp.evaluate(f'void (async () => {{ await loadPreset({second}); await loadPreset({first}); }})()')
    page.wait(f'curPreset === {first} && __pedal.current === {first} && ' + quiet, 'a preset with a scene', 30)
    page.wait('!document.getElementById("hrNameP").hidden && !document.getElementById("hrNameS").hidden', 'the pencils', 10)
    seen = cdp.evaluate('["hrNameP", "hrNameS"].map(id => document.getElementById(id).title)')
    require(re.fullmatch(r'Rename preset [0-9]+[ABC]', seen[0]) and re.fullmatch(r'Rename scene [1-4]', seen[1]), f'the pencils: {seen}')

    def put(pencil, text, done):
        cdp.evaluate(f'document.getElementById("{pencil}").click()')
        page.wait('!!document.querySelector("input.ied")', 'the field of a name', 15)
        cdp.evaluate('(() => { const i = document.querySelector("input.ied"); i.value = ' + json.dumps(text) + '; i.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true})); })()')
        page.wait(done + ' && ' + quiet, text, 15)

    put('hrNameP', 'Clean verse', f'__pedal.presets[{first}] === "Clean verse"')
    k = cdp.evaluate('S.snap')
    put('hrNameS', 'Intro', f'__pedal.names[{k}] === "Intro"')
    cdp.screenshot(output / 'names.png')
    shown = cdp.evaluate('[document.getElementById("presetLbl").innerText, document.querySelector("#snaps .snap.on").innerText]')
    require('CLEAN VERSE' in shown[0].upper() and 'INTRO' in shown[1].upper(), f'the names are not shown: {shown}')
    said = cdp.evaluate(TOASTS + '.map(e => e.innerText)')
    require(not any('rename' in x.lower() or 'update' in x.lower() for x in said), f'a name was refused: {said}')
    cdp.evaluate(f'void loadPreset({second})')
    page.wait(f'curPreset === {second} && __pedal.current === {second} && ' + quiet, 'another preset after a name', 20)
    cdp.evaluate(f'void loadPreset({first})')
    page.wait(f'curPreset === {first} && S.snapNames[{k}] === "Intro" && presetName() === "Clean verse" && ' + quiet, 'the names, come back with the preset', 20)
    # Esc leaves the name
    cdp.evaluate('document.getElementById("hrNameP").click()')
    page.wait('!!document.querySelector("input.ied")', 'the field', 10)
    cdp.evaluate('(() => { const i = document.querySelector("input.ied"); i.value = "Other"; i.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true})); })()')
    time.sleep(0.6)
    require(cdp.evaluate(f'__pedal.presets[{first}]') == 'Clean verse', 'Esc changed a name')
    return {'pencils': seen, 'shown': shown}


def setups(page, output):
    """What A, B and C do: Presets, Stomp and Scenes chosen in their window, what the pedal is told, and what is kept; own actions, and Custom
    always there: from what the switches do, and bringing own actions back after Stomp or Scenes replaced them; live mode."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !fsQuickBusy && !Pedal.busy'
    none = '[[0,0,255],[0,0,255],[0,0,255]]'
    first = cdp.evaluate('[0, 1, 2].map(f => { const b = fsBlks()[f]; return b ? JSON.stringify([8, ...fsIdent(b)]) : "[8,0,0]"; })')        # the first three blocks, by their kind
    require(first[0] != '[8,0,0]' and len(set(first)) > 1, f'the blocks of the preset: {first}')
    stomp = lambda a=first[0]: f'[[{a},[0,0,255],[0,0,255]],[{first[1]},[0,0,255],[0,0,255]],[{first[2]},[0,0,255],[0,0,255]],{none}]'
    scenes = f'[[[1,0,255],[4,0,255],[0,0,255]],[[1,1,255],[0,0,255],[0,0,255]],[[1,2,255],[3,0,255],[0,0,255]],{none}]'
    out = {'seen': {}}
    cdp.evaluate('localStorage.removeItem("hyperrig.footswitches"); void fsOpen()')
    page.wait('document.getElementById("fsm").classList.contains("on") && !!document.querySelector("#fsQuick .fseg button")', 'the footswitches\' window', 15)

    def seen(name, choices, on, mark):
        page.wait(quiet, name, 20)
        want = [choices, on, mark]
        look = ('[[...document.querySelectorAll("#fsQuick .fseg button")].map(e => e.innerText), document.querySelector("#fsQuick .fseg button.on")?.innerText || "", '
                'document.getElementById("fmChip").hidden ? "" : document.getElementById("fmChip").textContent]')
        end = time.monotonic() + 10
        while cdp.evaluate(look) != want:
            require(time.monotonic() < end, f'{name}: {cdp.evaluate(look)}, not {want}')
            time.sleep(0.2)
        out['seen'][name] = want

    def choose(label):
        require(cdp.evaluate(f'(() => {{ const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === {json.dumps(label)}); if (b) b.click(); return !!b; }})()'), f'no choice {label}')

    def answer(title, yes):
        page.wait(f'/{title}/i.test(document.querySelector(".mdlg")?.innerText || "")', title, 10)
        cdp.evaluate(f'[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim() === {json.dumps(yes)}).click()')

    three = ['Presets', 'Stomp', 'Scenes', 'Custom']          # Custom is always there
    seen('as it comes', three, 'Presets', '')
    text = cdp.evaluate('document.getElementById("fsm").innerText').upper()
    require(all(x in text for x in ('WHAT DO A, B AND C DO?', 'A+B AND B+C: THE BANK')) and not any(x in text for x in ('QUICK SETUP', 'STOMPBOX', 'FACTORY', 'LIVE MODE', '1-4', 'UNASSIGNED')), f'the window: {text}')
    cdp.screenshot(output / 'setup-presets.png')
    # Custom with no own actions kept: what the switches do now, to change from there; it stays Custom
    choose('Custom')
    page.wait('__pedal.layout === "custom"', 'Custom on the pedal', 15)
    seen('custom from what the switches do', three, 'Custom', '')
    choose('Presets')
    page.wait('__pedal.layout === "factory"', 'Presets on the pedal again', 15)
    seen('as it comes, again', three, 'Presets', '')
    n = len(cdp.evaluate('__pedal.sent'))
    choose('Stomp')
    page.wait(f'__pedal.layout === "custom" && JSON.stringify(__pedal.fsa) === "{stomp()}"', 'Stomp on the pedal', 15)
    seen('stomp', three, 'Stomp', '')
    require(not cdp.evaluate('!!document.querySelector(".mdlg")') and 'A+B and B+C: the preset before and the next' in cdp.evaluate('document.getElementById("fsQuick").innerText'), 'what Stomp says')
    require(not [c for c in cdp.evaluate('__pedal.sent')[n:] if c.split(' ')[0] in ('GSAVE', 'PSAVE', 'SNAPSAVE')], 'a choice was kept without being asked')
    tall = cdp.evaluate('[...document.querySelectorAll("#fsCols select")].map(e => Math.round(e.getBoundingClientRect().height))')
    require(tall and max(tall) <= 48, f'the menus of the switches are {tall} high')
    cdp.screenshot(output / 'setup-stomp.png')
    # the block of a switch, by its kind; it is still Stomp, and comes back after another choice
    other = cdp.evaluate('(() => { const b = fsBlks()[1], s = document.getElementById("fsA00x1"); s.value = String(b.id); s.onchange(); return JSON.stringify([8, ...fsIdent(b)]); })()')
    require(other != first[0], 'another block for A')
    page.wait(f'JSON.stringify(__pedal.fsa) === "{stomp(other)}"', 'a block chosen for A', 10)
    seen('stomp with a block', three, 'Stomp', '')
    choose('Scenes')
    page.wait(f'JSON.stringify(__pedal.fsa) === "{scenes}"', 'Scenes on the pedal', 15)
    seen('scenes', three, 'Scenes', '')
    choose('Stomp')
    page.wait(f'JSON.stringify(__pedal.fsa) === "{stomp(other)}"', 'the chosen block is back', 15)
    seen('stomp again', three, 'Stomp', '')
    # a switch without a block, in a preset with fewer of them, takes the block of its place when there is one
    empty = [f for f in range(3) if cdp.evaluate(f'String(__pedal.fsa[{f}][0])') == '8,0,0']
    if empty:
        count = cdp.evaluate('fsBlks().length')
        for _ in range(3 - count):
            cdp.evaluate('void addFx("boost")')
            page.wait(f'fsBlks().length > {count} && ' + quiet, 'a block more', 15)
            count += 1
        choose('Scenes')
        seen('scenes, before a third block', three, 'Scenes', '')
        choose('Stomp')
        third = cdp.evaluate(f'JSON.stringify([8, ...fsIdent(fsBlks()[{empty[0]}])])')
        page.wait(f'JSON.stringify(__pedal.fsa[{empty[0]}][0]) === "{third}"', 'the block of its place', 15)
        cdp.evaluate('void loadPreset(curPreset)')
        page.wait('edCount() === 0 && ' + quiet, 'the preset as it was', 15)
    out['empty'] = empty
    choose('Presets')
    page.wait('__pedal.layout === "factory"', 'Presets on the pedal', 15)
    seen('presets', three, 'Presets', '')
    # an action of one's own: Custom; it is asked before it is replaced, and it comes back from Presets
    choose('Scenes')
    seen('scenes again', three, 'Scenes', '')
    cdp.evaluate('fsSetAct(2, 0, 7)')
    seen('custom', three, 'Custom', '')
    choose('Stomp')
    answer('Use Stomp', 'Cancel')
    seen('custom, kept', three, 'Custom', '')
    choose('Presets')
    seen('presets with own actions left', three, 'Presets', '')
    choose('Custom')
    page.wait('__pedal.layout === "custom" && __pedal.fsa[2][0][0] === 7', 'the own actions are back', 15)
    seen('custom again', three, 'Custom', '')
    choose('Scenes')
    answer('Use Scenes', 'Use it')
    seen('scenes, own actions replaced', three, 'Scenes', '')
    # this computer kept them: Custom brings them back after Scenes replaced them
    choose('Custom')
    page.wait('__pedal.layout === "custom" && __pedal.fsa[2][0][0] === 7', 'the own actions back after Scenes', 15)
    seen('custom after scenes', three, 'Custom', '')
    choose('Scenes')
    answer('Use Scenes', 'Use it')
    seen('scenes, own actions replaced again', three, 'Scenes', '')
    choose('Presets')
    seen('presets again', three, 'Presets', '')
    # a pedal that is in live mode: the window says so, and Presets leaves it
    cdp.evaluate('__pedal.mode = "live"; void Pedal.cmd("FSMODE", "FSMODE").then(r => { fmApply(parseFsMode(r[0])); fsRender(); })')
    seen('live', three, '', 'Live')
    require('live mode' in cdp.evaluate('document.getElementById("fsQuick").innerText') and 'First reverb' in cdp.evaluate('document.getElementById("fsCols").innerText'), 'what the window says in live mode')
    choose('Presets')
    page.wait('__pedal.mode === "preset"', 'live mode left', 15)
    seen('live left', three, 'Presets', '')
    cdp.evaluate('fsClose()')
    # a pedal that comes with Scenes: no mark beside the scenes (Footswitches says it); Footswitches opens on it
    cdp.evaluate('__pedal.layout = "custom"; stFsReady = false; void Pedal.cmd("FSMODE", "FSMODE").then(r => fmApply(parseFsMode(r[0])))')
    page.wait('typeof hrSetup === "function" && hrSetup() === "snaps"', 'a pedal that comes with Scenes', 15)
    require(cdp.evaluate('document.getElementById("fmChip").hidden'), 'a mark beside the scenes for Scenes')
    cdp.evaluate('document.getElementById("fswBtn").click()')
    page.wait('document.getElementById("fsm").classList.contains("on")', 'Footswitches opens', 15)
    page.wait('document.querySelector("#fsQuick .fseg button.on")?.innerText === "Scenes"', 'Footswitches says Scenes', 15)
    choose('Presets')
    seen('the end', three, 'Presets', '')
    cdp.evaluate('fsClose()')
    said = cdp.evaluate(TOASTS + '.map(e => e.innerText)')
    require(not any('Couldn' in x or 'outside' in x for x in said), f'the choice complained: {said}')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    return out


def ramps(page, output):
    """A ramp of a switch (app/mini/product-ramp.js): while held, offered for a long press only, its block, knob, target and times, as the pedal is
    told them, its words in the summary, in a backup, and what the rules refuse; on and off, offered for the tap only, with the same pickers."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !fsQuickBusy && !Pedal.busy'
    cdp.evaluate('void fsOpen()')
    page.wait('document.getElementById("fsm").classList.contains("on") && !!document.querySelector("#fsQuick .fseg button")', "the footswitches' window", 15)
    cdp.evaluate('(() => { const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === "Stomp"); if (b && !b.classList.contains("on")) b.click(); })()')
    page.wait('__pedal.layout === "custom" && !!document.getElementById("fsA01") && ' + quiet, 'Stomp', 20)
    offered = cdp.evaluate('[0, 1, 2].map(g => [...document.getElementById("fsA0" + g).options].some(o => o.value === "11"))')
    require(offered == [False, True, False], f'the ramp is offered for {offered}')
    cdp.evaluate('(() => { const s = document.getElementById("fsA01"); s.value = "11"; s.onchange(); })()')
    page.wait('String(__pedal.fsa[0][1]).startsWith("11,") && !!document.getElementById("hrRampK0") && ' + quiet, 'a ramp for A', 20)
    kind = cdp.evaluate('(() => { const k = S.types.tremolo || Object.values(S.types).find(t => t.params.length); const s = document.getElementById("hrRampK0"); '
                        's.value = String(k.id); s.onchange(); return [k.id, k.params[0].idx, k.params[0].min, k.params[0].max]; })()')
    hexes = lambda target, rise, fall: ''.join(f'{v:02x}' for v in (kind[0], kind[1], target & 255, (target >> 8) & 255, rise, fall)) + '00' * 12
    page.wait(f'__pedal.ramps === "{hexes(kind[3], 0, 0)}" && !!document.getElementById("hrRampT0") && ' + quiet, 'its block', 20)
    mid = (kind[2] + kind[3]) // 2
    cdp.evaluate(f'(() => {{ const t = document.getElementById("hrRampT0"); t.value = "{mid}"; t.onchange(); }})()')
    page.wait(f'__pedal.ramps === "{hexes(mid, 0, 0)}" && ' + quiet, 'its target', 20)
    cdp.evaluate('(() => { const r = document.getElementById("hrRampR0"); r.value = "1.5"; r.onchange(); })()')
    page.wait(f'__pedal.ramps === "{hexes(mid, 30, 0)}" && ' + quiet, 'its rise', 20)
    cdp.evaluate('(() => { const r = document.getElementById("hrRampF0"); r.value = "20"; r.onchange(); })()')
    page.wait(f'__pedal.ramps === "{hexes(mid, 30, 255)}" && ' + quiet, 'its fall, 12.75 s at most', 20)
    summary = cdp.evaluate('fsSummary(0)')
    require('Ramp:' in summary, f'the summary of A: {summary}')
    cdp.screenshot(output / 'setup-ramp.png')
    lines = cdp.evaluate('gdLinesG()')
    require(f'RAMP ={hexes(mid, 30, 255)}' in lines, f'a backup of the settings has no ramps: {lines}')
    blocked = {c: cdp.evaluate(f'Pedal.cmd({json.dumps(c)}, "FSA end")')[0] for c in ('FSA 0 0 11 0 255', 'FSA 0 2 11 0 255', 'FSA 0 1 12 0 255', 'FSA 0 2 12 0 255')}
    blocked.update({c: cdp.evaluate(f'Pedal.cmd({json.dumps(c)}, "RAMP")')[0] for c in ('RAMP =00', 'RAMP =' + '0' * 35, 'RAMP maybe')})
    require(all(v.startswith('ERR MINI_APP') for v in blocked.values()), f'not blocked: {blocked}')
    cdp.evaluate('(() => { const s = document.getElementById("fsA01"); s.value = "0"; s.onchange(); })()')
    page.wait('String(__pedal.fsa[0][1]).startsWith("0,") && !document.getElementById("hrRampK0") && ' + quiet, 'no ramp on A again', 20)
    latch = cdp.evaluate('[0, 1, 2].map(g => [...document.getElementById("fsA0" + g).options].some(o => o.value === "12"))')
    require(latch == [True, False, False], f'the ramp on and off is offered for {latch}')
    cdp.evaluate('(() => { const s = document.getElementById("fsA00"); s.value = "12"; s.onchange(); })()')
    page.wait('String(__pedal.fsa[0][0]).startsWith("12,") && !!document.getElementById("hrRampK0") && document.querySelectorAll("#hrRampK0").length === 1 && ' + quiet,
              'a ramp on and off for A', 20)
    on_off = cdp.evaluate('fsSummary(0)')
    require('Ramp on/off:' in on_off, f'the summary of A with its tap on and off: {on_off}')
    cdp.screenshot(output / 'setup-ramp-on-off.png')
    cdp.evaluate('(() => { const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === "Stomp"); if (b) b.click(); })()')
    page.wait('/Use Stomp/i.test(document.querySelector(".mdlg")?.innerText || "")', 'own actions are replaced: asked', 10)
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim() === "Use it").click()')
    page.wait('!String(__pedal.fsa[0][0]).startsWith("12,") && !document.getElementById("hrRampK0") && ' + quiet, 'Stomp again', 20)
    cdp.evaluate('(() => { const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === "Presets"); if (b) b.click(); })()')
    page.wait('__pedal.layout !== "custom" && document.querySelector("#fsQuick .fseg button.on")?.innerText === "Presets" && ' + quiet, 'Presets again', 20)
    cdp.evaluate('fsClose()')
    return {'offered': offered, 'kind': kind, 'summary': summary, 'on_off': on_off, 'blocked': blocked}


def setup_0_7(page, output):
    """0.7.0's controls in the page: the pairs A+B and B+C in Custom (product-pairs.js), your own MIDI messages and Learn (product-midi.js), a knob's
    value typed (product-typed.js), undo and redo of it (product-undo.js), and the copies of the presets put back (product-versions.js); blocks
    undone and a save with scenes copied are in undo_blocks, at the end."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !fsQuickBusy && !Pedal.busy'
    out = {}
    # the pairs, in Custom
    cdp.evaluate('void fsOpen()')
    page.wait('document.getElementById("fsm").classList.contains("on") && !!document.querySelector("#fsQuick .fseg button")', "the footswitches' window", 15)
    cdp.evaluate('(() => { const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === "Stomp"); if (b && !b.classList.contains("on")) b.click(); })()')
    page.wait('__pedal.layout === "custom" && !!document.getElementById("fsA00") && ' + quiet, 'Stomp', 20)
    require(not cdp.evaluate('!!document.getElementById("hrPairs")'), 'pairs are offered in Stomp')
    cdp.evaluate('(() => { const s = document.getElementById("fsA00"); s.value = "3"; s.onchange(); })()')
    page.wait('String(__pedal.fsa[0][0]).startsWith("3,") && !!document.getElementById("hrPair0") && ' + quiet, 'Custom, with its pairs', 20)
    cdp.evaluate('(() => { const s = document.getElementById("hrPair0"); s.value = "4"; s.onchange(); })()')
    page.wait('__pedal.pairs === "0400ff" + "00".repeat(9) && ' + quiet, 'A+B: the preset before', 20)
    cdp.evaluate('(() => { const s = document.getElementById("hrPair3"); s.value = "9"; s.onchange(); })()')
    page.wait('__pedal.pairs === "0400ff" + "000000000000" + "0900ff" && ' + quiet, 'B+C held: the tuner', 20)
    require('PAIRS =0400ff0000000000000900ff' in cdp.evaluate('gdLinesG()'), 'a backup of the settings has no pairs')
    cdp.screenshot(output / 'setup-pairs.png')
    out['pairs'] = cdp.evaluate('__pedal.pairs')
    # the bank steps, which the pairs alone have (the firmware's kinds 22 and 23): chosen, sent, named, in a backup; then as it was
    choices = cdp.evaluate('[...document.getElementById("hrPair2").options].map(o => o.textContent + "=" + o.value)')
    require('Next bank=22' in choices and 'Previous bank=23' in choices, f'the pairs have no bank steps: {choices}')
    cdp.evaluate('(() => { const s = document.getElementById("hrPair2"); s.value = "22"; s.onchange(); })()')
    page.wait('__pedal.pairs === "0400ff" + "000000" + "1600ff" + "0900ff" && ' + quiet, 'B+C: the next bank', 20)
    cdp.evaluate('(() => { const s = document.getElementById("hrPair1"); s.value = "23"; s.onchange(); })()')
    page.wait('__pedal.pairs === "0400ff" + "1700ff" + "1600ff" + "0900ff" && ' + quiet, 'A+B held: the bank before', 20)
    out['bank_pairs'] = {'pairs': cdp.evaluate('__pedal.pairs'), 'names': cdp.evaluate('[22, 23].map(t => hrPairName([t, 0, 255]))'),
                         'shown': cdp.evaluate('[...document.querySelectorAll("#hrPairs select")].map(s => s.selectedOptions[0].textContent)')}
    require(out['bank_pairs']['names'] == ['Next bank', 'Previous bank'] and out['bank_pairs']['shown'][:3] == ['Previous preset', 'Previous bank', 'Next bank'],
            f"the bank steps of the pairs: {out['bank_pairs']}")
    require('PAIRS =0400ff1700ff1600ff0900ff' in cdp.evaluate('gdLinesG()'), 'a backup of the settings has no bank steps of the pairs')
    cdp.screenshot(output / 'setup-pairs-banks.png')
    for k in (1, 2):
        cdp.evaluate(f'(() => {{ const s = document.getElementById("hrPair{k}"); s.value = "0"; s.onchange(); }})()')
        page.wait(f'__pedal.pairs.slice({6 * k}, {6 * k + 2}) === "00" && ' + quiet, 'the bank step taken away again', 20)
    kinds = lambda pairs: [pairs[k:k + 2] for k in range(0, 24, 6)]              # a pair that does nothing is the kind 0, whatever its two bytes
    require(kinds(cdp.evaluate('__pedal.pairs')) == kinds(out['pairs']), f"the pairs are not as before the bank steps: {cdp.evaluate('__pedal.pairs')}")
    cdp.evaluate('(() => { const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === "Stomp"); if (b) b.click(); })()')
    page.wait('/Use Stomp/i.test(document.querySelector(".mdlg")?.innerText || "")', 'own actions are replaced: asked', 10)
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim() === "Use it").click()')
    page.wait('!document.getElementById("hrPairs") && ' + quiet, 'Stomp again, without pairs shown', 20)
    cdp.evaluate('(() => { const b = [...document.querySelectorAll("#fsQuick .fseg button")].find(e => e.innerText === "Presets"); if (b) b.click(); })()')
    page.wait('__pedal.layout !== "custom" && ' + quiet, 'Presets again', 20)
    # a preset at the press, HyperRig's own setting (HRSET), in the Presets layout: off at first and said; set, unsaved, among the settings' lines; and back
    page.wait('!!document.getElementById("hrPress") && ' + quiet, 'the Presets layout with its preset at the press', 20)
    at_press = lambda: cdp.evaluate('({checked: document.getElementById("hrPress").checked, says: document.getElementById("hrPressSay").textContent, pedal: __pedal.hrset.press})')
    out['press_first'] = at_press()
    require(not out['press_first']['checked'] and 'let go' in out['press_first']['says'] and out['press_first']['pedal'] == 0, f"a preset at the press, at first: {out['press_first']}")
    cdp.evaluate('document.getElementById("hrPress").click()')
    page.wait('__pedal.hrset.press === 1 && __pedal.sent.includes("HRSET press=1") && document.getElementById("hrPress")?.checked && ' + quiet, 'a preset at the press', 20)
    out['press_on'] = at_press()
    require('pressed' in out['press_on']['says'] and 'no longer saves' in out['press_on']['says'] and 'Save as' in out['press_on']['says']
            and cdp.evaluate('gdDirty && gdLinesG().includes("HRSET press=1")'), f"a preset at the press, set: {out['press_on']}")
    cdp.screenshot(output / 'setup-press.png')
    cdp.evaluate('document.getElementById("hrPress").click()')
    page.wait('__pedal.hrset.press === 0 && document.getElementById("hrPress") && !document.getElementById("hrPress").checked && ' + quiet, 'and at the release again', 20)
    # "Don't save" puts the pairs back with the rest: they, the ramps and MIDI's map are read with the settings, so they are in what
    # was noted as saved before anything of them was shown or changed. (Read only when Custom was first shown, they were missing
    # there: the pairs stayed changed and the editor said it could not put everything back.)
    noted = cdp.evaluate('(gdSnap.g || []).filter(l => /^(PAIRS|RAMP|MAP 0) =/.test(l)).map(l => l.split(" =")[0])')
    require(noted == ['RAMP', 'PAIRS', 'MAP 0'], f'not in what was noted as saved: {noted}')
    require(cdp.evaluate('__pedal.pairs') != '00' * 12 and cdp.evaluate('gdDirty'), 'the pairs are not changed here')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); void gdDiscard()')
    page.wait(TOASTS + '.some(e => /Back to what you had saved|put everything back/.test(e.textContent)) && ' + quiet, 'the changes put back', 30)
    out['dont_save'] = {'said': cdp.evaluate(TOASTS + '.map(e => e.textContent.trim())'), 'pairs': cdp.evaluate('__pedal.pairs'),
                        'left': cdp.evaluate('(() => { const d = (a, b) => !a ? [] : [a.filter(l => !b.includes(l)).slice(0, 6), b.filter(l => !a.includes(l)).slice(0, 6), a.length, b.length]; return {g: d(gdSnap.g, gdLinesG()), fs: d(gdSnap.fs, gdLinesFs())}; })()')}
    require(any('Back to what you had saved' in x for x in out['dont_save']['said']) and out['dont_save']['pairs'] == '00' * 12,
            f"Don't save after the pairs were changed: {out['dont_save']}")
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); fsClose()')
    # your own MIDI messages, and Learn
    cdp.evaluate('void hrMidiOwn()')
    page.wait('/your own messages/i.test(document.querySelector(".mdlg")?.innerText || "")', 'your own messages', 15)
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim() === "Another message").click()')
    page.wait('!!document.querySelector(".mdlg .hrmown:not([hidden]) input[type=number]")', 'a message', 10)
    cdp.evaluate('(() => { const row = document.querySelector(".mdlg .hrmown:not([hidden])"), n = row.querySelector("input[type=number]"); n.value = "30"; n.onchange(); '
                 'const act = [...row.querySelectorAll("select")].find(s => [...s.options].some(o => o.textContent === "Tuner")); act.value = "9"; act.onchange(); })()')
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim() === "Use them").click()')
    page.wait('__pedal.map[0] === "02001eff09000000" && ' + quiet, 'controller 30: the tuner', 20)
    cdp.evaluate('void hrMidiOwn()')
    page.wait('!!document.querySelector(".mdlg .hrmown:not([hidden])")', 'your own messages again', 15)
    asked = cdp.evaluate('__pedal.sent.filter(c => c === "MAP last").length')
    cdp.evaluate('[...document.querySelector(".mdlg .hrmown:not([hidden])").querySelectorAll("button")].find(b => b.textContent === "Learn").click()')
    page.wait('/Press it/.test(document.querySelector(".mdlg .hrmown:not([hidden])")?.innerText || "")', 'learning', 10)
    page.wait(f'__pedal.sent.filter(c => c === "MAP last").length >= {asked + 2}', 'the editor listens', 15)      # what came last before, and a look since
    cdp.evaluate('__pedal.mapLast = ["b5", "46", "09", 1]')
    page.wait('/Learn/.test(document.querySelector(".mdlg .hrmown:not([hidden])")?.innerText || "")', 'learnt', 15)
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim() === "Use them").click()')
    page.wait('__pedal.map[0] === "020646ff09000000" && ' + quiet, 'learnt: controller 70 on channel 6, the tuner still', 20)
    out['map'] = cdp.evaluate('__pedal.map[0]')
    cdp.evaluate('__pedal.map[0] = "0000000000000000"; void hrMapRead()')
    # a knob's value typed, then undone and done again
    cdp.evaluate('(() => { const b = [...S.chain.P, ...S.chain.Q][0]; if (b) { S.sel = b.id; render(true); } })()')
    page.wait('!!document.querySelector("#edKnobs .knob .v") && ' + quiet, 'a block with knobs', 15)
    page.wait('hrUndo.ready && ' + quiet, 'the reading that undo goes back to', 30)
    before = cdp.evaluate('document.querySelector("#edKnobs .knob .v").textContent')
    was = cdp.evaluate('hrValueNumber(document.querySelector("#edKnobs .knob .v").textContent)')
    top = cdp.evaluate('hrValueNumber(fmtVal(+document.querySelector("#edKnobs .knob").getAttribute("aria-valuemax"), ""))')
    want = was - 10 if top is not None and was is not None and was + 10 > top else (was or 0) + 10
    cdp.evaluate('document.querySelector("#edKnobs .knob .v").click()')
    page.wait('!!document.querySelector("#edKnobs .knob .v input")', 'the field of the value', 10)
    cdp.evaluate(f'(() => {{ const f = document.querySelector("#edKnobs .knob .v input"); f.value = "{want}"; '
                 'f.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true})); })()')
    page.wait(f'Math.abs(hrValueNumber(document.querySelector("#edKnobs .knob .v").textContent) - {want}) < 1.01 && ' + quiet, 'the value typed', 15)
    typed = cdp.evaluate('document.querySelector("#edKnobs .knob .v").textContent')
    page.wait('hrUndo.steps.back >= 1 && hrUndo.ready && ' + quiet, 'a step to undo', 30)
    cdp.evaluate('document.getElementById("hrUndo").click()')
    page.wait(f'document.querySelector("#edKnobs .knob .v").textContent === {json.dumps(before)} && hrUndo.steps.ahead >= 1 && hrUndo.ready && ' + quiet, 'undone', 30)
    cdp.evaluate('document.getElementById("hrRedo").click()')
    page.wait(f'document.querySelector("#edKnobs .knob .v").textContent === {json.dumps(typed)} && ' + quiet, 'done again', 30)
    out['typed'] = [before, typed]
    cdp.screenshot(output / 'undo.png')
    # copies of the presets, and one put back into a free slot
    page.wait('Object.keys(hrVersionsAll()).length >= 1 && !hrCopies.busy && !hrCopies.queue.length', 'copies of the presets', 90)
    copies = cdp.evaluate('Object.fromEntries(Object.entries(hrVersionsAll()).map(([n, l]) => [n, l.length]))')
    n = int(sorted(copies, key=int)[0])
    free = next(k for k in range(29, 0, -1) if not cdp.evaluate(f'!!__pedal.store[{k}]'))
    ok = cdp.evaluate(f'hrRecordWrite({free}, hrVersionsOf({n})[0])')
    copied = (f'(() => {{ const v = hrVersionsOf({n})[0], b = v.hex.match(/../g).slice(40).map(x => parseInt(x, 16)); '
              'return JSON.stringify(JSON.parse(new TextDecoder().decode(new Uint8Array(b))).store); })()')
    require(ok is True and cdp.evaluate(f'JSON.stringify(__pedal.store[{free}]) === {copied}'), f'a copy put back: {ok}')
    cdp.evaluate(f'(delete __pedal.store[{free}], delete __pedal.presets[{free}], loadPresets())')
    page.wait(quiet, 'a quiet page', 20)
    out['copies'] = copies
    return out


def undo_blocks(page, output):
    """At the end, as it leaves the pedal with another preset: a block added to a stored preset, undone and done again, on the same preset
    (product-undo.js, product-try.js); and a save of a preset with scenes (SNAPSAVE) copied as another version (product-versions.js)."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !fsQuickBusy && !Pedal.busy'
    out = {}
    # a block added to a stored preset, undone and done again: the block taken away and added again, on the same preset (product-try.js)
    slot = next(k for k in range(29, 0, -1) if not cdp.evaluate(f'!!__pedal.store[{k}]'))
    cdp.evaluate('(async () => { await Pedal.cmd("PNEW", "PNEW", 4000); await loadChain(); for (const t of ["delay", "chorus"]) await addFx(t, null); '
                 f'await Pedal.cmd("PSAVE {slot} Undo", "PSAVE", 6000); await loadPresets(); await loadPreset({slot}); }})()')
    blocks = 'JSON.stringify(["P", "Q"].map(b => __pedal.chain[b].map(x => x.type)))'
    for _ in range(2):
        page.wait(f'curPreset === {slot} && hrUndo.ready && ' + quiet, 'a stored preset to undo in', 60)
        time.sleep(1)
    kept = cdp.evaluate(blocks)
    cdp.evaluate('window.__undoSaid = []; if (!window.__undoToast) { window.__undoToast = toast; toast = (m, k, o) => { __undoSaid.push(String(m)); return __undoToast(m, k, o); }; }')
    cdp.evaluate('void addFx("phaser", null)')
    page.wait(f'{blocks} !== {json.dumps(kept)} && hrUndo.steps.back >= 1 && hrUndo.ready && ' + quiet, 'a block added', 60)
    added = cdp.evaluate(blocks)
    cdp.evaluate('document.getElementById("hrUndo").click()')
    page.wait(f'{blocks} === {json.dumps(kept)} && hrUndo.steps.ahead >= 1 && hrUndo.ready && ' + quiet, 'the added block taken away by undo', 60)
    stayed = cdp.evaluate(f'__pedal.current === {slot} && curPreset === {slot}')
    cdp.evaluate('document.getElementById("hrRedo").click()')
    page.wait(f'{blocks} === {json.dumps(added)} && hrUndo.ready && ' + quiet, 'the block added again by redo', 60)
    said = cdp.evaluate('__undoSaid')
    require(stayed and cdp.evaluate(f'__pedal.current === {slot}') and not any('Not all of it' in x or 'Couldn' in x for x in said), f'undo of a block added: {[stayed, said]}')
    out['block'] = [kept, added]
    # a save of a preset with scenes (SNAPSAVE) copies it again: two versions of it
    cdp.evaluate('(async () => { const b = [...S.chain.P, ...S.chain.Q][0]; await Pedal.cmd(`FXE ${b.id} ${b.on ? 0 : 1}`, "FXE", 3000); await Pedal.cmd("SNAPSAVE 0", "SNAPSAVE"); })()')
    page.wait(f'hrVersionsOf({slot}).length >= 2 && !hrCopies.busy && !hrCopies.queue.length', 'a copy after a save of a preset with scenes', 60)
    out['versions_after_scene_save'] = cdp.evaluate(f'hrVersionsOf({slot}).length')
    # the preset is left before it is taken away, as a player would
    cdp.evaluate(f'(async () => {{ await Pedal.cmd("PNEW", "PNEW", 4000); delete __pedal.store[{slot}]; delete __pedal.presets[{slot}]; await loadPresets(); await loadChain(); }})()')
    page.wait(f'!__pedal.store[{slot}] && curPreset !== {slot} && ' + quiet, 'a quiet page', 30)
    return out


def save_line(page, output):
    """The line of the saving, in each state: what it says, its buttons, and what each of them writes."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !hrSaving && !Pedal.busy'
    line = ('(() => { const t = document.getElementById("saveTxt").innerText.replace(/\\s+/g, " "), b = [...document.querySelectorAll("#saveBar .btn")].filter(e => e.offsetParent && !e.closest("#hrUndoBox")).map(e => e.innerText.trim()); '
            'return [document.getElementById("saveBar").hidden ? "" : t, b]; })()')
    out = {'states': {}}

    def state(name, text, buttons):
        page.wait(quiet, name, 20)
        deadline = time.monotonic() + 8
        while cdp.evaluate(line) != [text, buttons]:
            require(time.monotonic() < deadline, f'{name}: the line says {cdp.evaluate(line)}, not {[text, buttons]}')
            time.sleep(0.2)
        out['states'][name] = [text, buttons]

    def sent(since):
        return [c for c in cdp.evaluate('__pedal.sent')[since:] if c.split(' ')[0] in ('PSAVE', 'SNAPSAVE', 'PNAME', 'PDEL', 'CSAVE', 'GSAVE')]

    def dialog(title):
        page.wait(f'/{title}/i.test(document.querySelector(".mdlg")?.innerText || "")', title, 15)

    def button(label):
        require(cdp.evaluate(f'(() => {{ const b = [...document.querySelectorAll(".mdlg button")].find(e => e.offsetParent && e.innerText.trim() === {json.dumps(label)}); if (b) b.click(); return !!b; }})()'),
                f"no button {label}: {cdp.evaluate('document.querySelector(`.mdlg`)?.innerText')}")

    def slot(n):
        return f'{n // 3 + 1}{"ABC"[n % 3]}'

    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('if (document.getElementById("fsm").classList.contains("on")) fsClose()')          # left open by a step before
    home = next(int(k) for k in cdp.evaluate('Object.keys(__pedal.store)') if cdp.evaluate(f'__pedal.store[{k}].scenes') == '10000000')
    cdp.evaluate(f'void loadPreset({home})')
    page.wait(f'curPreset === {home} && S.snap === 0 && ' + quiet, 'a preset with one scene', 20)
    state('saved', f'Saved in {slot(home)}', ['Save as…'])
    disks = cdp.evaluate('[...document.querySelectorAll("#snapSave, #pList [data-a=s]")].filter(e => e.offsetParent).length')
    require(disks == 0, f'{disks} disks are still shown')
    # a change, and back
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate('void addFx("boost")')
    page.wait('edCount() > 0 && ' + quiet, 'a change')
    state('a block added', f'Not saved · changes in {slot(home)}, for all its scenes', ['Discard', 'Save as…', f'Save to {slot(home)}'])
    require(cdp.evaluate('!!document.querySelector("#pList .pslot.cur.hrchg")') or cdp.evaluate(f'bank !== {home // 3}'), 'the row does not show it')
    cdp.screenshot(output / 'save-changed.png')
    cdp.click('#saveDiscard')
    dialog('Discard changes')
    button('Discard')
    state('discarded', f'Saved in {slot(home)}', ['Save as…'])
    require(not sent(n), f'a discarded change wrote {sent(n)}')
    # a knob is of the scene
    cdp.evaluate('void toggle(fsBlks()[0].id)')
    page.wait('edCount() > 0 && ' + quiet, 'a block switched')
    state('a block switched', f'Not saved · changes in scene 1 of {slot(home)}', ['Discard', 'Save as…', f'Save to {slot(home)}'])
    cdp.click('#saveDiscard')
    dialog('Discard changes')
    button('Discard')
    state('switched back', f'Saved in {slot(home)}', ['Save as…'])
    # a change saved with the keyboard
    blocks = cdp.evaluate(f'__pedal.store[{home}].chain.Q.length')
    cdp.evaluate('void addFx("boost")')
    page.wait('edCount() > 0 && ' + quiet, 'a change')
    n = len(cdp.evaluate('__pedal.sent'))
    # not under a panel that covers the line
    cdp.evaluate('document.getElementById("fsm").classList.add("on"); document.dispatchEvent(new KeyboardEvent("keydown", {key: "s", ctrlKey: true, bubbles: true, cancelable: true}))')
    time.sleep(0.8)
    require(not sent(n) and cdp.evaluate('edCount()') > 0, 'Ctrl+S saved under a panel')
    cdp.evaluate('document.getElementById("fsm").classList.remove("on")')
    cdp.evaluate('document.dispatchEvent(new KeyboardEvent("keydown", {key: "s", ctrlKey: true, bubbles: true, cancelable: true}))')
    page.wait(f'__pedal.store[{home}].chain.Q.length === {blocks + 1} && edCount() === 0', 'Ctrl+S', 15)
    state('saved again', f'Saved in {slot(home)}', ['Save as…'])
    require(sent(n) == ['SNAPSAVE 0'], f'Ctrl+S wrote {sent(n)}')
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate('document.dispatchEvent(new KeyboardEvent("keydown", {key: "s", ctrlKey: true, bubbles: true, cancelable: true}))')
    time.sleep(0.8)
    require(not sent(n) and not cdp.evaluate('!!document.querySelector(".mdlg")'), 'Ctrl+S with nothing to save did something')
    # a copy, with a name, in the first empty slot; then over a preset, answered no
    other = cdp.evaluate(f'JSON.stringify(__pedal.store[{home}])')
    free = next(k for k in [*range(home, 32), *range(home)] if not cdp.evaluate(f'!!__pedal.store[{k}]'))
    cdp.click('#hrSaveAs')
    dialog('Save this preset')
    require(cdp.evaluate('+document.querySelector(".mdlg select").value') == free, f"the slot offered is {cdp.evaluate('document.querySelector(`.mdlg select`).value')}, not {free}")
    cdp.screenshot(output / 'save-as.png')
    cdp.evaluate('document.querySelector(".mdlg input").value = "Copia \u00e8 mia"')
    button('Save')
    page.wait(f'!!__pedal.store[{free}] && curPreset === {free} && ' + quiet, 'the copy', 20)
    require(cdp.evaluate(f'__pedal.presets[{free}]') == 'Copia e mia' and cdp.evaluate(f'JSON.stringify(__pedal.store[{home}])') == other, 'the copy, or the original')
    state('copied', f'Saved in {slot(free)}', ['Save as…'])
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.click('#hrSaveAs')
    dialog('Save this preset')
    cdp.evaluate(f'(() => {{ const s = document.querySelector(".mdlg select"); s.value = "{home}"; s.onchange(); }})()')
    require('Replaces' in cdp.evaluate('document.querySelector(".mdlg").innerText'), 'it does not say what is replaced')
    button('Save')
    dialog('Overwrite preset')
    button('Cancel')
    state('not overwritten', f'Saved in {slot(free)}', ['Save as…'])
    require(not sent(n) and not cdp.evaluate('S.pendName') and 'COPIA E MIA' in cdp.evaluate('document.getElementById("presetLbl").innerText').upper(), 'a save answered no')
    # a new preset without a slot: Save asks for the name and the slot
    cdp.evaluate('void newPedalboard()')
    dialog('Start a new preset')
    button('Start new')
    page.wait('curPreset === -1 && ' + quiet, 'a new preset', 20)
    state('new', 'Not saved · new preset, without a slot yet', ['Save to…'])
    require('NEW PRESET' in cdp.evaluate('document.getElementById("presetLbl").innerText').upper(), 'the title of a new preset')
    cdp.evaluate('void addFx("gate")')
    page.wait('__pedal.chain.Q.length === 1 && ' + quiet, 'a block')
    cdp.click('#saveGo')
    dialog('Save this preset')
    button('Cancel')
    state('new, not saved', 'Not saved · new preset, without a slot yet', ['Save to…'])
    require(cdp.evaluate('curPreset') == -1, 'a cancelled save chose a preset')
    cdp.click('#saveGo')
    dialog('Save this preset')
    second = int(cdp.evaluate('document.querySelector(".mdlg select").value'))
    require(not cdp.evaluate(f'!!__pedal.store[{second}]'), 'the slot offered is not empty')
    button('Save')
    answer = time.monotonic() + 20
    while not cdp.evaluate(f'!!__pedal.store[{second}] && {quiet}'):                         # the question of the capture that plays, if it is asked
        require(time.monotonic() < answer, 'a new preset is not saved')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    require(cdp.evaluate(f'__pedal.presets[{second}]') == f'Preset {slot(second)}', f"the name of a preset without one: {cdp.evaluate(f'__pedal.presets[{second}]')}")
    state('new, saved', f'Saved in {slot(second)}', ['Save as…'])
    # a new preset for a slot: its row shows it, Save writes there
    third = next(k for k in range(29, 0, -1) if not cdp.evaluate(f'!!__pedal.store[{k}]'))
    cdp.evaluate(f'bank = {third // 3}; void newPedalboard({third})')
    dialog('Start a new preset')
    button('Start new')
    page.wait(f'curPreset === -1 && hrSlot === {third} && ' + quiet, 'a new preset for a slot', 20)
    state('new for a slot', f'Not saved · new preset for {slot(third)}', ['Other slot…', f'Save to {slot(third)}'])
    require(cdp.evaluate(f'/New preset/.test(document.querySelector("#pList [data-preset=\'{third}\']").innerText)'), 'the row of the new preset')
    cdp.screenshot(output / 'save-new.png')
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate(f'document.querySelector("#pList [data-preset=\'{third}\'] .n").click()')
    time.sleep(0.8)
    require(not cdp.evaluate('!!document.querySelector(".mdlg")') and not sent(n), 'a click on the row of the new preset starts it again')
    cdp.click('#saveGo')
    answer = time.monotonic() + 20
    while not cdp.evaluate(f'!!__pedal.store[{third}] && {quiet}'):
        require(time.monotonic() < answer, 'a new preset for a slot is not saved')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    state('saved in its slot', f'Saved in {slot(third)}', ['Save as…'])
    # a footswitch that loads another preset: the line follows
    cdp.evaluate(f'__pedal.press({home})')
    page.wait(f'curPreset === {home}', 'the footswitch', 20)
    state('after a footswitch', f'Saved in {slot(home)}', ['Save as…'])
    cdp.evaluate(f'void (async () => {{ for (const k of [{free}, {second}, {third}]) await Pedal.cmd("PDEL " + k, "PDEL"); await loadPresets(); window.__cleaned = true; }})()')
    page.wait('window.__cleaned === true && ' + quiet, 'the presets of this step taken away', 20)
    said = cdp.evaluate(TOASTS + '.map(e => e.innerText)')
    require(not any('Couldn' in x or 'outside' in x or 'unavailable' in x for x in said), f'the saving complained: {said}')
    return out


def eight_scenes(page, output):
    """Eight scenes: the tabs that are shown, one to add until there are eight, their names, a scene taken away in the middle, a file with eight and back, the groups of
    the switches, and a preset without room for another."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !hrSaving && !Pedal.busy'
    tabs = '[...document.querySelectorAll("#snaps .snap")].map(e => [e.dataset.snap, e.classList.contains("vacio") ? "add" : "scene", Math.round(e.getBoundingClientRect().width)])'
    free = next(k for k in range(29, 0, -1) if not cdp.evaluate(f'!!__pedal.store[{k}]'))
    home = next(int(k) for k in cdp.evaluate('Object.keys(__pedal.store)') if cdp.evaluate(f'__pedal.store[{k}].scenes') == '10000000')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate(f'void loadPreset({home})')
    page.wait(f'curPreset === {home} && ' + quiet, 'a preset with one scene', 20)
    cdp.evaluate(f'S.pendName = "Eight"; void savePreset({free})')
    page.wait(f'!!__pedal.store[{free}] && curPreset === {free} && ' + quiet, 'its copy', 20)
    out = {'tabs': [[t[:2] for t in cdp.evaluate(tabs)]]}
    for k in range(1, 8):
        cdp.click(f'#snaps .snap[data-snap="{k}"]')
        page.wait(f'__pedal.scenes === "{("1" * (k + 1)).ljust(8, "0")}" && S.snap === {k} && ' + quiet, f'scene {k + 1}', 15)
        time.sleep(0.3)
        out['tabs'].append([t[:2] for t in cdp.evaluate(tabs)])
    want = [[[str(i), 'scene'] for i in range(n)] + ([[str(n), 'add']] if n < 8 else []) for n in range(1, 9)]
    require(out['tabs'] == want, f"the tabs: {out['tabs']}")
    for k, name in ((0, 'Clean'), (4, 'Crunch'), (7, 'Solo lead')):
        cdp.evaluate(f'void renameSnap({k}, "{name}")')
        page.wait(f'__pedal.names[{k}] === "{name}" && S.snapNames[{k}] === "{name}" && ' + quiet, name, 15)
    shown = cdp.evaluate(tabs)
    wide = cdp.evaluate('(() => { const a = document.getElementById("snaps").getBoundingClientRect(), b = document.getElementById("hrNameS").getBoundingClientRect(); return [a.right, b.right, innerWidth, document.documentElement.scrollWidth]; })()')
    require(len(shown) == 8 and min(t[2] for t in shown) >= 44 and wide[1] <= wide[2] and wide[3] <= wide[2] + 1, f'eight tabs do not fit: {shown}, {wide}')
    name = cdp.evaluate('(() => { const e = document.getElementById("presetLbl"), s = e.querySelector("span"); return [e.innerText, s.scrollWidth, s.clientWidth]; })()')
    require('EIGHT' in name[0].upper() and name[1] <= name[2] + 1, f'the name of the preset has no room: {name}')
    cut = cdp.evaluate('[...document.querySelectorAll("#snaps .snap")].map(e => { const n = e.querySelector(".snn").getBoundingClientRect(), t = e.getBoundingClientRect(); return [e.querySelector(".snn").textContent, n.width > 4 && n.left >= t.left && n.right <= t.right, e.querySelector(".snl").scrollWidth <= e.querySelector(".snl").clientWidth + 1]; })')
    require([c[0] for c in cut] == [str(k) for k in range(1, 9)] and all(c[1] and c[2] for c in cut), f'the number of a scene is hidden: {cut}')
    cdp.screenshot(output / 'eight-scenes.png')
    require('8 scenes' in cdp.evaluate(f'(() => {{ bank = {free // 3}; renderPresets(); return document.querySelector("#pList [data-preset=\'{free}\']").innerText; }})()'), 'the list does not say how many')
    cdp.click('#snaps .snap[data-snap="5"]')
    page.wait('__pedal.scene === 5 && S.snap === 5 && ' + quiet, 'the sixth scene', 15)
    # the switches: in Scenes the taps of the stage are the group that the pedal says
    for f in range(3):
        cdp.evaluate(f'void Pedal.cmd("FSA {f} 0 1 {f} 255", "FSA end")')
    cdp.evaluate('__pedal.layout = "custom"; __pedal.bank = 2; void (async () => { for (const c of ["FSA 0 1 4 0 255", "FSA 1 1 0 0 255", "FSA 2 1 3 0 255", "FSA 3 0 0 0 255", "FSA 3 1 0 0 255"]) await Pedal.cmd(c, "FSA end"); '
                 'fmApply(parseFsMode((await Pedal.cmd("FSMODE", "FSMODE"))[0])); await fsLoad(); window.__fs = true; })()')
    page.wait('window.__fs === true && hrSetup() === "snaps" && ' + quiet, 'Scenes on the switches', 20)
    out['group'] = cdp.evaluate('[0, 1, 2].map(f => hrScene(f))')
    out['stage'] = cdp.evaluate('[0, 1, 2].map(f => stAct(fsTab[f][0]).big)')
    require(out['group'] == [3, 4, 5] and out['stage'] == ['Scene 4', 'Crunch', 'Scene 6'], f"the group of the switches: {out['group']}, {out['stage']}")
    cdp.evaluate('__pedal.layout = "factory"; __pedal.bank = 1; void Pedal.cmd("FSMODE", "FSMODE").then(r => fmApply(parseFsMode(r[0])))')
    page.wait('S.fm.layout === 0 && hrScene(1) === 1', 'the factory layout', 10)
    # one in the middle is taken away: its tab is the one to add
    cdp.evaluate('void delSnap(2)')
    page.wait('/Delete/i.test(document.querySelector(".mdlg")?.innerText || "")', 'the question', 10)
    cdp.evaluate('document.querySelector(".mdlg .mdlg-ok").click()')
    page.wait('__pedal.scenes === "11011111" && ' + quiet, 'a scene taken away', 15)
    time.sleep(0.4)
    require([t[:2] for t in cdp.evaluate(tabs)][2] == ['2', 'add'] and len(cdp.evaluate(tabs)) == 8, f'the tabs after it: {cdp.evaluate(tabs)}')
    cdp.click('#snaps .snap[data-snap="2"]')
    page.wait('__pedal.scenes === "11111111" && S.snap === 2 && ' + quiet, 'and made again', 15)
    # a file with eight, and back
    cdp.evaluate('window.__files = []; pioSaveFile = async (name, text) => { __files.push([name, text]); return "file"; }; void pioExport(false)')
    end = time.monotonic() + 60
    while not cdp.evaluate('__files.length === 1'):
        require(time.monotonic() < end, 'the export with eight scenes does not end')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    page.wait(quiet, 'the end of the export', 20)
    sound = json.loads(cdp.evaluate('__files[0][1]'))['presets'][0]['sound']
    require([s['index'] for s in sound['scenes']] == list(range(8)) and [s['name'] for s in sound['scenes']][4] == 'Crunch', f"the scenes of the file: {[s['index'] for s in sound['scenes']]}")
    require(cdp.evaluate('__pedal.scene') == 2, 'the scene after the export')
    cdp.evaluate('window.__back = undefined; void pioImport(__files[0][1]).then(v => { window.__back = v; })')
    end = time.monotonic() + 60
    while cdp.evaluate('window.__back === undefined'):
        require(time.monotonic() < end, 'the import with eight scenes does not end')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    page.wait('!document.querySelector(".mdlg") && ' + quiet, 'the end of the import', 20)
    require(cdp.evaluate('__pedal.scenes') == '11111111' and cdp.evaluate('__pedal.names[7]') == 'Solo lead', f"the import: {cdp.evaluate('__pedal.scenes')}, {cdp.evaluate('__pedal.names')}")
    # no room for another: said in words, and nothing changes
    cdp.evaluate(f'void loadPreset({home})')
    page.wait(f'curPreset === {home} && ' + quiet, 'the first preset', 20)
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.noRoom = true')
    cdp.click('#snaps .snap[data-snap="1"]')
    page.wait(TOASTS + '.some(e => /no room for this scene/i.test(e.innerText))', 'what is said without room', 10)
    require(cdp.evaluate('__pedal.scenes') == '10000000' and not cdp.evaluate(TOASTS + '.some(e => /ERR/.test(e.innerText))'), 'a scene without room')
    cdp.evaluate(f'__pedal.noRoom = false; void (async () => {{ await Pedal.cmd("PDEL {free}", "PDEL"); await loadPresets(); window.__cleared8 = true; }})()')
    page.wait('window.__cleared8 === true && ' + quiet, 'the preset of this step taken away', 20)
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    return out


def import_all(page, output):
    """The file of all presets comes back at once, each in its slot: one that was deleted, one that was changed, one that is in the way. A footswitch
    pressed in the middle stops it, and nothing is saved over a slot by mistake."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !Pedal.busy'
    text = 'window.__files[1][1]'
    doc = json.loads(cdp.evaluate(text))
    slots = [(int(p['meta']['slot'][:-1]) - 1) * 3 + 'ABC'.index(p['meta']['slot'][-1]) for p in doc['presets']]
    require(len(slots) > 1 and len(set(slots)) == len(slots), f'the slots of the file: {slots}')
    state = '(ks => JSON.stringify(ks.map(k => { const s = __pedal.store[k]; return s && [__pedal.presets[k], s.scenes, s.names, s.ampeq, [...s.chain.P, ...s.chain.Q].map(x => [x.type, x.on, x.p])]; })))'
    want = cdp.evaluate(f'{state}({json.dumps(slots)})')
    others = [int(k) for k in cdp.evaluate('Object.keys(__pedal.store)') if int(k) not in slots]
    require(others, 'no preset beside those of the file')
    before = cdp.evaluate(f'{state}({json.dumps(others)})')
    out = {'slots': slots, 'others': others}

    def run():
        """Import all, with yes to each question."""
        cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
        cdp.evaluate('window.__said = []; if (!window.__toast) { window.__toast = toast; toast = (m, ...more) => { __said.push(String(m)); return __toast(m, ...more); }; }')
        cdp.evaluate('window.__all = undefined; void pioImport(' + text + ').then(v => { window.__all = v; })')
        deadline = time.monotonic() + 90
        while cdp.evaluate('window.__all === undefined'):
            require(time.monotonic() < deadline, f"the import of all does not end: {cdp.evaluate(TOASTS + '.map(e => e.innerText)')}, {cdp.evaluate('document.querySelector(`.mdlg`)?.innerText')}")
            shown = cdp.evaluate('document.querySelector(".mdlg")?.innerText || ""')
            if shown:
                if 'REPLACED' in shown.upper() and not out.get('picture'):
                    out['picture'] = cdp.screenshot(output / 'import-all.png')['path']
                if not out.get('asked') or shown not in out['asked']:
                    out.setdefault('asked', []).append(shown)
                cdp.evaluate('(document.querySelector(".mdlg .mdlg-ok") || [...document.querySelectorAll(".mdlg button")].find(b => /All of them/.test(b.innerText)))?.click()')
            time.sleep(0.15)
        page.wait('!document.querySelector(".mdlg") && ' + quiet, 'the end of the import of all', 30)
        return cdp.evaluate('__said')

    # one is gone, one is something else
    cdp.evaluate(f'void (async () => {{ await Pedal.cmd("PDEL {slots[0]}", "PDEL"); const s = __pedal.store[{slots[1]}]; s.chain.Q = []; s.scenes = "10000000"; __pedal.presets[{slots[1]}] = "Other"; '
                 f'await loadPresets(); window.__gone = true; }})()')
    page.wait('window.__gone === true && ' + quiet, 'a deleted preset', 20)
    said = run()
    asked = ' | '.join(out['asked']).upper()
    require('PRESETS IN THIS FILE' in asked and f'IMPORT {len(slots)} PRESETS?' in asked and '"OTHER"' in asked, f'the questions: {asked}')
    have = cdp.evaluate(f'{state}({json.dumps(slots)})')
    require(have == want, f'the presets are not what the file has: {have}, {want}')
    require(cdp.evaluate(f'{state}({json.dumps(others)})') == before, 'another preset was changed')
    require(any(f'{len(slots)} presets imported' in x for x in said) and not any('outside' in x or 'Couldn' in x or 'stopped' in x for x in said), f'the import of all: {said}')
    require(cdp.evaluate('curPreset') == slots[0] and not cdp.evaluate('S.pendName'), 'the first of them is not the one that plays')
    # with a footswitch in the middle: the first is there, the second is not saved over
    saved = cdp.evaluate('__pedal.sent.filter(c => c.startsWith("PSAVE")).length')
    cdp.evaluate('(() => { let saves = 0; __pedal.hook = line => { if (line.startsWith("PSAVE")) saves++; '
                 f'if (saves === 1 && line.startsWith("FXA")) {{ __pedal.hook = null; __pedal.press({others[0]}); }} }}; }})()')
    said = run()
    require(cdp.evaluate('__pedal.hook === null'), 'the footswitch was not pressed')
    require(any('1 of' in x and 'another preset was chosen' in x for x in said), f'a footswitch in the middle: {said}')
    require(cdp.evaluate(f'{state}({json.dumps(slots)})') == want and cdp.evaluate(f'{state}({json.dumps(others)})') == before, 'a preset was saved over by mistake')
    require(cdp.evaluate('__pedal.sent.filter(c => c.startsWith("PSAVE")).length') == saved + 1, 'a preset was saved after the footswitch')
    return out


def backup(page, output):
    """Everything in one file and back: what is in it, that nothing is changed by making it; each thing in its place again, with what is there already not sent
    twice, and the rest kept or erased; the backup before a restore; a damaged file, a damaged part, a footswitch in the middle, and what is no backup."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !hrBook.busy && !hrSaving && !Pedal.busy'
    kept = ('(() => { const p = __pedal, c = x => [x.name, x.trim || 0, x.gain || 0, x.fs || 0, Array.from(x.data).join()]; return JSON.stringify({'
            'presets: Object.fromEntries(Object.entries(p.store).map(([k, s]) => [k, [p.presets[k], s.scenes, s.names.filter((x, i) => s.scenes[i] === "1"), s.ampeq, s.gain, s.bpm, [...s.chain.P, ...s.chain.Q].map(x => [x.type, x.on, x.p])]])),'
            'captures: Object.fromEntries(Object.entries(p.caps).map(([k, x]) => [k, c(x)])), irs: Object.fromEntries(Object.entries(p.irs).map(([k, x]) => [k, c(x)])),'
            'settings: [p.globals.geq, p.globals.hpf, p.globals.lim, p.globals.spill, p.globals.spur, p.fsa, p.press_bits, p.layout, p.leds, p.light, p.midi.set, p.hrset]}); })()')
    state = lambda: json.loads(cdp.evaluate(kept))
    sent = lambda n, *words: [c for c in cdp.evaluate('__pedal.sent')[n:] if c.split(' ')[0] in words]
    count = lambda: cdp.evaluate('__pedal.sent.length')
    out = {}

    def talk(start, answers, what, seconds=120):
        """Starts something and answers its dialogs by their titles: 'ok', 'cancel', or the boxes to tick. What was said and asked."""
        cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
        cdp.evaluate('window.__said = []; if (!window.__toast) { window.__toast = toast; toast = (m, ...more) => { __said.push(String(m)); return __toast(m, ...more); }; }')
        cdp.evaluate('window.__over = undefined; void Promise.resolve(' + start + ').then(v => { window.__over = v; }, e => { window.__over = "threw " + e; })')
        asked, deadline = [], time.monotonic() + seconds
        while cdp.evaluate('window.__over === undefined'):
            require(time.monotonic() < deadline, f'{what} does not end: {asked}')
            shown = cdp.evaluate('document.querySelector(".mdlg")?.innerText || ""')
            if shown:
                asked.append(shown)
                answer = next((a for k, a in answers.items() if k.upper() in shown.upper()), 'ok')
                if isinstance(answer, dict):
                    cdp.evaluate('(want => { for (const l of document.querySelectorAll(".mdlg .mdlg-chk")) for (const [k, v] of Object.entries(want)) if (l.innerText.includes(k)) l.querySelector("input").checked = v; })(' + json.dumps(answer) + ')')
                    if 'form' not in out:
                        out['form'] = cdp.screenshot(output / 'restore-form.png')['path']
                cdp.evaluate('(document.querySelector(".mdlg .mdlg-cancel") && ' + json.dumps(answer == 'cancel') + ' ? document.querySelector(".mdlg .mdlg-cancel") : document.querySelector(".mdlg .mdlg-ok"))?.click()')
                page.wait(f'(document.querySelector(".mdlg")?.innerText || "") !== {json.dumps(shown)}', 'the answered question', 15)
            time.sleep(0.1)
        page.wait('!document.querySelector(".mdlg") && ' + quiet, f'the end of {what}', 40)
        return cdp.evaluate('__said'), asked, cdp.evaluate('window.__over')

    page.wait(quiet, 'a quiet page', 30)
    cdp.evaluate('window.__files = []; pioSaveFile = async (name, text) => { __files.push([name, text]); return "file"; };')
    slots = sorted(int(k) for k in cdp.evaluate('Object.keys(__pedal.store)'))
    require(len(slots) >= 2, f'the presets: {slots}')
    free = next(n for n in range(30) if n not in slots)
    cdp.evaluate(f'void loadPreset({slots[0]})')
    page.wait(f'curPreset === {slots[0]} && ' + quiet, 'a preset', 20)
    # two captures at the ends, one that is not whole, two cabs, and settings that are not the first ones
    cdp.evaluate("""(() => { const p = __pedal, nam = k => { const d = new Uint8Array(4892); d.set([65, 50, 76, 49]); for (let i = 4; i < d.length; i++) d[i] = (i * k) & 255; return d; };
        const ir = k => { const d = new Uint8Array(2048); for (let i = 0; i < d.length; i++) d[i] = (i * k) & 255; return d; };
        p.caps = {0: {data: nam(3), trim: -2.5, name: "Clean amp"}, 9: {data: new Uint8Array(4892), trim: 0, name: "Broken"}, 14: {data: nam(7), trim: 0, name: "Lead amp"}}; p.cap = p.caps[0]; p.cap_slot = 0;
        p.irs = {0: {n: 1024, data: ir(5), gain: -300, fs: 48, name: "Cab one"}, 7: {n: 1024, data: ir(9), gain: 0, fs: 24, name: "Cab last"}}; p.ir_slot = 0; p.ir = p.irs[0];
        p.fsa[2][1] = [7, 3, 255]; p.press_bits = [1, 0, 1, 1]; p.leds[1] = ["ff0000", "200000"]; p.light.bright = "60"; p.hrset = {press: 1, lpf: 6500, trim: -6}; })()""")
    for line, word in (('GEQ 2 5', 'GEQ'), ('HPF 80', 'HPF'), ('LIM 1 -6 250', 'LIM '), ('SPILL 0', 'SPILL')):
        cdp.evaluate(f'window.__set = false; void Pedal.cmd("{word.strip()}", "{word}").then(() => Pedal.cmd("{line}", "{word}")).then(() => {{ window.__set = true; }})')
        page.wait('window.__set === true && ' + quiet, line, 15)

    # ---- the backup: what cannot be read is said, the rest is in the file, and the pedal is as before
    n, before = count(), state()
    said, asked, over = talk('hrBackup()', {}, 'the backup with a broken capture')
    require(over is True and any('"Broken"' in x and 'NOT IN THE FILE' in x.upper() for x in asked), f'a capture that is not whole: {asked}')
    cdp.evaluate('delete __pedal.caps[9]')
    before = state()
    cdp.evaluate('__files.length = 0')
    n = count()
    said, asked, over = talk('hrBackup()', {}, 'the backup')
    require(over is True and not asked and any('presets' in x and '2 captures' in x and '2 cabs' in x for x in said), f'the backup: {said}, {asked}')
    require(state() == before, 'the backup changed the pedal')
    require(cdp.evaluate('curPreset') == slots[0] and cdp.evaluate('__pedal.current') == slots[0], 'another preset plays after the backup')
    require(not sent(n, 'PSAVE', 'PDEL', 'CSAVE', 'ISAVE', 'GSAVE', 'CDEL', 'IDEL', 'FXA', 'FXP', 'SNAPSAVE', 'LDBEGIN', 'IRBEGIN', 'CTRIM', 'PNEW'), 'the backup wrote to the pedal')
    file, text = cdp.evaluate('__files[0]')
    doc = json.loads(text)
    out['file'], out['bytes'] = file, len(text)
    require(re.fullmatch(r'HyperRig backup \d{4}-\d\d-\d\d\.hyperrig\.json', file) and doc['kind'] == 'backup' and [x['slot'] for x in doc['backup']['captures']] == [0, 14] and
            [x['slot'] for x in doc['backup']['irs']] == [0, 7] and len(doc['presets']) == len(slots), f"the file: {file}, {doc['backup']}")
    settings = doc['backup']['settings']
    require(settings['eq'] == [0, 0, 5, 0, 0] and settings['high_pass_hz'] == 80 and settings['limiter'] == {'on': True, 'threshold': -6, 'release': 250} and settings['tails'] is False and
            settings['switches'][2][1] == [7, 3, 255] and settings['press'] == [1, 0, 1, 1] and settings['switch_lights'][1] == ['ff0000', '200000'] and settings['light']['bright'] == '60' and
            settings['low_pass_hz'] == 6500 and settings['presets_on_press'] is True and settings['input_trim_db'] == -6 and len(settings) == 15, f'the settings in the file: {settings}')

    # ---- and back, on a pedal that went on: a preset gone, one changed, one more; captures, cabs and settings likewise
    def spoil():
        cdp.evaluate(f"""(() => {{ const p = __pedal, s = p.store, copy = x => JSON.parse(JSON.stringify(x)); s[{free}] = copy(s[{slots[0]}]); p.presets[{free}] = "Newer";
            delete s[{slots[1]}]; delete p.presets[{slots[1]}]; s[{slots[0]}].chain.Q = []; s[{slots[0]}].chain.P = []; s[{slots[0]}].scenes = "1" + "0".repeat(s[{slots[0]}].scenes.length - 1); p.presets[{slots[0]}] = "Spoilt";
            p.caps[0] = {{...p.caps[0], trim: 1}}; delete p.caps[14]; const d = p.caps[0].data.slice(); d[100] ^= 1; p.caps[5] = {{data: d, trim: 0, name: "Newer amp"}}; p.cap = p.caps[0]; p.cap_slot = 0;
            p.irs[7] = {{...p.irs[0], name: "Other cab"}}; p.irs[2] = {{...p.irs[0], name: "Newer cab"}}; p.globals.geq = [1, 1, 1, 1, 1]; p.globals.hpf = 0; p.globals.lim = {{on: 0, thr: -10, rel: 100}}; p.globals.spill = 1;
            p.fsa[2][1] = [0, 0, 255]; p.press_bits = [1, 1, 1, 1]; p.leds[1] = null; p.light.bright = "100"; p.hrset = {{press: 0, lpf: 0, trim: 0}}; window.__spoilt = false; void loadPresets().then(() => {{ window.__spoilt = true; }}); }})()""")
        page.wait('window.__spoilt === true && ' + quiet, 'a pedal that went on', 20)
    spoil()
    n, kept_before = count(), cdp.evaluate('__pedal.saved_settings')
    said, asked, over = talk('pioImport(__files[0][1])', {'Restore this backup': {'Back up the pedal': False, 'Erase': False}}, 'the restore')
    form = asked[0].upper()
    require(len(asked) == 1 and all(x in form for x in (f'{len(slots)} PRESETS', '2 CAPTURES AND 2 CABS', 'SETTINGS', 'BACK UP THE PEDAL', 'ERASE')), f'the question: {asked}')
    require(over is True, f'the restore: {said}, {over}')
    now = state()
    require({k: now['presets'][str(k)] for k in slots} == {k: before['presets'][str(k)] for k in slots}, f"presets: {now['presets']}, {before['presets']}")
    require(all(now['captures'][k] == v for k, v in before['captures'].items()) and all(now['irs'][k] == v for k, v in before['irs'].items()), 'a capture or a cab is not as it was')
    require(now['settings'] == before['settings'], f"settings: {now['settings']}, {before['settings']}")
    require(str(free) in now['presets'] and '5' in now['captures'] and '2' in now['irs'], 'something that is not in the backup was erased')
    require(cdp.evaluate('__pedal.saved_settings') == kept_before + 1, 'the settings were not kept')
    require(len(sent(n, 'CSAVE')) == 2 and len(sent(n, 'ISAVE')) == 1, f"sent: {sent(n, 'CSAVE', 'ISAVE')}")
    # once more, with the rest erased: nothing is sent twice, and the pedal is what it was
    n = count()
    said, asked, over = talk('pioImport(__files[0][1])', {'Restore this backup': {'Back up the pedal': False, 'Erase': True}}, 'the restore that erases')
    now = state()
    require(over is True and now == before, f'the pedal after a restore that erases: {said}, {over}')
    require(not sent(n, 'CSAVE', 'ISAVE', 'LDBEGIN', 'IRBEGIN') and sorted(sent(n, 'PDEL', 'CDEL', 'IDEL')) == sorted([f'PDEL {free}', 'CDEL 5', 'IDEL 2']), f"erased: {sent(n, 'PDEL', 'CDEL', 'IDEL', 'CSAVE', 'ISAVE')}")
    out['said'] = said
    # one part alone
    spoil()
    n, was = count(), state()
    talk('pioImport(__files[0][1])', {'Restore this backup': {'Back up the pedal': False, 'presets': False, 'captures': False}}, 'the settings alone')
    now = state()
    require(now['settings'] == before['settings'] and (now['presets'], now['captures'], now['irs']) == (was['presets'], was['captures'], was['irs']), 'the settings alone')
    # the backup before it, and no at the question after it: the pedal as it is now is in the file, and nothing is changed
    was, n = state(), count()
    said, asked, over = talk('pioImport(__files[0][1])', {'Restore this backup': {'Back up the pedal': True}, 'Restore now': 'cancel'}, 'the backup before a restore')
    require(over is False and len(cdp.evaluate('__files.map(f => f[0])')) == 2 and state() == was and any('RESTORE NOW?' in x.upper() for x in asked), f'the backup before a restore: {asked}, {over}')
    require(sorted(x['slot'] for x in json.loads(cdp.evaluate('__files[1][1]'))['backup']['captures']) == sorted(int(k) for k in was['captures']), 'the second file')
    said, asked, over = talk('pioImport(__files[0][1])', {'Restore this backup': 'cancel'}, 'no restore')
    require(over is False and state() == was, 'a restore that was answered no')
    # a damaged capture is left out and said; a footswitch in the middle stops it; what is no backup is refused
    doc['attachments']['cap14']['data'] = 'AAAA' + doc['attachments']['cap14']['data'][4:]
    cdp.evaluate('window.__damaged = ' + json.dumps(json.dumps(doc)))
    said, asked, over = talk('hrRestore(__damaged)', {'Restore this backup': {'Back up the pedal': False, 'presets': False, 'Settings': False}}, 'a damaged capture')
    require('"LEAD AMP" IS DAMAGED AND LEFT OUT' in asked[0].upper() and '14' not in state()['captures'], f'a damaged capture: {asked}')
    others = {k: v for k, v in state()['presets'].items() if int(k) not in slots}
    cdp.evaluate('(() => { let saves = 0; __pedal.hook = line => { if (line.startsWith("PSAVE")) saves++; '
                 f'if (saves === 1 && line.startsWith("FXA")) {{ __pedal.hook = null; __pedal.press({free}); }} }}; }})()')
    saves = len(sent(0, 'PSAVE'))
    said, asked, over = talk('hrRestore(__files[0][1])', {'Restore this backup': {'Back up the pedal': False, 'captures': False, 'Settings': False}}, 'a footswitch in the middle')
    require(cdp.evaluate('__pedal.hook === null'), 'the footswitch was not pressed')
    require(over is False and any('stopped' in x and 'another preset was chosen' in x for x in said), f'a footswitch in the middle: {said}, {over}')
    require(len(sent(0, 'PSAVE')) == saves + 1 and {k: v for k, v in state()['presets'].items() if int(k) not in slots} == others, 'a preset was saved over by mistake')
    for bad in ('{}', json.dumps({**doc, 'backup': {'version': 2}}), json.dumps({k: v for k, v in doc.items() if k != 'backup'})):
        n = count()
        cdp.evaluate('window.__bad = ' + json.dumps(bad))
        said, asked, over = talk('hrRestore(__bad)', {}, 'what is no backup')
        require(over is False and not asked and any('backup' in x for x in said) and not sent(n, 'PNEW', 'PSAVE', 'LDBEGIN'), f'what is no backup: {said}, {asked}')
    # while a sound is tried, and without a pedal, it says so
    cdp.evaluate('window.__try = globalThis.hrTry; globalThis.hrTry = {on: true, muted: false, state: "off"}')
    said, asked, over = talk('hrBackup()', {}, 'a backup while a sound is tried')
    cdp.evaluate('globalThis.hrTry = window.__try')
    require(over is False and any('being tried' in x for x in said), f'a backup while a sound is tried: {said}')
    # as it was before the check
    talk('pioImport(__files[0][1])', {'Restore this backup': {'Back up the pedal': False, 'Erase': True}}, 'the last restore')
    require(state() == before, 'the pedal after the last restore')
    return out


def scene_captures(page, output):
    """A capture for each scene: for all scenes or for this one, what is chosen and uploaded then, the scenes and the preset that come and go, a file and back, a
    backup, a capture that is not in the library, and a pedal that does not know the word."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !hrBook.busy && !hrSaving && !Pedal.busy && !capJobs'
    sent = lambda n, *words: [c for c in cdp.evaluate('__pedal.sent')[n:] if c.split(' ')[0] in words]
    count = lambda: cdp.evaluate('__pedal.sent.length')
    seg = '(document.getElementById("hrCapSeg")?.innerText || "").replace(/\\s+/g, " ").trim().toUpperCase()'
    which = '[...document.querySelectorAll("#hrCapSeg button")].findIndex(b => b.classList.contains("on"))'
    now = lambda: cdp.evaluate('[__pedal.cap_slot, S.capSlot, S.model, hrCapMine(), __pedal.snapcap.slice(0, 3), hrCap.own]')
    out = {}

    def panel():
        cdp.evaluate('S.sel = "amp"; render(true)')
        page.wait('document.getElementById("hrCapSeg") && ' + quiet, "the amp's panel", 15)

    def press(i):
        panel()
        cdp.evaluate(f'document.querySelectorAll("#hrCapSeg button")[{i}].click()')
        page.wait(which + f' === {i} && ' + quiet, 'the choice for which scenes', 15)

    page.wait(quiet, 'a quiet page', 30)
    kept = cdp.evaluate('JSON.stringify([Object.keys(__pedal.caps), __pedal.cap_slot])')
    cdp.evaluate("""(() => { const p = __pedal, nam = k => { const d = new Uint8Array(4892); d.set([65, 50, 76, 49]); for (let i = 4; i < d.length; i++) d[i] = (i * k) & 255; return d; };
        window.__asideCaps = [p.caps, p.cap, p.cap_slot, JSON.parse(JSON.stringify([p.store, p.presets]))];
        p.caps = {0: {data: nam(3), trim: 0, name: "Clean amp"}, 1: {data: nam(5), trim: 0, name: "Crunch amp"}, 2: {data: nam(7), trim: -2, name: "Lead amp"}}; p.cap = p.caps[0]; p.cap_slot = 0; p.capOver = 0;
        const s = JSON.parse(JSON.stringify(p.store[Object.keys(p.store)[0]])); Object.assign(s, {scenes: "11100000", scene: 0, names: ["Verse", "Chorus", "Solo", "", "", "", "", ""], ampx: 1}); delete s.snapcap; delete s.c_slot;
        p.store = {3: s}; p.presets = {3: "Three amps"}; p.load(3); window.__put = false; void loadPresets().then(() => loadPreset(3)).then(() => { window.__put = true; }); })()""")
    page.wait('window.__put === true && curPreset === 3 && S.snap === 0 && ' + quiet, 'a preset with three scenes', 25)
    panel()
    require(cdp.evaluate(seg) == 'CAPTURE FOR ALL SCENES THIS SCENE' and cdp.evaluate(which) == 0, f'the choice: {cdp.evaluate(seg)}')
    require(not cdp.evaluate('!!document.querySelector("#editor .ctsame")'), 'the page still says that it is the same in all scenes')
    cdp.screenshot(output / 'scene-capture.png')
    # all scenes: a choice is the preset's, as ever
    n = count()
    cdp.evaluate('void useSlot(true, 1, "Crunch amp")')
    page.wait('__pedal.cap_slot === 1 && ' + quiet, 'a capture for all scenes', 15)
    require(sent(n, 'CLOAD', 'SNAPCAP') == ['CLOAD 1'], f"for all scenes: {sent(n, 'CLOAD', 'SNAPCAP')}")
    cdp.evaluate('void useSlot(true, 0, "Clean amp")')
    page.wait('__pedal.cap_slot === 0 && ' + quiet, 'the first again', 15)
    cdp.evaluate('void loadPreset(3)')
    page.wait('curPreset === 3 && edCount() === 0 && ' + quiet, 'the preset again', 20)
    # this scene
    cdp.evaluate('void goSnap(2)')
    page.wait('S.snap === 2 && ' + quiet, 'the third scene', 15)
    n = count()
    press(1)
    require(sent(n, 'SNAPCAP')[:1] == ['SNAPCAP 2 0'], f"this scene: {sent(n, 'SNAPCAP')}")
    n = count()
    cdp.evaluate('void useSlot(true, 2, "Lead amp")')
    page.wait('__pedal.cap_slot === 2 && S.capSlot === 2 && ' + quiet, 'a capture for this scene', 15)
    require(sent(n, 'CLOAD', 'SNAPCAP')[:1] == ['SNAPCAP 2 2'] and not sent(n, 'CLOAD'), f"for this scene: {sent(n, 'CLOAD', 'SNAPCAP')}")
    text = cdp.evaluate('document.getElementById("saveTxt").innerText')
    require(text.endswith('changes in 2A') and 'Not saved' in text, f'what is said of the change: {text}')
    out['changed'] = text
    n = count()
    cdp.evaluate('void hrSave()')
    page.wait('edCount() === 0 && ' + quiet, 'the saved scene', 20)
    require(sent(n, 'SNAPSAVE', 'PSAVE') == ['SNAPSAVE 2'] and cdp.evaluate('JSON.stringify(__pedal.store[3].snapcap)') == '[-1,-1,2,-1,-1,-1,-1,-1]' and cdp.evaluate('__pedal.store[3].c_slot') == 0,
            f"saved: {sent(n, 'SNAPSAVE', 'PSAVE')}, {cdp.evaluate('[__pedal.store[3].snapcap, __pedal.store[3].c_slot]')}")
    # the scenes and the preset come and go
    seen = []
    for k, slot, name in ((0, 0, 'Clean amp'), (2, 2, 'Lead amp'), (1, 0, 'Clean amp')):
        cdp.evaluate(f'void goSnap({k})')
        page.wait(f'S.snap === {k} && S.capSlot === {slot} && S.model === "{name}" && ' + quiet, f'scene {k + 1} with its capture', 15)
        panel()
        seen.append([k, cdp.evaluate(which), cdp.evaluate('document.querySelector("#editor .ed-head .t").textContent')])
    require(seen == [[0, 0, 'Clean amp'], [2, 1, 'Lead amp'], [1, 0, 'Clean amp']], f'the panel of each scene: {seen}')
    cdp.evaluate('__pedal.press(3)')                      # chosen on the pedal: it starts with the scene it was saved with
    page.wait('S.snap === 2 && S.capSlot === 2 && S.model === "Lead amp" && ' + quiet, 'the preset, chosen on the pedal', 25)
    # a file that is uploaded is for this scene too, and the preset keeps its own
    n = count()
    cdp.evaluate('void uploadCaptures([new File([(() => { const d = new Uint8Array(4892); d.set([65, 50, 76, 49]); d.fill(9, 4); return d; })()], "New lead.a2l")], 5)')
    page.wait('__pedal.caps[5] && __pedal.snapcap[2] === 5 && __pedal.cap_slot === 5 && ' + quiet, 'an upload for this scene', 40)
    require(now()[5] == 0 and sent(n, 'SNAPCAP')[-1:] == ['SNAPCAP 2 5'], f'after the upload: {now()}')
    cdp.evaluate('void loadPreset(3)')
    page.wait('curPreset === 3 && S.capSlot === 2 && edCount() === 0 && ' + quiet, 'the preset again', 20)
    # what is not in the library cannot be a scene's
    cdp.evaluate('void goSnap(1)')
    page.wait('S.snap === 1 && ' + quiet, 'the second scene', 15)
    cdp.evaluate('S.capSlot = -1; window.__said = []; if (!window.__toast) { window.__toast = toast; toast = (m, ...more) => { __said.push(String(m)); return __toast(m, ...more); }; }')
    n = count()
    cdp.evaluate('void hrCapScope(true)')
    page.wait('__said.some(x => /library first/.test(x))', 'what is said of a capture without a place', 10)
    require(not sent(n, 'SNAPCAP'), 'it was sent')
    cdp.evaluate('S.capSlot = 0')
    # to a file and back, with both captures in it
    cdp.evaluate('void loadPreset(3)')
    page.wait('curPreset === 3 && edCount() === 0 && ' + quiet, 'the preset again', 20)
    cdp.evaluate('window.__files = []; pioSaveFile = async (name, text) => { __files.push([name, text]); return "file"; }; void pioExport(false)')
    deadline = time.monotonic() + 60
    while not cdp.evaluate('__files.length'):
        require(time.monotonic() < deadline, 'the export does not end')
        cdp.evaluate('document.querySelectorAll(".mdlg .mdlg-chk input").forEach(c => { c.checked = true; }); document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    page.wait(quiet, 'the end of the export', 20)
    doc = json.loads(cdp.evaluate('__files[0][1]'))
    sound = doc['presets'][0]['sound']
    require(sound['amp']['capture']['name'] == 'Clean amp' and [s.get('capture', {}).get('name') for s in sound['scenes']] == [None, None, 'Lead amp'] and len(doc['attachments']) == 2 and
            sorted(x['name'] for x in doc['presets'][0]['compat']['needs']['captures']) == ['Clean amp', 'Lead amp'], f"the file: {sound['amp']}, {[s.get('capture') for s in sound['scenes']]}, {list(doc['attachments'])}")
    require(cdp.evaluate('[__pedal.cap_slot, S.snap]') == [2, 2], 'another scene is on after the export')
    cdp.evaluate('(() => { const p = __pedal; p.caps = {4: {...p.caps[1]}}; p.cap = p.caps[4]; p.cap_slot = 4; p.capOver = 0; window.__imported = undefined; void pioImport(__files[0][1]).then(v => { window.__imported = v; }); })()')
    deadline = time.monotonic() + 60
    while cdp.evaluate('window.__imported === undefined || !!document.querySelector(".mdlg")'):
        require(time.monotonic() < deadline, 'the import does not end')
        cdp.evaluate('document.querySelector(".mdlg .mdlg-ok")?.click()')
        time.sleep(0.3)
    page.wait(quiet, 'the end of the import', 20)
    got = cdp.evaluate('[__pedal.snapcap.slice(0, 3), __pedal.alone() ? __pedal.capOwn : __pedal.cap_slot, Object.fromEntries(Object.entries(__pedal.caps).map(([k, x]) => [x.name, +k])), __pedal.cap_slot]')
    require(got[0] == [-1, -1, got[2]['Lead amp']] and got[1] == got[2]['Clean amp'] and got[3] == got[2]['Lead amp'], f'the imported preset: {got}')
    # strictly read: a scene's capture is a name and what goes with it
    cleaned = cdp.evaluate('(() => { const d = JSON.parse(__files[0][1]); d.presets[0].sound.scenes[0].capture = {name: "a\\nCDEL 0", bytes: "x", attachment: "../x"}; d.presets[0].sound.scenes[1].capture = 5; '
                           'const r = HyperRigPresetFile.clean(JSON.stringify(d)); return r.presets[0].sound.scenes.map(s => s.capture ? {...s.capture} : null); })()')
    require(cleaned[0] == {'name': 'a CDEL 0'} and cleaned[1] is None and cleaned[2]['name'] == 'Lead amp', f'read strictly: {cleaned}')
    # back to all scenes
    n = count()
    press(0)
    require(sent(n, 'SNAPCAP')[:1] == ['SNAPCAP 2 -1'] and cdp.evaluate('__pedal.cap_slot') == got[2]['Clean amp'], f"all scenes again: {sent(n, 'SNAPCAP')}, {now()}")
    # an older HyperRig: no choice, and the page's own words
    cdp.evaluate('__pedal.noSnapcap = true; void loadSnaps()')
    page.wait('hrCap.of === null && ' + quiet, 'a pedal that does not know it', 10)
    cdp.evaluate('S.sel = "amp"; render(true)')
    page.wait('!!document.querySelector("#editor .ctsame")', "the page's own words", 10)
    require(cdp.evaluate(seg) == '', 'a choice for a pedal without it')
    n = count()
    cdp.evaluate(f'void useSlot(true, {got[2]["Lead amp"]}, "Lead amp")')
    page.wait(quiet, 'a capture on an older one', 15)
    require(sent(n, 'CLOAD') == [f'CLOAD {got[2]["Lead amp"]}'], f"on an older one: {sent(n, 'CLOAD', 'SNAPCAP')}")
    for bad in ('SNAPCAP 8 0', 'SNAPCAP 0 15', 'SNAPCAP 7 0', 'SNAPCAP 0 -2', 'SNAPCAP x'):
        answer = cdp.evaluate(f'Pedal.cmd({json.dumps(bad)}, "SNAPCAP")')[0]
        require(answer.startswith('ERR MINI_APP'), f'{bad} was sent: {answer}')
    cdp.evaluate('''(() => { const p = __pedal; delete p.noSnapcap; [p.caps, p.cap, p.cap_slot] = __asideCaps; [p.store, p.presets] = __asideCaps[3]; p.load(Number(Object.keys(p.store)[0])); [p.caps, p.cap, p.cap_slot] = __asideCaps; p.snapcap = Array(8).fill(-1); p.capOver = 0; window.__put = false;
        void loadPresets().then(() => loadPreset(Number(Object.keys(p.store)[0]))).then(() => { window.__put = true; }); })()''')
    page.wait('window.__put === true && ' + quiet, 'as it was before', 25)
    require(cdp.evaluate('JSON.stringify([Object.keys(__pedal.caps), __pedal.cap_slot])') == kept, 'the captures as they were')
    return out


def same_volume(page, output):
    """The same volume for scenes and presets: the guitar that is recorded, what is measured, the gains that are shown, corrected and written, and nothing else; the
    single scene, whose gain is a change like any other; what stops it, from the page and from the pedal, and what cannot be measured."""
    cdp, quiet = page.cdp, 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !hrSaving && !Pedal.busy'
    text = '(document.querySelector("dialog.hrvol")?.innerText || "").replace(/\\s+/g, " ")'
    out, limiter = {}, cdp.evaluate('JSON.stringify(__pedal.globals.lim)')
    cdp.evaluate('__pedal.globals.lim = {on: 0, thr: -3, rel: 100}')          # without the limiter what is too loud clips

    def press(label):
        page.wait(f'!!([...document.querySelectorAll("dialog.hrvol button")].find(e => !e.disabled && e.innerText.trim() === {json.dumps(label)}))', f'the button {label}', 15)
        cdp.evaluate(f'[...document.querySelectorAll("dialog.hrvol button")].find(e => e.innerText.trim() === {json.dumps(label)}).click()')

    def opened():
        page.wait(quiet, 'a quiet page', 30)
        cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
        cdp.evaluate('document.getElementById("hrVolume").click()')
        page.wait('document.querySelector("dialog.hrvol")?.open === true', 'the window', 10)

    def pick(value):
        cdp.evaluate(f'document.querySelector("dialog.hrvol input[value={value}]").click()')

    def choose(scene):
        cdp.evaluate(f'window.__snapped = false; void Pedal.cmd("SNAP {scene}", "SNAP ").then(() => {{ window.__snapped = true; }})')
        page.wait('window.__snapped && ' + quiet, 'a scene', 20)

    def sent(since, *words):
        return [c for c in cdp.evaluate('__pedal.sent')[since:] if c.startswith(words)]

    # three presets: one with three scenes that starts with its second, one whose start is none of its scenes, one without scenes
    slots = sorted(int(k) for k in cdp.evaluate('Object.keys(__pedal.store)'))[:3]
    require(len(slots) == 3, f'the presets: {slots}')
    a, b, c = slots
    cdp.evaluate(f'''(() => {{ const s = __pedal.store, put = (n, o) => Object.assign(s[n], JSON.parse(JSON.stringify(o)));
        put({a}, {{scenes: "11100000", scene: 1, gain: [0, 0], outs: {{0: 4, 1: 0, 2: -6}}}});
        put({b}, {{scenes: "10000000", scene: 0, gain: [0, 2], outs: {{0: -3}}}});
        put({c}, {{scenes: "00000000", scene: -1, gain: [0, 0], outs: {{}}}});
        __pedal.loud = {{"{a},start": -18, "{a},0": -24, "{a},1": -18, "{a},2": -13, "{b},start": -22, "{b},0": -16, "{c},start": -30}};
        __pedal.peaks = {{"{a},0": -5, "{a},1": -9, "{a},2": -10}}; void loadPreset({a}); }})()''')
    page.wait(f'curPreset === {a} && S.snaps.filter(Boolean).length === 3 && ' + quiet, 'a preset with three scenes', 20)
    # the rest of the presets are put aside: not to be measured here
    cdp.evaluate(f'''(() => {{ window.__aside = [{{}}, {{}}]; for (const k of Object.keys(__pedal.store)) if (![{a}, {b}, {c}].includes(+k)) {{ __aside[0][k] = __pedal.store[k]; __aside[1][k] = __pedal.presets[k]; delete __pedal.store[k]; delete __pedal.presets[k]; }}
        void loadPresets().then(() => {{ window.__put = true; }}); }})()''')
    page.wait('window.__put === true && plist.length === 3 && ' + quiet, 'three presets', 15)
    cdp.evaluate('localStorage.removeItem("hyperrig.loudness"); window.__said = []; if (!window.__toast) { window.__toast = toast; toast = (m, ...more) => { __said.push(String(m)); return __toast(m, ...more); }; }')
    # the window: nothing is sent before the guitar is known
    opened()
    out['window'] = cdp.evaluate(text)
    require(cdp.evaluate('document.getElementById("hrVolGo").disabled') and 'listens to your guitar once' in out['window'], f"the window: {out['window']}")
    cdp.screenshot(output / 'same-volume.png')
    # a guitar that is hardly heard, then one with too few strokes, then the guitar
    for hertz, count, loud, said in ((110, 8, 0.0004, 'hardly heard'), (110, 2, 0.2, 'Only 2 strokes were heard'), (110, 12, 0.2, 'Recorded on')):
        cdp.evaluate(f'''(() => {{ const L = HyperRigLoudness, x = new Float32Array(Math.round(14.5 * L.LOW)); let seed = 5; const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
            for (let n = 0; n < {count}; n++) for (let i = 0, at = Math.round((0.4 + n * 1.1) * L.LOW); i < 0.9 * L.LOW && at + i < x.length; i++) x[at + i] += {loud} * (0.4 + 0.05 * n) * (Math.exp(-3 * i / L.LOW) * (Math.sin(2 * Math.PI * {hertz} * i / L.LOW) +
              0.6 * Math.sin(4 * Math.PI * {hertz} * i / L.LOW)) + Math.exp(-i / 40) * (random() - .5));
            __pedal.guitar = L.hexOf(L.encode(x)); __pedal.played = 0; __pedal.busy = {1 if count > 10 else 0}; }})()''')
        press('Record my guitar')
        page.wait('/Play now/.test(' + text + ')', 'the recording', 10)
        page.wait('!/Play now/.test(' + text + ')', 'the end of the recording', 40)
        require(said in cdp.evaluate(text), f'the guitar: {cdp.evaluate(text)}')
    guitar = cdp.evaluate('JSON.parse(localStorage.getItem("hyperrig.loudness")).guitar')
    require(len(guitar['strokes']) == 3 and all(len(s) == 5632 for s in guitar['strokes']) and guitar['heard'] >= 9, f"what is kept of the guitar: {guitar['heard']}, {[len(s) for s in guitar['strokes']]}")
    require(cdp.evaluate('__pedal.level === null && __pedal.rec === null && __pedal.busy === 0') and cdp.evaluate('__pedal.current') == a, 'the recording did not end')
    require(cdp.evaluate('__pedal.sent.filter(c => c === "HRLV 05").length') == 4, 'a recording that went too fast was not begun anew')
    out['guitar'] = [guitar['heard'], round(guitar['level'], 1)]
    # all presets
    before = cdp.evaluate('JSON.stringify(__pedal.store)')
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate('__pedal.lose = [88]')                         # a byte of a piece is lost on the way, once
    pick('all')
    press('Measure')
    page.wait('/Measuring/.test(' + text + ')', 'the measure', 10)
    time.sleep(1.5)
    cdp.screenshot(output / 'same-volume-measuring.png')
    page.wait('!!document.getElementById("hrVolSave")', 'the result', 120)
    require(cdp.evaluate('JSON.stringify(__pedal.store)') == before, 'measuring changed a preset')
    require(cdp.evaluate('[__pedal.current, __pedal.scene, __pedal.level === null]') == [a, 1, True], 'what played did not come back')
    wrote = [x for x in sent(n, 'GAIN', 'SNAPSAVE', 'PSAVE', 'HRLV 02', 'GSAVE', 'FXP', 'FXE') if x != 'GAIN']
    require(not wrote, f'measuring wrote {wrote}')
    pieces = sent(n, 'INJB ')
    require(cdp.evaluate('__pedal.strokes') == 3 and pieces[1] == pieces[2] and len(pieces) == 3 * 32 + 1 and cdp.evaluate('__pedal.inj === null'), f'the pieces: {len(pieces)}')
    rows = '[...document.querySelectorAll("#hrVolList .vitem")].map(e => [e.dataset.item, e.querySelector(".vname").textContent, e.querySelector(".vgain")?.textContent.replace(/\\u2212/g, "-"), e.querySelector(".vwhy").textContent])'
    out['rows'] = cdp.evaluate(rows)
    out['all'] = cdp.evaluate('document.getElementById("hrVolAll").textContent')
    # what they have now is -20, -18, -19, -20, -19 and -30: the middle of it, and less than the first may have before the limiter
    volume = int(out['all'].replace('−', '-').split()[0])
    loud = {f'{a},0': (-24, 4), f'{a},1': (-18, 0), f'{a},2': (-13, -6), f'{b},-1': (-22, 2), f'{b},0': (-16, -3), f'{c},-1': (-30, 0)}
    require([r[0] for r in out['rows']] == list(loud), f"what was measured: {out['rows']}")
    want = {k: max(-30, min(12, round(volume - level))) for k, (level, gain) in loud.items()}
    sign = lambda v: f'{v:+d}' if v else '0'
    require(all(r[2] == f'{sign(loud[r[0]][1])} → {sign(want[r[0]])} dB' for r in out['rows']), f"the gains: {out['rows']} for {volume}")
    require([r[1].split(' · ')[0] for r in out['rows']] == ['Scene 1', 'Scene 2', 'Scene 3', 'As it starts', 'Scene 1', 'Preset'], f"the names: {out['rows']}")
    # louder for all: what would clip is said (this pedal has no limiter), and where a gain ends; and back; one by hand
    for _ in range(3):
        cdp.evaluate('document.getElementById("hrVolMore").click()')
    louder = cdp.evaluate(rows)
    require(any('clip' in r[3] for r in louder) and any('gain ends' in r[3] for r in louder), f'louder: {louder}')
    for _ in range(3):
        cdp.evaluate('document.getElementById("hrVolLess").click()')
    require(cdp.evaluate(rows) == out['rows'], 'louder and softer is not what it was')
    cdp.evaluate(f'document.querySelector("#hrVolList [data-item=\'{a},2\'] .vstep:last-of-type").click()')
    want[f'{a},2'] += 1
    cdp.screenshot(output / 'same-volume-result.png')
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate('document.getElementById("hrVolSave").click()')
    page.wait('!document.querySelector("dialog.hrvol") && ' + quiet, 'the gains saved', 30)
    field = lambda p, *keys: 'HRLV 02' + bytes([p] + [want[f'{p},{k}'] & 255 if want[f'{p},{k}'] != loud[f'{p},{k}'][1] else 127 for k in keys] + [127] * (9 - len(keys))).hex()
    sets = sent(n, 'HRLV 02')
    expected = [field(a, 1, 0, 1, 2), field(b, -1, 0), field(c, -1)]
    require(sets == expected, f'what was written: {sets}, not {expected}')
    after, old = json.loads(cdp.evaluate('JSON.stringify(__pedal.store)')), json.loads(before)
    for k in after:
        for s in (after[k], old[k]):
            s.pop('outs'), s.pop('gain')
    require(after == old, 'something else of a preset was changed')
    require(cdp.evaluate(f'[__pedal.store[{a}].gain[1], __pedal.store[{a}].outs, __pedal.store[{b}].gain[1], __pedal.store[{b}].outs, __pedal.store[{c}].gain[1]]') ==
            [want[f'{a},1'], {'0': want[f'{a},0'], '1': want[f'{a},1'], '2': want[f'{a},2']}, want[f'{b},-1'], {'0': want[f'{b},0']}, want[f'{c},-1']], 'the gains that are stored')
    require(cdp.evaluate('[__pedal.current, __pedal.scene, __pedal.gain[1], S.gain[1]]') == [a, 1, want[f'{a},1'], want[f'{a},1']] and cdp.evaluate('edCount()') == 0, 'what plays has not its new gain')
    out['said'] = cdp.evaluate('__said')
    require(any('3 presets have their new volume' in x for x in out['said']), f"what is said: {out['said']}")
    # this preset, stopped from the page; then a footswitch; then a pedal that does not answer any more: nothing is changed, and what played is back
    stored = cdp.evaluate('JSON.stringify(__pedal.store)')
    for how, act, said in (('another preset', f'__pedal.load({b})', 'Another preset or scene was chosen on the pedal.'), ('Stop', None, 'Stopped. Nothing was changed.'), ('footswitch', '__pedal.stopLevel()', 'It was stopped from the pedal.'), ('silence', '__pedal.hook = line => { if (line.startsWith("RECD")) throw new Error("silent"); }', 'did not answer')):
        opened()
        pick('preset')
        press('Measure')
        page.wait('__pedal.rec && __pedal.rec.mode === 6', how, 30)
        time.sleep(0.5)
        cdp.evaluate(act) if act else press('Stop')
        page.wait('!/Measuring/.test(' + text + ')', f'the end after {how}', 30)
        cdp.evaluate('__pedal.hook = null')
        page.wait('__pedal.level === null && __pedal.rec === null && __pedal.inj === null', f'the pedal after {how}', 15)
        require(said in cdp.evaluate(text), f'{how}: {cdp.evaluate(text)}')
        require(cdp.evaluate('[__pedal.current, __pedal.scene]') == [a, 1] and cdp.evaluate('JSON.stringify(__pedal.store)') == stored, f'{how}: something was changed')
        press('Cancel')
        page.wait('!document.querySelector("dialog.hrvol") && ' + quiet, f'the window closed after {how}', 30)
    cdp.evaluate('__errors.splice(0)')                          # the answer that was held back on purpose
    # a preset that starts with another sound than its scene: the one that played comes back, be it the scene or the start
    gains = []
    for scene in (None, 0):
        cdp.evaluate(f'void loadPreset({b})')
        page.wait(f'curPreset === {b} && ' + quiet, 'the preset with another start', 20)
        if scene is not None:
            choose(scene)
        playing = cdp.evaluate('[__pedal.current, __pedal.scene, __pedal.at, __pedal.gain[1]]')
        gains.append(playing[3])
        opened()
        pick('preset')
        press('Measure')
        page.wait('!!document.getElementById("hrVolSave")', 'the preset measured', 60)
        require(cdp.evaluate('[__pedal.current, __pedal.scene, __pedal.at, __pedal.gain[1]]') == playing == [b, 0, 'start' if scene is None else scene, playing[3]], f'what played did not come back: {playing}')
        press('Cancel')
        page.wait('!document.querySelector("dialog.hrvol") && ' + quiet, 'the window closed', 30)
    require(gains[0] != gains[1], f'the start and the scene are the same: {gains}')
    cdp.evaluate(f'void loadPreset({a})')
    page.wait(f'curPreset === {a} && ' + quiet, 'the first preset again', 20)
    choose(1)
    # with a change that is not saved only the scene can be measured; its gain is a change, too
    cdp.evaluate('void toggle(fsBlks()[0].id)')
    page.wait('edCount() > 0 && ' + quiet, 'a change', 15)
    opened()
    require(cdp.evaluate('[...document.querySelectorAll("dialog.hrvol input[type=radio]")].map(e => [e.value, e.disabled])') == [['scene', False], ['preset', True], ['all', True]], 'a change that is not saved')
    n = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate(f'__pedal.loud["{a},1"] = -11; __pedal.unsettled = "{a},1"; __pedal.echo = 2')
    press('Measure')
    page.wait('!!document.getElementById("hrVolSave")', 'the scene', 60)
    require(not sent(n, 'PLOAD', 'SNAP '), 'a scene alone loaded something')
    runs = sent(n, 'HRLV 06')
    require(runs == ['HRLV 06b002406c'] * 3 + ['HRLV 06b0034098'] + ['HRLV 06b002406c', 'HRLV 06b0034098'] * 2, f'a sound with echoes of another, or that was not settled, was not played again: {runs}')
    require(cdp.evaluate('document.getElementById("hrVolAll").textContent') == out['all'], 'the volume of the last time is not offered')
    cdp.evaluate('__pedal.unsettled = null; document.getElementById("hrVolSave").click()')
    page.wait('!document.querySelector("dialog.hrvol") && ' + quiet, 'the gain set', 20)
    require(cdp.evaluate('__pedal.gain[1]') == round(volume + 11) and cdp.evaluate('S.gain[1]') == round(volume + 11) and cdp.evaluate('edCount()') > 0 and not sent(n, 'HRLV 02', 'SNAPSAVE', 'PSAVE'), 'the gain of a scene')
    cdp.evaluate('document.getElementById("saveDiscard").click()')
    page.wait('/Discard changes/i.test(document.querySelector(".mdlg")?.innerText || "")', 'the question', 10)
    cdp.evaluate('document.querySelector(".mdlg .mdlg-ok").click()')
    page.wait('edCount() === 0 && ' + quiet, 'the change discarded', 20)
    # what cannot be measured is said, and the rest goes on; a pedal without memory says why
    opened()
    cdp.evaluate('const s = document.querySelector("dialog.hrvol select"); s.value = "medium"; s.dispatchEvent(new Event("change"))')
    pick('preset')
    cdp.evaluate(f'__pedal.late = "{a},2"; __pedal.loud["{a},1"] = -18; void 0')
    press('Measure')
    page.wait('!!document.getElementById("hrVolSave")', 'the preset with built-in strokes', 90)
    out['late'] = [r for r in cdp.evaluate(rows) if 'no time' in r[3]]
    require(len(out['late']) == 1, f'what could not be measured: {cdp.evaluate(rows)}')
    cdp.evaluate('__pedal.late = null')
    press('Cancel')
    page.wait('!document.querySelector("dialog.hrvol") && ' + quiet, 'the window closed', 20)
    # a preset that a block does not fit of is left as it is, and that is said: in the list, over it, and when the others are saved
    opened()
    cdp.evaluate('{ const way = document.querySelector("dialog.hrvol select"); way.value = "medium"; way.dispatchEvent(new Event("change")); }')
    pick('all')
    cdp.evaluate(f'__pedal.misses = {c}; __said.length = 0; void 0')
    kept = cdp.evaluate(f'JSON.stringify(__pedal.store[{c}])')
    press('Measure')
    page.wait('!!document.getElementById("hrVolSave")', 'all presets but one', 120)
    out['left'] = cdp.evaluate('document.getElementById("hrVolLeft")?.textContent || ""')
    slot = cdp.evaluate(f'slotTxt({c})')
    require(slot in out['left'] and len([r for r in cdp.evaluate(rows) if 'does not fit' in r[3]]) == 1, f"what was left out: {out['left']}, {cdp.evaluate(rows)}")
    cdp.screenshot(output / 'same-volume-left.png')
    cdp.evaluate('document.getElementById("hrVolMore").click()')
    cdp.evaluate('document.getElementById("hrVolSave").click()')
    page.wait('!document.querySelector("dialog.hrvol") && ' + quiet, 'the others saved', 40)
    require(any('Not measured, and as it was: ' + slot in x for x in cdp.evaluate('__said')), f"what is said of it: {cdp.evaluate('__said')}")
    require(cdp.evaluate(f'JSON.stringify(__pedal.store[{c}])') == kept, 'the one that was left out was changed')
    cdp.evaluate('__pedal.misses = null')
    for why, back, said in (('full = true', 'full = false', 'no free memory'), ('bypass = 1', 'bypass = 0', 'in bypass'), ('engine = 0', 'engine = 2', 'engine is not running')):
        opened()
        cdp.evaluate(f'__pedal.{why}')
        press('Measure')
        page.wait('/' + said + '/.test(' + text + ')', why, 20)
        cdp.evaluate(f'__pedal.{back}')
        press('Cancel')
        require(cdp.evaluate('__pedal.level === null'), f'{why}: it was not ended')
    # the window from the gain, and its size
    cdp.evaluate('document.getElementById("hrVolGain").click()')
    page.wait('document.querySelector("dialog.hrvol")?.open === true', 'the window from the gain', 10)
    sizes = cdp.evaluate('[...document.querySelectorAll("dialog.hrvol button, dialog.hrvol select")].map(e => [e.innerText.slice(0, 20), Math.round(e.getBoundingClientRect().height)])')
    require(all(38 <= h <= 46 for _, h in sizes), f'controls of another size: {sizes}')
    press('Cancel')
    cdp.evaluate('''(() => { Object.assign(__pedal.store, __aside[0]); Object.assign(__pedal.presets, __aside[1]); void loadPresets(); })()''')
    page.wait(quiet, 'a quiet page', 20)
    cdp.evaluate(f'__pedal.globals.lim = {limiter}')
    return out


class Server(http.server.ThreadingHTTPServer):
    """The page's files over HTTP. A browser asks for many at once; Windows refuses a connection beyond the waiting ones (five by
    default), and the page then lacks a script. More may wait."""
    request_queue_size = 128
    daemon_threads = True

    def handle_error(self, request, client_address):
        self.failures = getattr(self, 'failures', []) + [f'{client_address}: {sys.exc_info()[1]!r}']


class Page:
    def __init__(self, bundle, output, identity=None):
        self.profile = output / ('isolated-profile-' + str(len(list(output.glob('isolated-profile-*')))))
        web = Path(bundle).resolve() / 'editor/web'

        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length', '0')))
                self.send_response(204)
                self.end_headers()

        self.server = browser_ports.server(Server, partial(Handler, directory=str(web)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.process = subprocess.Popen(
            [str(browser.browser_path()), '--headless=new', '--no-first-run', '--no-default-browser-check',
             '--disable-background-networking', '--disable-sync', '--disable-extensions', '--disable-component-update',
             '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0', '--window-size=1440,1000',
             '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost',
             '--user-data-dir=' + str(self.profile), 'about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        endpoint = self.profile / 'DevToolsActivePort'
        for _ in range(150):
            try:
                if endpoint.is_file() and endpoint.read_text().strip():
                    break
            except PermissionError:         # the browser is writing it
                pass
            require(self.process.poll() is None, 'The browser exited')
            time.sleep(0.1)
        port = int(endpoint.read_text().splitlines()[0])
        with urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5) as response:
            page = next(p for p in json.load(response) if p['type'] == 'page')
        self.cdp = browser.CDP(page['webSocketDebuggerUrl'])
        for domain in ('Page', 'Runtime', 'Network'):          # the network only while the page opens: why a file of it failed
            self.cdp.call(domain + '.enable')
        self.cdp.call('Page.addScriptToEvaluateOnNewDocument',
                      {'source': pedal_source(identity)})
        self.cdp.call('Page.navigate', {'url': f'http://127.0.0.1:{self.server.server_port}/{editor.PAGE_FILE}'})

    def wait(self, expression, what, seconds=20):
        deadline = time.monotonic() + seconds * SLOW
        while time.monotonic() < deadline:
            if self.cdp.evaluate(expression):
                return
            time.sleep(0.1)
        raise ValueError(f'timeout: {what}')

    def opened(self, expression='true', what='the page', seconds=20):
        """The page there, all its scripts run (__urOk comes before the last of them: a connection asked for before those is another
        page), and every file of its own loaded: a page without one of its scripts fails later, and far from the cause."""
        self.wait(f'window.__urOk === true && document.readyState === "complete" && ({expression})', what, seconds)
        missing = self.cdp.evaluate('__notLoaded.filter(u => { try { const a = new URL(u, location.href); return a.protocol === location.protocol '
                                    '&& a.host === location.host; } catch (e) { return true; } })')
        urls, why = {}, []
        for event in self.cdp.events:
            params = event.get('params', {})
            if event.get('method') == 'Network.requestWillBeSent':
                urls[params.get('requestId')] = params.get('request', {}).get('url')
            elif event.get('method') == 'Network.loadingFailed':
                why.append(f"{urls.get(params.get('requestId'))}: {params.get('errorText')}")
        self.cdp.call('Network.disable')
        self.cdp.events[:] = [e for e in self.cdp.events if not str(e.get('method', '')).startswith('Network.')]
        served = getattr(getattr(self, 'server', None), 'failures', [])
        require(not missing, f'files of the page that did not load: {missing}; the browser: {why}; the server: {served}')

    def close(self):
        try:
            self.cdp.call('Browser.close')
        except Exception:
            pass
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
        self.server.shutdown()
        self.server.server_close()


CHANGES = ['GAIN 0 0', 'PLOAD 0', 'PSAVE 0 X', 'SNAPSAVE 0', 'FXA Q 99 gate', 'FXP 0 0 1', 'FXE 0 1', 'FXR 0', 'SNAP 0', 'BPM 1200',
           'TUNER 1 1 440', 'AMP 0', 'AMPEQ 1 600', 'STW 100', 'PNEW', 'PDEL 0', 'FSMODE mode=live', 'FSDO a', 'GSAVE', 'KNOB off',
           'IRBEGIN 4 0 48', 'ISAVE 0 X', 'ILOAD 0', 'IDEL 0', 'LDBEGIN 4', 'CSAVE 0 X', 'CLOAD 0', 'CDEL 0', 'CTRIM live 0', 'AUDIO OFF',
           'GEQ 0 3', 'HPF 80', 'LIM 1 -3 100', 'SPILL 0', 'GLIDE 42 0', 'SPUR 0', 'CALIB start']


def only_reads(page, picture, newer=False):
    """Connect to a pedal with another build: the page says so in plain words, reads, and sends nothing that changes it."""
    cdp = page.cdp
    page.opened('!!document.getElementById("miniPortStatus")')
    cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
    cdp.evaluate('void connect()')
    page.wait('/HyperRig/.test(document.querySelector(".mdlg")?.innerText || "")', 'the notice', 60)
    notice = cdp.evaluate('(() => { const t = document.querySelector(".mdlg"); return {text: t.innerText, buttons: [...t.querySelectorAll("button")].map(b => b.textContent)}; })()')
    require(not re.search(r'[0-9a-f]{16}|HRID|dev[.]|[0-9]+[.][0-9]+', notice['text']), f'the notice has codes in it: {notice}')
    require(('ahead of this program' if newer else 'update') in notice['text'].lower(), f'the notice: {notice}')
    page.wait('S.connected && typeof lvlTimer !== "undefined" && !!lvlTimer', 'the connection', 60)
    page.wait('!!document.getElementById("hrOther") && !document.getElementById("hrOther").hidden', 'the bar', 5)
    cdp.screenshot(picture)
    cdp.evaluate('(document.querySelector(".mdlg-cancel") || document.querySelector(".mdlg-ok")).click()')
    time.sleep(1.5)
    require(not cdp.evaluate('!!document.querySelector(".mdlg")'), 'the notice does not go away')
    bar = cdp.evaluate('document.getElementById("hrOther").innerText')
    require(('newer HyperRig' if newer else 'needs an update') in bar and 'not change anything' in bar, f'the bar of another build: {bar!r}')
    cdp.evaluate('toast("Parameter: ERR MINI_APP command is outside the current FXT/FXS/PLIST/SNAPS data", "err")')
    page.wait('[...document.querySelectorAll("#toasts > *")].some(e => /Not changed/.test(e.innerText) && !/MINI_APP/.test(e.innerText))', 'the refusal in plain words', 10)
    refused = cdp.evaluate('(async () => { const out = {}; for (const c of ' + json.dumps(CHANGES) + ') '
                           'out[c] = (await Pedal.cmd(c, c.split(" ")[0])).join(" "); return out; })()')
    require(all(v.startswith('ERR MINI_APP') for v in refused.values()), f'a change was sent to another build: {refused}')
    sent = cdp.evaluate('__pedal.sent')
    require('HRID' in sent and 'FXT' in sent and 'PLIST' in sent, 'the page did not read')
    require(not [c for c in sent if c in CHANGES], 'a change was sent to another build')
    return {'refused': len(refused), 'sent': len(sent), 'notice': notice, 'bar': bar}


# A .wav as a person has one: 16 bits, 44.1 kHz, two channels, longer than a slot.
WAV = '''(() => { const n = 9000, b = new DataView(new ArrayBuffer(44 + 4 * n)), s = (o, t) => [...t].forEach((c, i) => b.setUint8(o + i, c.charCodeAt(0)));
  s(0, "RIFF"); b.setUint32(4, 36 + 4 * n, true); s(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 2, true);
  b.setUint32(24, 44100, true); b.setUint32(28, 176400, true); b.setUint16(32, 4, true); b.setUint16(34, 16, true); s(36, "data"); b.setUint32(40, 4 * n, true);
  let seed = 1; for (let i = 0; i < n; i++) { seed = seed * 16807 % 2147483647; const v = Math.round((seed / 2147483647 - .5) * 50000 * Math.exp(-i / 900));
    b.setInt16(44 + 4 * i, v, true); b.setInt16(46 + 4 * i, v, true); } return new File([b.buffer], "__NAME__.wav", {type: "audio/wav"}); })()'''
TOASTS = '[...document.querySelectorAll(".toast, .toasts > *, #toasts > *")]'


def cab_irs(page, quiet, output):
    '''The library of cab IRs as a person uses it: no IR yet, an upload, a block, the block's own IR, read back, delete.'''
    cdp = page.cdp
    page.wait(quiet, 'a quiet page')
    blocks = cdp.evaluate('__pedal.chain.Q.length')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('void addFx("ir", {t: "serial", si: 2})')
    page.wait(TOASTS + '.some(e => /Pick a cab IR/.test(e.innerText))', 'the library asked for')
    page.wait(quiet, 'a quiet page')
    cdp.evaluate('__pedal.lose = [900, 1620]')          # bytes lost on the way, as on the pedal
    cdp.evaluate('void uploadIrs([' + WAV.replace('__NAME__', 'My cáb · V30') + '], null)')
    page.wait('!!__pedal.irs[0] && capJobs === null && ' + quiet, 'the upload', 60)
    again = cdp.evaluate('[900, 1620].map(at => __pedal.sent.filter(c => c.startsWith("IRB " + at + " ")).length)')
    require(again == [2, 2], f'a piece that came back short is not sent again: {again}')
    out = cdp.evaluate('({name: __pedal.irs[0].name, samples: __pedal.irs[0].n, gain: __pedal.irs[0].gain, pieces: __pedal.sent.filter(c => /^IRB /.test(c)).length, '
                       'longest: Math.max(...__pedal.sent.map(c => new TextEncoder().encode(c).length))})')
    require(out['name'] == 'My cab V30' and 3000 < out['samples'] <= 4076 and out['longest'] <= 190, f'the upload: {out}')
    page.wait(f'__pedal.chain.Q.length === {blocks + 1} && __pedal.chain.Q.some(x => x.type === "ir")', 'the block that was waiting for it', 30)
    # a place that always loses: told with what the pedal said, and nothing is kept
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('__pedal.loseAlways = 1800; void uploadIrs([' + WAV.replace('__NAME__', 'Lossy') + '], 3)')
    page.wait(TOASTS + '.some(e => /0 of 1 saved/.test(e.innerText))', 'the lost upload is told', 60)
    require(not cdp.evaluate('!!__pedal.irs[3]'), 'an IR that was not whole was kept')
    cdp.evaluate('__pedal.loseAlways = -1')
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    page.wait(quiet, 'a quiet page')
    close = 'if (document.getElementById("lib").classList.contains("on")) closeLib()'
    cdp.evaluate(close)
    cdp.evaluate('void uploadIrs([' + WAV.replace('__NAME__', 'Second') + '], 5)')
    page.wait('!!__pedal.irs[5] && capJobs === null && ' + quiet, 'a second one, in a chosen slot', 60)
    cdp.evaluate(close)
    cdp.evaluate('void setBlockIr(__pedal.chain.Q.find(x => x.type === "ir").id, 0, "My cab V30")')
    page.wait('__pedal.chain.Q.find(x => x.type === "ir").p[2] === 1 && ' + quiet, "the block's own IR")
    cdp.evaluate('void useSlot(false, 0, "My cab V30")')
    page.wait('__pedal.ir_slot === 0 && ' + quiet, 'an IR chosen from the list')
    out['read_back'] = cdp.evaluate('pioSlotRead(async (line, pre, tmo) => await Pedal.cmd(line, pre, tmo), "ir", 5).then(r => [r.head.name, r.data.length, '
                                    'r.data.every((b, i) => b === __pedal.irs[5].data[i])])')
    require(out['read_back'][0] == 'Second' and out['read_back'][2] is True, f"read back: {out['read_back']}")
    out['deleted'] = cdp.evaluate('Pedal.cmd("IDEL 5", "IDEL")')
    require(out['deleted'] == ['IDEL ok 5'] and cdp.evaluate('Object.keys(__pedal.irs).join()') == '0', f"delete: {out['deleted']}")
    cdp.evaluate('void openLib("ir")')
    page.wait('document.getElementById("lib").classList.contains("on")', 'the library')
    time.sleep(1.0)
    out['picture'] = cdp.screenshot(output / 'cab-irs.png')['path']
    cdp.evaluate(close)
    out['toasts'] = cdp.evaluate(TOASTS + '.map(e => e.innerText.trim()).filter(Boolean)')
    require(not [t for t in out['toasts'] if 'failed' in t or 'Couldn' in t], f"a message says it failed: {out['toasts']}")
    return out


CONTROLS = '''(() => { const out = []; for (const e of document.querySelectorAll("button, select, input[type=text], input[type=number], input:not([type])")) {
  const r = e.getBoundingClientRect(); if (!r.width || !r.height || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
  let gone = false; for (let p = e; p; p = p.parentElement) { const s = getComputedStyle(p); if (s.display === "none" || s.visibility === "hidden") gone = true; } if (gone) continue;
  const f = parseFloat(getComputedStyle(e).fontSize), name = e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (typeof e.className === "string" && e.className ? "." + e.className.trim().split(/\\s+/).join(".") : "");
  out.push([name, Math.round(r.width), Math.round(r.height), f, (e.innerText || "").trim().slice(0, 20)]); } return out; })()'''
# What is not a control of the two sizes: pedals on the board and tiles of the stage, chips that show the load, the + of the chain, colours.
OWN_SIZE = re.compile(r'\.(?:rchipb|add|mergebtn|sttile|seg|blk|amp|swatch|sw)\b|#(?:tap|meters)\b')


def controls(page, quiet, output):
    '''Every button, list and field of every view has one of two sizes, and text that can be read.'''
    cdp = page.cdp
    cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1360, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
    if cdp.evaluate('location.protocol === "hyperrig:"'):
        cdp.evaluate('fetch("zoom?by=auto", {method: "POST"})')
    seen, wrong = {}, []

    def view(name):
        time.sleep(0.7)
        rows = cdp.evaluate(CONTROLS)
        seen[name] = len(rows)
        for control, width, height, font, text in rows:
            if OWN_SIZE.search(control):
                continue
            if not 38 <= height <= 46 or width < 38 or font < 13:
                wrong.append([name, control[:60], width, height, font, text])
        cdp.screenshot(output / f'view-{name}.png')
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    view('board')
    cdp.click('[data-id="amp"]')
    view('amp')
    cdp.evaluate('document.querySelector("#chain .blk")?.click()')
    view('block')
    for kind in ('cap', 'ir'):
        cdp.evaluate(f'void openLib("{kind}")')
        page.wait('document.getElementById("lib").classList.contains("on")', 'the library')
        view('library-' + kind)
        cdp.evaluate('closeLib()')
        page.wait('!document.getElementById("lib").classList.contains("on")', 'the library closed')
    for name, opened, closed in (
            ('settings', 'document.getElementById("setBtn").click()', 'document.getElementById("setX").click()'),
            ('calibrate', 'void openCalib(S.capSlot)', 'void closeCalib()'),
            ('tuner', 'document.getElementById("tunerBtn").click()', 'document.getElementById("tuClose").click()'),
            ('footswitches', 'void fsOpen()', 'fsClose()'),
            ('lights', 'void fsOpen(); setTimeout(() => document.getElementById("fsAdvBtn").click(), 300)', 'fsClose()'),
            ('add', 'document.querySelector("#chain .add").click()', 'document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')):
        cdp.evaluate(opened)
        view(name)
        cdp.evaluate(closed)
        time.sleep(0.5)
    require(not wrong, 'controls of another size: ' + json.dumps(wrong[:12]))
    cdp.call('Emulation.clearDeviceMetricsOverride')
    return {'views': seen, 'own_size': OWN_SIZE.pattern}


# A NAM A2-Lite capture of the right shape with made-up weights, as a file a person downloads.
NAM = '''(() => { const k = [3, 3, 3, 3, 3, 3, 3, 3, 3, 3], d = [1, 2, 4, 8, 16, 32, 64, 128, 1, 2]; let seed = 7; const C = 3, hk = 16;
  let n = C; for (const x of k) n += C * C * x + C + C + C * C + C; n += C * hk + 1 + 1;
  const weights = Array.from({length: n}, () => { seed = seed * 16807 % 2147483647; return (seed / 2147483647 - .5) * .3; });
  const model = {version: "0.7.0", architecture: "WaveNet", sample_rate: 48000, metadata: {name: "__NAME__", input_level_dbu: 12.5}, config: {head: null, head_scale: .5, layers: [{
    input_size: 1, condition_size: 1, channels: C, kernel_sizes: k, dilations: d, activation: {type: "LeakyReLU", negative_slope: .01},
    layer1x1: {active: true, groups: 1}, head: {out_channels: 1, kernel_size: hk, bias: true}}]}, weights};
  return new File([JSON.stringify(model)], "__NAME__.nam", {type: "application/json"}); })()'''


# A capture that keeps two knobs: a network of the published form (HyperA2) with made-up weights, as a file a person downloads.
NAM_KNOBS = '''(() => { const K = [...Array(14).fill(6), 15, 15, ...Array(7).fill(6)], D = [1, 3, 7, 17, 41, 101, 239, 1, 3, 7, 17, 41, 101, 239, 1, 13, 1, 3, 7, 17, 41, 101, 239]; let seed = 11;
  const g = (n, s) => Array.from({length: n}, () => { seed = seed * 16807 % 2147483647; return (seed / 2147483647 - .5) * 2 * s; }), base = g(3, 1), map = [{name: "rech", mode: "full", numel: 3, export_offset: 0}];
  K.forEach((k, i) => { const o = base.length; base.push(...g(9 * k, .25), ...g(3, .1), ...g(3, .3), ...g(9, .3), ...g(3, .05));
    map.push({name: "cb", mode: "full", numel: 3, export_offset: o + 9 * k}, {name: "mix", mode: "full", numel: 3, export_offset: o + 9 * k + 3},
      {name: "l1", mode: "low_rank", numel: 9, export_offset: o + 9 * k + 6, rank: 2, out_features: 3, rest_features: 3}, {name: "lb", mode: "full", numel: 3, export_offset: o + 9 * k + 15}); });
  const h = base.length; base.push(...g(48, .3), .01, .05); map.push({name: "head", mode: "full", numel: 48, export_offset: h}, {name: "hb", mode: "full", numel: 1, export_offset: h + 48});
  const outs = map.reduce((n, t) => n + (t.mode === "full" ? t.numel : 12), 0), state = [...g(32, .6), ...g(16, .5), ...g(outs * 16, .04), ...g(outs, .03), ...g(outs, .03)];
  const params = [{name: "Gain", min: 0, max: 10, default: 5, type: "continuous"}, {name: "Tone", min: 0, max: 10, default: 5, type: "continuous"}];
  const sub = {head: null, head_scale: .05, params, hypernet: {hidden_sizes: [16], activation: "LeakyReLU", mode: "low_rank", rank: 2, delta_map: map}, layers: [{
    input_size: 1, condition_size: 1, channels: 3, kernel_sizes: K, dilations: D, activation: {type: "LeakyReLU", negative_slope: .01}, layer1x1: {active: true, groups: 1}, head: {out_channels: 1, kernel_size: 16, bias: true}}]};
  const weights = [...base, ...state], model = {version: "1.0.0", architecture: "HyperA2", sample_rate: 48000, metadata: {name: "Two Knobs"}, weights,
    config: {params, size: "full", submodels: [{name: "lite", max_value: .5, architecture: "HyperWaveNet", config: sub, weight_offset: 0, weight_count: weights.length, base_weight_count: base.length}]}};
  return new File([JSON.stringify(model)], "Two Knobs.nam", {type: "application/json"}); })()'''


def knobs(page, quiet, output):
    """A capture that keeps knobs: converted in the page's own worker, loaded and saved; the amp's controls have the names and numbers of its knobs, and
    a turn of one sends the control it is; a capture without knobs gives the controls back."""
    cdp = page.cdp
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('void uploadCaptures([' + NAM_KNOBS + '], 5)')
    page.wait('!!__pedal.caps[5] && capJobs === null && ' + quiet, 'the capture with knobs', 300)
    close = 'if (document.getElementById("lib").classList.contains("on")) closeLib()'
    cdp.evaluate(close)
    out = cdp.evaluate('({name: __pedal.caps[5].name, bytes: __pedal.caps[5].data.length, asked: __pedal.sent.includes("AMPK")})')
    require(out['name'] == 'Two Knobs' and 4892 < out['bytes'] <= 8152, f'the capture with knobs: {out}')
    names = '[...document.querySelectorAll("#ampEqKnobs .knob")].map(e => e.dataset.k).join()'
    page.wait('S.sel = "amp", render(true), ' + names + ' === "Gain,Bass,Mid,Tone,Presence,Volume"', 'the names of its knobs')
    values = '[...document.querySelectorAll("#ampEqKnobs .knob .v")].map(e => e.textContent).join("|")'
    out['values'] = cdp.evaluate(values)
    before = len(cdp.evaluate('__pedal.sent'))
    cdp.evaluate('(() => { const e = document.querySelector("#ampEqKnobs .knob"); e.focus(); e.dispatchEvent(new KeyboardEvent("keydown", {key: "End", bubbles: true})); })()')
    page.wait('__pedal.ampeq[5] === 120 && ' + quiet, 'the knob turned up')
    out['sent'] = [c for c in cdp.evaluate('__pedal.sent')[before:] if c.startswith('AMPEQ ')]
    out['full'] = cdp.evaluate(values)
    out['note'] = cdp.evaluate('document.querySelector("#editor .anote").textContent')
    out['picture'] = cdp.screenshot(output / 'knobs.png')['path']
    require(out['values'].split('|')[0] == '5.0' and out['full'].split('|')[0] == '10.0' and out['full'].split('|')[1].endswith('dB') and out['sent'] == ['AMPEQ 5 120'] and
            'knobs of its own: Gain, Tone.' in out['note'], f'the knobs of the capture: {out}')
    cdp.evaluate('(() => { const e = document.querySelector("#ampEqKnobs .knob"); e.dispatchEvent(new KeyboardEvent("keydown", {key: "Delete", bubbles: true})); })()')
    page.wait('__pedal.ampeq[5] === 0 && ' + quiet, 'the knob back at its usual place')
    cdp.evaluate('void useSlot(true, 9, "A2")')
    page.wait('__pedal.cap_slot === 9 && ' + quiet, 'a capture without knobs')
    page.wait(names + ' === "Gain,Bass,Mid,Treble,Presence,Volume" && /dB/.test(' + values + '.split("|")[0])', 'the controls given back')
    cdp.evaluate('Pedal.cmd("CDEL 5", "CDEL")')
    cdp.evaluate(close)
    cdp.evaluate('S.sel = null; render(true)')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    return out


def long_delay(page):
    """A delay that is too long for the memory: the longest that fits is found, kept and said once; a new turn of the knob ends the search; and what a
    footswitch pressed during an import would change is not sent."""
    cdp = page.cdp
    out = cdp.evaluate("""(async () => {
      const real = Pedal.cmd, sent = [], said = []; let limit = 1230, held = 350, turnAt = -1, steps = 0;
      const was = memToast;
      /* the page asks LVL, EVT and HRST by itself meanwhile: the knob is turned at the search's own step */
      Pedal.cmd = async line => { const v = +line.split(" ")[3], step = line.startsWith("FXP ") ? ++steps : 0; sent.push(line);
        await new Promise(r => setTimeout(r, 5));
        if (step === turnAt) hrTimeTurned();
        if (v <= limit) { held = v; return [`FXP ok ${v}`]; }
        return [`ERR FXP out of memory; kept ${held}`]; };
      memToast = m => said.push(m);
      const ask = want => hrLongest(7, want, `ERR FXP out of memory; kept ${held}`, hrTimeTurned());
      const r = {};
      r.first = [await ask(2000), held, sent.slice(), said.slice()];
      sent.length = said.length = 0;
      r.again = [await ask(2000), sent.slice(), said.slice()];
      hrTime.last = null; sent.length = said.length = steps = 0; turnAt = 2;
      r.stopped = [await ask(1990), sent.filter(c => c.startsWith("FXP ")).length, said.slice()];
      sent.length = said.length = 0; turnAt = -1;
      r.none = [await hrLongest(7, 2000, "ERR FXP out of memory", hrTimeTurned()), sent.filter(c => c.startsWith("FXP ")).length];
      Pedal.cmd = real; memToast = was; hrTime.last = null;
      return r; })()""")
    answer, held, sent, said = out['first']
    require(1220 <= int(answer.split()[-1]) <= 1230 and held == int(answer.split()[-1]), f'the longest delay: {out["first"]}')
    sent = [c for c in sent if c.split()[0] not in ('LVL', 'EVT', 'HRST', 'PREC', 'AMPK', 'GTR')]   # what the page asks by itself meanwhile (copies of presets, the amp's knobs, the guitar in use)
    require(all(c.startswith('FXP 7 0 ') for c in sent) and len(sent) <= 9, f'the search: {sent}')
    require(len(said) == 1 and 'longest delay that fits here is 1.2' in said[0], f'what is said: {said}')
    require(out['again'][0] == answer and out['again'][1] == [] and out['again'][2] == [], f'asked again at once: {out["again"]}')
    require(out['stopped'][1] == 2 and out['stopped'][2] == [], f'a new turn of the knob: {out["stopped"]}')
    require(out['none'] == ['ERR FXP out of memory', 0], f'what the pedal does not keep: {out["none"]}')
    guard = cdp.evaluate("""(async () => { const out = [];
      for (const p of [5, -1]) for (const line of ["SNAPSAVE 0", "SNAPNAME 0 A", "PCOLOR ff0000", "FXE 0 1"]) { const sent = []; let why = "";
        const send = async x => { sent.push(x); return x === "LVL" ? [`LVL in=-240 out=-253 m=2 g=0/0 b=1200 s=0 a=1 c=5 p=${p} tu=0 lim=0`] : [x.split(" ")[0] + " ok"]; };
        try { await pioRun({cmds: [{line, pre: line.split(" ")[0]}], blocks: []}, send); } catch (e) { why = e.message; }
        out.push([p, line, sent, why]); }
      return out; })()""")
    for p, line, sent, why in guard:
        stops = p == 5 and not line.startswith('FXE')
        require(line in sent and not why if not stops else sent == ['LVL'] and 'another preset was chosen' in why, f'an import with another preset: {[p, line, sent, why]}')
    return {'longest': out, 'import_guard': len(guard)}


def button(page, text, within='button'):
    """Press the button that shows this text; within: where to look, as a selector of buttons (the notices' alone, for example)."""
    page.wait(f'!!([...document.querySelectorAll({json.dumps(within)})].find(e => e.offsetParent && e.innerText.trim() === {json.dumps(text)}))', f'the button {text}')
    page.cdp.evaluate(f'[...document.querySelectorAll({json.dumps(within)})].find(e => e.offsetParent && e.innerText.trim() === {json.dumps(text)}).click()')


NOTICE_BUTTONS = '.toast button, .toasts > * button, #toasts > * button'      # not the save line's Undo of 0.7.0


def midi(page, quiet, output):
    """MIDI in the settings: what the pedal says, the channels, the map and its mistakes, kept and not kept, and the port turned on, taken and not taken."""
    cdp = page.cdp
    cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1360, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
    sent = lambda since: [c for c in cdp.evaluate('__pedal.sent')[since:] if c.startswith('MIDI ') or c == 'GSAVE']
    here = lambda: len(cdp.evaluate('__pedal.sent'))
    value = lambda name: cdp.evaluate(f'document.getElementById("{name}").value')
    choose = lambda name, v: cdp.evaluate(f'(() => {{ const e = document.getElementById("{name}"); e.value = {json.dumps(v)}; e.onchange({{target: e}}); }})()')
    toast_of = lambda text: f'{TOASTS}.some(e => e.textContent.includes({json.dumps(text)}))'
    wrong_size = lambda: [r for r in cdp.evaluate(CONTROLS) if not OWN_SIZE.search(r[0]) and (not 38 <= r[2] <= 46 or r[1] < 38 or r[3] < 13)]
    kept = cdp.evaluate('__pedal.saved_settings')

    def opened():
        page.wait(quiet, 'a quiet page')
        cdp.evaluate('document.getElementById("setBtn").click()')
        page.wait('document.getElementById("settings").classList.contains("on") && !!hrMidi.is && !document.getElementById("hrMidiMap").disabled', 'the MIDI settings', 15)
        settings_category(page, 'controls')
        cdp.evaluate('document.getElementById("hrMidi").scrollIntoView()')

    def dialog(title):
        page.wait(f'/{title}/i.test(document.querySelector(".mdlg h2")?.textContent || "")', title, 10)

    def press(text):
        cdp.evaluate(f'[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim().toLowerCase() === {json.dumps(text.lower())}).click()')

    out = {}
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    opened()
    out['as_it_comes'] = {'port': cdp.evaluate('document.querySelector("#hrMidi [data-hrport].on").innerText'), 'says': cdp.evaluate('document.getElementById("hrMidiSay").textContent'),
                          'in': value('hrMidiIn'), 'out': value('hrMidiOut'), 'clock': cdp.evaluate('document.getElementById("hrMidiClock").checked')}
    require(out['as_it_comes']['port'] == 'Off' and out['as_it_comes']['says'].startswith('Off.') and [out['as_it_comes'][k] for k in ('in', 'out', 'clock')] == ['all', '1', True], f"as it comes: {out['as_it_comes']}")
    time.sleep(0.6)
    cdp.screenshot(output / 'midi-settings.png')
    require(not wrong_size(), f'controls of another size: {wrong_size()}')
    # the channels, at once, and unsaved until they are kept
    n = here()
    choose('hrMidiIn', '5')
    page.wait('__pedal.midi.get(1) === 5 && !document.querySelector("#settings .gdnote").hidden && ' + quiet, 'the channel received on')
    choose('hrMidiOut', 'off')
    page.wait('__pedal.midi.get(2) === 255 && ' + quiet, 'nothing sent')
    cdp.evaluate('(() => { const e = document.getElementById("hrMidiClock"); e.checked = false; e.onchange({target: e}); })()')
    page.wait('__pedal.midi.get(0) === 0 && ' + quiet, 'the clock')
    require([c[:12] for c in sent(n)] == ['MIDI =010501', 'MIDI =0105ff', 'MIDI =0005ff'], f'the channels: {sent(n)}')
    # the map: shown with the blocks of the chain, changed, and only what is changed is sent
    n = here()
    cdp.evaluate('document.getElementById("hrMidiMap").click()')
    dialog('What the messages do')
    out['map'] = cdp.evaluate('document.querySelector(".mdlg").innerText')
    first = cdp.evaluate('lookOf([...S.chain.P, ...S.chain.Q][0].type).name')
    require(all(x in out['map'].upper() for x in ('PRESETS 1A TO 10C', 'SCENE', 'BYPASS', 'TAP TEMPO', 'VOLUME', 'BLOCKS', 'KNOBS OF BLOCKS')), f"the map: {out['map'][:600]}")
    names = cdp.evaluate('[...document.querySelector(".mdlg .hrmknobs select").options].map(o => o.text)')
    require(len(names) == 16 and names[0] == f'1 · {first}', f'the blocks of the chain by name: {names}')
    fields = '[...document.querySelectorAll(".mdlg .hrmrows input")]'
    require(cdp.evaluate(fields + '.map(e => e.value).join()') == '20,21,24,22,23,7,102', cdp.evaluate(fields + '.map(e => e.value).join()'))
    time.sleep(0.4)
    cdp.screenshot(output / 'midi-map.png')
    require(not wrong_size(), f'controls of another size in the map: {wrong_size()}')
    wide = cdp.evaluate('(() => { const b = document.querySelector(".mdlg"); return [b.scrollWidth <= b.clientWidth + 1, '
                        '[...b.querySelectorAll("input, select, small, b")].every(e => e.getBoundingClientRect().right <= b.getBoundingClientRect().right)]; })()')
    require(wide == [True, True], f'the map is cut off at the side: {wide}')
    for change, text in ((fields + '[0].value = "120"', 'Controllers are 0 to 119'), (fields + '[0].value = "21"', 'same controller'), (fields + '[0].value = "110"', 'same controller')):
        cdp.evaluate(change)
        press('Use it')
        page.wait(f'(document.querySelector(".mdlg .hrnote")?.textContent || "").includes({json.dumps(text)})', text)
    require(not sent(n), f'a mistake was sent: {sent(n)}')
    cdp.evaluate(fields + '[0].value = "30"; ' + fields + '[4].value = ""; (() => { const k = document.querySelector(".mdlg .hrmknobs"), i = k.querySelectorAll("input"), s = k.querySelectorAll("select"); '
                 'i[0].value = "11"; s[0].value = "2"; s[0].onchange(); k.querySelectorAll("select")[1].value = "3"; i[1].value = "10"; i[2].value = "90"; })()')
    press('Use it')
    page.wait('!document.querySelector(".mdlg") && __pedal.midi.get(3) === 30 && __pedal.midi.knob(0) === "11,1,2,10,90" && ' + quiet, 'the map on the pedal', 15)
    require(sent(n) == ['MIDI =0005ff1e1516ff1807660b01020a5a' + 'ff00000064' * 3], f'the map: {sent(n)}')
    # kept
    cdp.evaluate('document.getElementById("gsave").click()')
    page.wait(f'__pedal.saved_settings === {kept + 1} && document.querySelector("#settings .gdnote").hidden && ' + quiet, 'the settings kept', 15)
    # and not kept: back to what was saved
    choose('hrMidiIn', '9')
    page.wait('__pedal.midi.get(1) === 9 && ' + quiet, 'another channel')
    cdp.evaluate('document.getElementById("setX").click()')
    dialog('Save your changes')
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(e => /don.t save/i.test(e.innerText)).click()')
    page.wait('!document.querySelector(".mdlg") && __pedal.midi.get(1) === 5 && !document.getElementById("settings").classList.contains("on") && ' + quiet, 'back to what was saved', 20)
    require(cdp.evaluate('[__pedal.midi.get(3), __pedal.midi.get(2), __pedal.midi.knob(0)].join()') == '30,255,11,1,2,10,90', 'what was saved is another')
    # the port: asked first, then the pedal comes back with it
    opened()
    n = here()
    cdp.evaluate('document.querySelector("#hrMidi [data-hrport=on]").click()')
    dialog('Turn on MIDI over USB')
    cdp.screenshot(output / 'midi-port.png')
    press('Cancel')
    page.wait('!document.querySelector(".mdlg")', 'the question closed')
    require(not sent(n) and cdp.evaluate('__pedal.midi.port') == 0, 'the port was turned on without a yes')
    for takes, becomes, says, state in (('on', 2, 'MIDI over USB is on', 'On.'), ('refused', 3, 'MIDI is off again', 'The computer did not take it')):
        cdp.evaluate(TOASTS + f'.forEach(e => e.remove()); __pedal.midi.wanted = __pedal.midi.port = 0; __pedal.midi.takes = {becomes}; void hrMidiSay("")')
        page.wait('hrMidi.is && hrMidi.is.port === "off" && ' + quiet, 'the port off')
        n = here()
        cdp.evaluate('document.querySelector("#hrMidi [data-hrport=on]").click()')
        dialog('Turn on MIDI over USB')
        press('Turn on')
        page.wait('__pedal.sent.includes("MIDI on") && !document.querySelector(".mdlg") && ' + quiet, 'the port asked for')
        require(sent(n)[:1] == ['MIDI on'], f'the port: {sent(n)}')
        cdp.evaluate('void (async () => { await Pedal.disconnect(); onDisconnected(); await new Promise(r => setTimeout(r, 900)); await connect(); })()')      # the pedal leaves and comes back
        page.wait('S.connected && hrMidi.asked === "" && ' + quiet, 'connected again', 60)
        page.wait(toast_of(says), says, 20)
        out[takes] = cdp.evaluate(TOASTS + '.map(e => e.innerText.trim())')
        if not cdp.evaluate('document.getElementById("settings").classList.contains("on")'):
            opened()
        page.wait(f'document.getElementById("hrMidiSay").textContent.startsWith({json.dumps(state)})', state, 10)
        require(cdp.evaluate('document.querySelector("#settings .gdnote").hidden') == (takes != 'on'), 'the port that is on is not said to be unsaved, or one that is off is')
        if takes == 'on':
            n = here()
            cdp.evaluate('document.getElementById("gsave").click()')
            page.wait('document.querySelector("#settings .gdnote").hidden && ' + quiet, 'the port kept', 15)
            require('GSAVE' in sent(n), 'the port is not kept')
            cdp.evaluate('document.querySelector("#hrMidi [data-hrport=off]").click()')                     # and off again: not asked, the connection restarts as well
            page.wait('__pedal.midi.port === 0 && ' + quiet, 'the port turned off')
            cdp.evaluate('void (async () => { await Pedal.disconnect(); onDisconnected(); await new Promise(r => setTimeout(r, 900)); await connect(); })()')
            page.wait('S.connected && hrMidi.asked === "" && ' + quiet, 'connected again', 60)
            page.wait(toast_of('MIDI over USB is off'), 'said to be off', 20)
    cdp.evaluate('gdClear(); document.getElementById("setX").click()')
    page.wait('!document.getElementById("settings").classList.contains("on")', 'the settings closed')
    out['blocked'] = {c: cdp.evaluate(f'Pedal.cmd({json.dumps(c)}, "MIDI")')[0] for c in ('MIDI >c005', 'MIDI =00', 'MIDI =' + '7f' * 30, 'MIDI maybe')}
    require(all(v.startswith('ERR MINI_APP') for v in out['blocked'].values()), f"not blocked: {out['blocked']}")
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.call('Emulation.clearDeviceMetricsOverride')
    return out


def saving(page, quiet):
    """A preset whose capture is not in the library: asked by name, kept in a free slot or not; and a scene of a new preset."""
    cdp = page.cdp
    dialog = 'document.querySelector(".mdlg-body")'
    live = 'S.capSlot = -1; S.model = "A2"; __pedal.cap_slot = -1; __pedal.cap = {data: new Uint8Array(4892), trim: 0}'
    cdp.evaluate(live)
    free = cdp.evaluate('[...Array(15).keys()].find(i => !(i in __pedal.caps))')
    kept = cdp.evaluate('Object.keys(__pedal.caps).length')
    cdp.evaluate('void savePreset(6)')
    page.wait('!!' + dialog + ' && /"A2"/.test(' + dialog + '.textContent) && /not in your library/.test(' + dialog + '.textContent)', 'the capture is named')
    button(page, f'Save it in slot {free + 1}')
    page.wait(f'__pedal.presets[6] && !!__pedal.caps[{free}] && __pedal.caps[{free}].name === "A2" && __pedal.cap_slot === {free} && ' + quiet, 'the capture kept, then the preset')
    out = {'kept': cdp.evaluate(f'[__pedal.caps[{free}].name, S.capSlot, Object.keys(__pedal.caps).length]')}
    require(out['kept'] == ['A2', free, kept + 1], f"the capture: {out['kept']}")
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate(live)
    cdp.evaluate('void savePreset(7)')
    page.wait('!!' + dialog, 'asked again')
    button(page, 'Only the preset')
    page.wait('__pedal.presets[7] && ' + quiet, 'the preset alone')
    require(cdp.evaluate('Object.keys(__pedal.caps).length') == kept + 1, 'a capture was kept that the person had refused')
    page.wait(TOASTS + '.some(e => /"A2" is not in your library/.test(e.innerText))', 'the capture that is not kept is named', 20)
    cdp.evaluate('__pedal.cap = __pedal.caps[9]; __pedal.cap_slot = 9; S.capSlot = 9')
    # a scene of a new preset: the preset is saved with it, and both are said
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('void (async () => { const p = newPedalboard(4); await new Promise(r => setTimeout(r, 400)); '
                 'const b = [...document.querySelectorAll("button")].find(e => e.offsetParent && e.innerText.trim() === "Start new"); if (b) b.click(); await p; })()')
    page.wait('hrSlot === 4 && curPreset < 0 && ' + quiet, 'a new preset in a chosen slot')
    cdp.evaluate('void addFx("gate")')
    page.wait('__pedal.chain.P.length + __pedal.chain.Q.length === 1 && ' + quiet, 'a block')
    require(not cdp.evaluate('!!__pedal.presets[4]'), 'the new preset is on the pedal before it is saved')
    cdp.evaluate('void saveSnap(1)')
    page.wait('__pedal.presets[4] && curPreset === 4 && __pedal.store[4] && __pedal.store[4].scenes[1] === "1" && ' + quiet, 'the scene and its new preset', 40)
    time.sleep(1.0)
    said = [' '.join(x.split()) for x in cdp.evaluate(TOASTS + '.map(e => e.innerText)')]
    require(any('SCENE 2 AND PRESET' in x.upper() and 'ARE SAVED' in x.upper() for x in said), f'both are said: {said}')
    out['scene'] = cdp.evaluate('[__pedal.presets[4], __pedal.store[4].scenes]')
    # a preset from a file: the chain is cleared and its blocks are added, one after the other
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    doc = {'format': 'hyperrig-preset', 'version': 1, 'min_reader': 1, 'kind': 'presets', 'exported': '', 'app': 'check', 'presets': [{
        'meta': {'name': 'Imported', 'description': '', 'tags': [], 'genre': '', 'author': '', 'created': '', 'modified': '', 'id': 'urp-0123456789abcdef'},
        'compat': {'source': {}, 'needs': {'effects': ['comp', 'gate'], 'captures': [], 'irs': []}},
        'sound': {'chain': [{'id': 'b1', 'type': 'gate', 'on': True, 'params': {'umbral_db': -60, 'release_ms': 90}}, {'amp': True},
                            {'id': 'b2', 'type': 'comp', 'on': True, 'params': {'umbral_db': -30, 'ratio_x10': 30, 'ataque_ms': 9, 'release_ms': 110, 'nivel_db': 2, 'mezcla_pct': 70}}],
                  'amp': {'present': True, 'on': False, 'capture': None}, 'cab_ir': None, 'gain_db': {'in': 3, 'out': -2}, 'tempo_bpm_x10': 1300,
                  'color': None, 'scenes': [], 'active_scene': None}}]}
    cdp.evaluate('void pioImport(' + json.dumps(json.dumps(doc)) + ')')
    button(page, 'Import')
    page.wait('__pedal.chain.P.length === 1 && __pedal.chain.Q.length === 1 && __pedal.amp === 0 && ' + quiet, 'the blocks of an imported preset', 40)
    time.sleep(1.0)
    said = [' '.join(x.split()) for x in cdp.evaluate(TOASTS + '.map(e => e.innerText)')]
    out['imported'] = cdp.evaluate('[__pedal.chain.P.map(x => x.type), __pedal.chain.Q.map(x => x.type), __pedal.gain, __pedal.bpm]')
    require(not any('didn' in x or 'apply' in x for x in said), f'the import was changed: {said}')
    require(out['imported'] == [['gate'], ['comp'], [3, -2], 1300], f"the import: {out['imported']}")
    cdp.evaluate('void (async () => { await Pedal.cmd("AMPX 1", "AMPX"); await loadChain(); })()')       # for the steps that follow
    page.wait('S.ampPresent === 1 && ' + quiet, 'the amp put back')
    return out


def captures(page, quiet, output):
    '''The library of captures as a person uses it: a .nam converted, loaded and saved, trim, read back, another one, delete, a wrong file.'''
    cdp = page.cdp
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('void uploadCaptures([' + NAM.replace('__NAME__', 'My Amp') + '], null)')
    page.wait('!!__pedal.caps[0] && capJobs === null && ' + quiet, 'the capture', 180)
    out = cdp.evaluate('({name: __pedal.caps[0].name, bytes: __pedal.caps[0].data.length, pieces: __pedal.sent.filter(c => /^LDB /.test(c)).length, audio: __pedal.audio, '
                       'stopped: __pedal.stops, shown: S.model, slot: S.capSlot, level: __pedal.sent.filter(c => /^CTRIM live/.test(c))})')
    require(out['name'] == 'My Amp' and out['audio'] == 2 and out['stopped'] == 1 and out['slot'] == 0 and 400 < out['bytes'] <= 8192, f'the capture: {out}')
    close = 'if (document.getElementById("lib").classList.contains("on")) closeLib()'
    cdp.evaluate(close)
    cdp.evaluate('void applyTrim(0, -5)')
    page.wait('__pedal.caps[0].trim === -2.5 && ' + quiet, 'a trim')
    cdp.evaluate('void uploadCaptures([' + NAM.replace('__NAME__', 'Othér · 23') + '], 14)')
    page.wait('!!__pedal.caps[14] && capJobs === null && ' + quiet, 'a second one, in the last slot', 180)
    cdp.evaluate(close)
    cdp.evaluate('void useSlot(true, 0, "My Amp")')
    page.wait('__pedal.cap_slot === 0 && ' + quiet, 'a capture chosen from the list')
    out['read_back'] = cdp.evaluate('pioSlotRead(async (line, pre, tmo) => await Pedal.cmd(line, pre, tmo), "cap", 14).then(r => [r.head.name, '
                                    'r.data.every((b, i) => b === __pedal.caps[14].data[i])])')
    require(out['read_back'] == ['Other 23', True], f"read back: {out['read_back']}")
    out['deleted'] = cdp.evaluate('Pedal.cmd("CDEL 14", "CDEL")')
    require(out['deleted'] == ['CDEL ok 14'] and cdp.evaluate('Object.keys(__pedal.caps).join()') == '0,9', f"delete: {out['deleted']}")
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    cdp.evaluate('void uploadCaptures([new File([new Uint8Array(900).fill(7)], "wrong.a2l")], null)')
    page.wait('capJobs === null && ' + TOASTS + '.some(e => /failed|Couldn|0 of 1/.test(e.innerText))', 'the wrong file refused', 30)
    page.wait(quiet, 'a quiet page')
    out['after_wrong'] = cdp.evaluate('({audio: __pedal.audio, caps: Object.keys(__pedal.caps).join()})')
    require(out['after_wrong'] == {'audio': 2, 'caps': '0,9'}, f"after a wrong file: {out['after_wrong']}")
    cdp.evaluate('void openLib("cap")')
    page.wait('document.getElementById("lib").classList.contains("on")', 'the library')
    time.sleep(1.0)
    out['picture'] = cdp.screenshot(output / 'captures.png')['path']
    cdp.evaluate(close)
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    return out


def settings_category(page, name):
    selector = f'#settings [data-hr-settings="{name}"]'
    if page.cdp.evaluate(f'!!document.querySelector({json.dumps(selector)})'):
        page.cdp.click(selector)


def meter_disconnect(page, quiet, output):
    """An unplug during the permitted LVL poll must not reject an unobserved background task."""
    cdp = page.cdp
    cdp.evaluate('clearInterval(lvlTimer)')
    page.wait(quiet + ' && !lvlTicking', 'idle before the interrupted meter command')
    errors = cdp.evaluate('__errors.length')
    cdp.evaluate('__pedal.silent = /^LVL$/; S.lvlSubOk = false; S.lvlFull = true; void lvlTick()')
    page.wait('!!Pedal.cur && __pedal.sent.at(-1) === "LVL"', 'pending LVL')
    cdp.evaluate('__pedal.unplug()')
    page.wait('!S.connected && !lvlTicking && !Pedal.busy', 'the meter request cancelled')
    cdp.evaluate('new Promise(resolve => setTimeout(resolve, 100))')
    require(cdp.evaluate('__errors.length') == errors, f'LVL disconnect caused a page error: {cdp.evaluate("__errors")}')
    cdp.evaluate('__pedal.silent = null; void connect()')
    page.wait(quiet + ' && !!lvlTimer', 'reconnected after interrupted LVL', 60)
    return {'cancelled_commands': ['LVL'], 'reconnected': True, 'new_page_errors': 0}


def clock_speed(page, quiet, output):
    """The processor's speed in the settings: what the pedal says, the test asked for and not started without a yes, the pedal away and
    back with what its test found, and the way back to the standard speed. The simulated pedal answers; no clock is tested here."""
    cdp = page.cdp
    cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1360, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
    sent = lambda since: [c for c in cdp.evaluate('__pedal.sent')[since:] if c.startswith('CLKTEST') or c.startswith('CLKSTATE ')]
    here = lambda: len(cdp.evaluate('__pedal.sent'))
    toast_of = lambda text: f'{TOASTS}.some(e => e.textContent.includes({json.dumps(text)}))'
    says = lambda: cdp.evaluate('document.getElementById("hrClockSay").textContent')
    away_and_back = 'void (async () => { await Pedal.disconnect(); onDisconnected(); await new Promise(r => setTimeout(r, 900)); await connect(); })()'

    def opened():
        page.wait(quiet, 'a quiet page')
        if not cdp.evaluate('document.getElementById("settings").classList.contains("on")'):
            cdp.evaluate('document.getElementById("setBtn").click()')
        page.wait('document.getElementById("settings").classList.contains("on") && !!HR_CLOCK.is', 'the clock read with the settings', 15)
        settings_category(page, 'maintenance')
        cdp.evaluate('document.getElementById("hrClock").scrollIntoView()')

    def dialog(title):
        page.wait(f'/{title}/i.test(document.querySelector(".mdlg h2")?.textContent || "")', title, 10)

    def press(text):
        cdp.evaluate(f'[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim().toLowerCase() === {json.dumps(text.lower())}).click()')

    out = {}
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.clock.mhz = 360; __pedal.clock.steps = ["ok", "untested", "untested", "untested"]; HR_CLOCK.is = null')
    opened()
    require(cdp.evaluate('!!document.getElementById("hrClock").getClientRects().length'), 'the section is not shown')
    out['as_it_comes'] = says()
    require('360 MHz' in out['as_it_comes'] and 'not been tested' in out['as_it_comes'], f'a pedal that was not tested: {out["as_it_comes"]}')
    require(cdp.evaluate('document.getElementById("hrClockBack").hidden'), 'the way back offered to a pedal at the standard speed')
    cdp.screenshot(output / 'clock-standard.png')
    n = here()
    cdp.evaluate('document.getElementById("hrClockTest").click()')
    dialog('Test this pedal')
    cdp.screenshot(output / 'clock-question.png')
    press('Cancel')
    page.wait('!document.querySelector(".mdlg")', 'the question closed')
    require(not sent(n), f'the test started without a yes: {sent(n)}')
    for found, steps, toast, text in ((396, ['ok', 'ok', 'ok'], 'runs at 396 MHz now', 'Faster: 396 MHz'),
                                     (360, ['bad', 'untested', 'untested'], 'No faster speed passed', 'found no faster speed')):
        cdp.evaluate(TOASTS + f'.forEach(e => e.remove()); __pedal.clock.mhz = 360; __pedal.clock.steps = ["ok", "untested", "untested", "untested"];'
                     f' __pedal.clock.test = {json.dumps([found] + steps)}; void hrClockRead()')
        page.wait('HR_CLOCK.is && HR_CLOCK.is.mhz === 360 && !HR_CLOCK.is.tested && ' + quiet, 'the standard speed read')
        n = here()
        cdp.evaluate('document.getElementById("hrClockTest").click()')
        dialog('Test this pedal')
        press('Test')
        page.wait('__pedal.sent.includes("CLKTEST 15") && HR_CLOCK.asked === "test" && !document.querySelector(".mdlg")', 'the test asked for')
        require(sent(n) == ['CLKTEST 15'], f'the test: {sent(n)}')
        require('testing its speeds' in says() and cdp.evaluate('document.getElementById("hrClockTest").disabled'), 'the section during the test')
        cdp.evaluate(away_and_back)      # the pedal leaves and comes back
        page.wait('S.connected && HR_CLOCK.asked === "" && ' + quiet, 'connected again', 60)
        page.wait(toast_of(toast), toast, 20)
        if not cdp.evaluate('document.getElementById("settings").classList.contains("on")'):
            opened()
        out[str(found)] = says()
        require(text in out[str(found)], f'after the test: {out[str(found)]}')
        require(not cdp.evaluate('document.getElementById("hrClockBack").hidden'), 'no way back after a test')
    cdp.screenshot(output / 'clock-tested.png')
    # The way back, from a pedal that runs faster.
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.clock.mhz = 396; __pedal.clock.steps = ["ok", "ok", "ok", "ok"]; void hrClockRead()')
    page.wait('HR_CLOCK.is && HR_CLOCK.is.mhz === 396 && ' + quiet, 'the faster speed read')
    n = here()
    cdp.evaluate('document.getElementById("hrClockBack").click()')
    dialog('Go back to the standard speed')
    press('Cancel')
    page.wait('!document.querySelector(".mdlg")', 'the question closed')
    require(not sent(n), f'the speed changed without a yes: {sent(n)}')
    cdp.evaluate('document.getElementById("hrClockBack").click()')
    dialog('Go back to the standard speed')
    press('Standard speed')
    page.wait('HR_CLOCK.is && HR_CLOCK.is.mhz === 360 && HR_CLOCK.asked === "" && ' + quiet, 'the standard speed again', 30)
    require(sent(n) == ['CLKSTATE RESET'], f'the way back: {sent(n)}')
    page.wait(toast_of('runs at 360 MHz again'), 'the way back said', 20)
    out['back'] = says()
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); document.getElementById("setX").click()')
    page.wait('!document.getElementById("settings").classList.contains("on")', 'the settings closed')
    cdp.call('Emulation.clearDeviceMetricsOverride')
    return out


def bluetooth_start(page, quiet, output):
    """Bluetooth left out of the pedal's start, in the settings: what the pedal says, nothing changed without a yes, the wish kept beside
    USB audio's and the pedal restarted, and the way back. The simulated pedal answers; no pedal restarts and no Bluetooth is turned off
    here."""
    cdp = page.cdp
    cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1360, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
    sent = lambda since: [c for c in cdp.evaluate('__pedal.sent')[since:] if c.startswith('HRFEAT ')]
    here = lambda: len(cdp.evaluate('__pedal.sent'))
    toast_of = lambda text: f'{TOASTS}.some(e => e.textContent.includes({json.dumps(text)}))'
    says = lambda: cdp.evaluate('document.getElementById("hrBtStartSay").textContent')
    button = lambda which: f'[...document.querySelectorAll("#hrBtStart [data-hrbts]")].find(b => b.dataset.hrbts === {json.dumps(which)})'
    pressed = lambda: cdp.evaluate('([...document.querySelectorAll("#hrBtStart [data-hrbts]")].find(b => b.getAttribute("aria-pressed") === "true") || {dataset: {}}).dataset.hrbts')
    away_and_back = 'void (async () => { await Pedal.disconnect(); onDisconnected(); await new Promise(r => setTimeout(r, 900)); await connect(); })()'

    def opened():
        page.wait(quiet, 'a quiet page')
        if not cdp.evaluate('document.getElementById("settings").classList.contains("on")'):
            cdp.evaluate('document.getElementById("setBtn").click()')
        page.wait('document.getElementById("settings").classList.contains("on") && !!HR_BTS.is', 'the wishes read with the settings', 15)
        settings_category(page, 'connections')
        cdp.evaluate('document.getElementById("hrBtStart").scrollIntoView()')

    def dialog(title):
        page.wait(f'/{title}/i.test((document.querySelector(".mdlg h2") || {{}}).textContent || "")', title, 10)

    def press(text):
        cdp.evaluate(f'[...document.querySelectorAll(".mdlg button")].find(e => e.innerText.trim().toLowerCase() === {json.dumps(text.lower())}).click()')

    def restarted(since, asked, words, toast):
        page.wait(f'__pedal.sent.slice({since}).includes("HRFEAT go") && HR_BTS.asked === {json.dumps(asked)} && !document.querySelector(".mdlg")', 'the restart asked for')
        require(sent(since) == words, f'{asked}: {sent(since)}')
        require('restarting' in says() and cdp.evaluate(button('on') + '.disabled && ' + button('off') + '.disabled'), 'the section during the restart')
        cdp.evaluate(away_and_back)      # the pedal leaves and comes back
        page.wait('S.connected && HR_BTS.asked === "" && ' + quiet, 'connected again', 60)
        page.wait(toast_of(toast), toast, 20)
        if not cdp.evaluate('document.getElementById("settings").classList.contains("on")'):
            opened()

    out = {}
    # USB audio is wished on this pedal, so that its bit is seen to stay.
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.features = {want: 1, now: 1, can: 3}; HR_BTS.is = null')
    opened()
    require(cdp.evaluate('!!document.getElementById("hrBtStart").getClientRects().length'), 'the section is not shown')
    out['as_it_comes'] = says()
    require(out['as_it_comes'].startswith('On.') and pressed() == 'on', f'a pedal with Bluetooth: {out["as_it_comes"]} {pressed()}')
    cdp.screenshot(output / 'bluetooth-start-on.png')
    n = here()
    cdp.evaluate(button('off') + '.click()')
    dialog('Start the pedal without Bluetooth')
    cdp.screenshot(output / 'bluetooth-start-question.png')
    press('Cancel')
    page.wait('!document.querySelector(".mdlg")', 'the question closed')
    require(not sent(n), f'changed without a yes: {sent(n)}')
    cdp.evaluate(button('off') + '.click()')
    dialog('Start the pedal without Bluetooth')
    press('Turn off and restart')
    restarted(n, 'off', ['HRFEAT 3', 'HRFEAT go'], 'started without Bluetooth')
    out['off'] = says()
    require(out['off'].startswith('Off since') and 'hold A and B' in out['off'] and pressed() == 'off', f'a pedal without Bluetooth: {out["off"]} {pressed()}')
    cdp.screenshot(output / 'bluetooth-start-off.png')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    n = here()
    cdp.evaluate(button('on') + '.click()')
    dialog('Start the pedal with Bluetooth again')
    press('Turn on and restart')
    restarted(n, 'on', ['HRFEAT 1', 'HRFEAT go'], 'started with Bluetooth again')
    out['on'] = says()
    require(out['on'].startswith('On.') and pressed() == 'on', f'Bluetooth again: {out["on"]} {pressed()}')
    # A pedal that was brought back by its own switches says so, and a firmware that does not know the bit shows nothing.
    cdp.evaluate('__pedal.features = {want: 0, now: 2, can: 3}; void hrBtsRead()')
    page.wait('HR_BTS.is && HR_BTS.is.now === 2 && ' + quiet, 'off now, on at the next start')
    out['next'] = says()
    require(out['next'].startswith('Off now'), f'off now and wished on: {out["next"]}')
    cdp.evaluate('__pedal.features = {want: 0, now: 0, can: 1}; void hrBtsRead()')
    page.wait('document.getElementById("hrBtStart").hidden && ' + quiet, 'hidden for a firmware without the bit')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.features = {want: 0, now: 0, can: 3}; document.getElementById("setX").click()')
    page.wait('!document.getElementById("settings").classList.contains("on")', 'the settings closed')
    cdp.call('Emulation.clearDeviceMetricsOverride')
    return out


def settings_navigation(page, quiet, output):
    """Categories preserve controls and live changes, including late desktop sections and narrow layouts."""
    cdp = page.cdp
    if not cdp.evaluate('!!document.querySelector(".hrsettings-nav")'):
        return {'available': False}
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); document.getElementById("setBtn").click()')
    page.wait('!!hrMidi.is && !!HR_BTS.is && ' + quiet, 'the settings read')
    settings_category(page, 'connections')
    # A pedal whose firmware has neither USB audio nor the choice of its Bluetooth start: nothing to show here, and that is said.
    cdp.evaluate('HR_UAC.is = null; hrUacShow(); HR_BTS.is = null; hrBtsShow()')
    page.wait('!document.querySelector(".hrsettings-empty").hidden', 'unsupported connection settings explained')
    require(not cdp.evaluate('!!document.getElementById("hrUac").getClientRects().length'), 'unsupported USB audio shown')
    require(not cdp.evaluate('!!document.getElementById("hrBtStart").getClientRects().length'), 'an unsupported Bluetooth choice shown')
    # The simulated pedal has no UAC transport: exercise its supported UI with a parsed protocol response, without sending a command.
    cdp.evaluate('HR_UAC.is = hrUacParse(["UAC 0 0 0 0 0 0 0 0 0 0"]); hrUacShow(); void hrBtsRead()')
    page.wait('document.querySelector(".hrsettings-empty").hidden && !!HR_BTS.is && ' + quiet, 'supported connection settings shown')
    groups = {'sound': ['geq', 'hpf', 'spill'], 'controls': ['fsBtn', 'hrMidi'], 'connections': ['hrUac', 'hrBtStart'],
              'presets': ['hrBook', 'hrCopies'], 'app': ['kbdShort', 'tourBtn'], 'maintenance': ['audioBtn', 'reportBtn']}
    cdp.evaluate('window.__settingsBefore = gdLinesG().join("\\n"); window.__settingsControls = [...document.querySelectorAll("#settings input, #settings select")];')
    sent = cdp.evaluate('__pedal.sent.length')
    for group, ids in groups.items():
        settings_category(page, group)
        seen = cdp.evaluate('(' + json.dumps(ids) + ').map(id => !!document.getElementById(id).getClientRects().length)')
        require(all(seen), f'{group} has hidden controls: {dict(zip(ids, seen))}')
        require(cdp.evaluate('document.querySelectorAll(".hrsettings-choice[aria-pressed=true]").length') == 1, 'more than one selected category')
        require(cdp.evaluate('gdLinesG().join("\\n") === __settingsBefore && __settingsControls.every(e => e.isConnected)'), 'navigation replaced state or controls')
        cdp.screenshot(output / f'settings-{group}.png')
    require(not [c for c in cdp.evaluate('__pedal.sent')[sent:] if c == 'GSAVE' or re.match(r'^(?:GEQ|HPF|LIM|SPILL|GLIDE|SPUR|MIDI|GTR|UAC) ', c)], 'category navigation changed the pedal')
    cdp.evaluate('(() => { const s = document.createElement("section"); s.id = "hrSettingsLateCheck"; s.innerHTML = "<h3>Late section</h3><button>Test action</button>"; document.querySelector("#settings .dfoot").before(s); })()')
    page.wait('!!document.querySelector("#hrSettingsLateCheck button").getClientRects().length', 'a late maintenance section')
    settings_category(page, 'sound')
    require(not cdp.evaluate('!!document.getElementById("hrSettingsLateCheck").getClientRects().length'), 'late section escaped its category')
    cdp.evaluate('document.getElementById("hrSettingsLateCheck").remove()')
    cdp.evaluate('document.querySelector("[data-hr-settings=sound]").focus()')
    cdp.call('Input.dispatchKeyEvent', {'type': 'keyDown', 'key': 'ArrowRight', 'code': 'ArrowRight'})
    page.wait('document.activeElement.dataset.hrSettings === "controls" && document.activeElement.getAttribute("aria-pressed") === "true"', 'keyboard category selection')
    cdp.call('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': 'ArrowRight', 'code': 'ArrowRight'})
    for width in (360, 768, 1360):
        cdp.call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': 850, 'deviceScaleFactor': 1, 'mobile': False})
        time.sleep(0.3)
        settings_category(page, 'sound')
        size = cdp.evaluate('(() => { const b = document.querySelector("#settings .dbox"), f = document.querySelector("#settings .dfoot").getBoundingClientRect(); return {overflow: b.scrollWidth > b.clientWidth + 1, save: f.top >= 0 && f.bottom <= innerHeight + 1}; })()')
        require(not size['overflow'] and size['save'], f'settings at {width}px: {size}')
        cdp.screenshot(output / f'settings-sound-{width}.png')
        if cdp.evaluate('document.body.classList.contains("ph")'):
            settings_category(page, 'app')
            require(not cdp.evaluate('!!document.getElementById("kbdShort").closest("section").getClientRects().length'), 'an empty keyboard section is shown on the phone')
            require(cdp.evaluate('!!document.getElementById("tourBtn").getClientRects().length'), 'help is hidden on the phone')
            cdp.screenshot(output / f'settings-app-{width}.png')
            settings_category(page, 'sound')
    cdp.evaluate('document.getElementById("setX").click(); delete window.__settingsBefore; delete window.__settingsControls;')
    page.wait('!document.getElementById("settings").classList.contains("on")', 'settings closed')
    return {'groups': list(groups), 'widths': [360, 768, 1360], 'late_section': True, 'keyboard': True, 'navigation_writes': 0}


def global_settings(page, quiet, output):
    """The settings for every preset: shown as the pedal has them, changed, kept, taken back; the EQ off, on and flat; what has no room and what is refused."""
    cdp, at = page.cdp, '__pedal.globals'
    el = lambda name: f'document.getElementById("{name}")'
    press = lambda band, key, times=1: cdp.evaluate(f'(() => {{ const k = document.querySelectorAll("#geq .knob")[{band}]; for (let i = 0; i < {times}; i++) '
                                                    f'k.dispatchEvent(new KeyboardEvent("keydown", {{key: "{key}", bubbles: true}})); }})()')
    choose = lambda what, value='': cdp.evaluate(f'(() => {{ const e = {el(what)}; if (e.type === "checkbox") e.click(); else {{ e.value = "{value}"; e.dispatchEvent(new Event("change", {{bubbles: true}})); }} }})()')
    shown = lambda: cdp.evaluate('({knobs: [...document.querySelectorAll("#geq .knob")].map(k => +k.getAttribute("aria-valuenow")), off: document.querySelectorAll("#geq .knob.hroff").length, '
                                 f'on: {el("hrEqOn")}.checked, can: !{el("hrEqOn")}.disabled, flat: !{el("hrEqFlat")}.disabled, say: {el("hrEqSay")}.textContent, '
                                 f'note: !document.querySelector("#settings .gdnote").hidden, hot: {el("gsave")}.classList.contains("gdhot")}})')
    values = lambda: cdp.evaluate('[' + ', '.join([el('hpf') + '.value', el('limOn') + '.checked', el('limThr') + '.value', el('limRel') + '.value', el('spill') + '.checked',
                                                   el('snapGlide') + '.checked', el('spur') + '.checked']) + ']')
    toasts = lambda: [' '.join(x.split()) for x in cdp.evaluate(TOASTS + '.map(e => e.innerText)')]
    top = lambda: cdp.evaluate('document.querySelector("#settings .dbox").scrollTo(0, 0)')
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); void loadGlobal()')
    page.wait('S.geq && S.lim && S.spur && ' + quiet, 'the settings read')
    cdp.evaluate(el('setBtn') + '.click()')
    page.wait(el('settings') + '.classList.contains("on") && ' + quiet, 'the settings')
    first = shown()
    require(first == {'knobs': [0] * 5, 'on': False, 'can': False, 'flat': False, 'off': 0, 'say': '', 'note': False, 'hot': False}, f'a flat EQ: {first}')
    seen = cdp.evaluate('({text: document.querySelector("#settings .hrall").innerText, sections: ["limSec", "spurRow", "snapGlideRow"].map(x => document.getElementById(x).style.display !== "none"), '
                        'hpf: document.getElementById("hpf").options.length})')
    require('every preset' in seen['text'] and 'Save to pedal' in seen['text'] and seen['sections'] == [True] * 3 and seen['hpf'] == 22 and values() == ['55', True, '-3', '100', True, True, True], f'the settings: {seen} {values()}')
    n = cdp.evaluate('__pedal.sent.length')
    press(0, 'ArrowUp', 3)
    page.wait(at + '.geq[0] === 3', 'a band')
    press(2, 'PageDown')
    page.wait(at + '.geq[2] === -2 && ' + quiet, 'another band')
    now = shown()
    require(now['knobs'] == [3, 0, -2, 0, 0] and now['on'] and now['can'] and now['flat'] and now['note'] and now['hot'], f'an EQ in use, not saved: {now}')
    settings_category(page, 'app')
    require(cdp.evaluate('gdDirty && !document.querySelector("#settings .gdnote").hidden && !!document.getElementById("gsave").getClientRects().length'), 'unsaved changes disappeared in another category')
    settings_category(page, 'sound')
    require(shown()['knobs'] == [3, 0, -2, 0, 0], 'switching category discarded live values')
    top()
    cdp.screenshot(output / 'settings-eq.png')
    choose('hrEqOn')
    page.wait(at + '.geq.every(v => v === 0) && !HR_EQ.busy && ' + quiet, 'the EQ off')
    now = shown()
    require(now['knobs'] == [3, 0, -2, 0, 0] and now['off'] == 5 and not now['on'] and now['can'] and 'kept' in now['say'], f'the EQ off: {now}')
    cdp.screenshot(output / 'settings-eq-off.png')
    cdp.evaluate('void loadGlobal()')
    page.wait(quiet, 'read again')
    require(shown()['off'] == 5, 'the values of an EQ that is off are not kept')
    choose('hrEqOn')
    page.wait(at + '.geq.join() === "3,0,-2,0,0" && !HR_EQ.busy && ' + quiet, 'the EQ on again')
    saved = cdp.evaluate('__pedal.saved_settings')
    cdp.click('#gsave')
    page.wait(f'__pedal.saved_settings === {saved + 1} && !gdDirty', 'kept in the pedal')
    require(not shown()['note'], 'what is saved is called unsaved')
    # flat, and back
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); ' + el('hrEqFlat') + '.click()')
    page.wait(at + '.geq.every(v => v === 0) && ' + quiet, 'flat')
    require(shown()['knobs'] == [0] * 5 and not shown()['can'], f'flat: {shown()}')
    button(page, 'Undo', NOTICE_BUTTONS)
    page.wait(at + '.geq.join() === "3,0,-2,0,0" && !HR_EQ.busy && ' + quiet, 'flat undone')
    # the others, each as its control has it
    for what, value, held in (('hpf', '80', 'hpf === 80'), ('limThr', '-30', 'lim.thr === -30'), ('limRel', '500', 'lim.rel === 500'), ('limOn', '', 'lim.on === 0'), ('spill', '', 'spill === 0'),
                              ('snapGlide', '', 'snap === 0'), ('spur', '', 'spur === 0')):
        choose(what, value)
        page.wait(f'{at}.{held} && ' + quiet, f'the setting {what}')
    require(cdp.evaluate(el('limThr') + '.disabled && ' + el('limRel') + '.disabled && gdDirty'), 'the limiter off')
    # the input's low-pass, HyperRig's own setting (HRSET): beside the high-pass, off at first; changed at once, and unsaved as the others are
    lpf = cdp.evaluate('({shown: !' + el('hrLpfL') + '.hidden, after: ' + el('hpf') + '.closest("label").nextElementSibling === ' + el('hrLpfL') + ', value: ' + el('hrLpf') + '.value, '
                       'options: [...' + el('hrLpf') + '.options].map(o => o.textContent), says: ' + el('hrLpfL') + '.title})')
    require(lpf['shown'] and lpf['after'] and lpf['value'] == '0' and lpf['options'][:3] == ['Off', '3 kHz', '3.5 kHz'] and lpf['options'][-1] == '12 kHz' and len(lpf['options']) == 20
            and 'before the amp' in lpf['says'], f'the low-pass: {lpf}')
    choose('hrLpf', '6000')
    page.wait('__pedal.hrset.lpf === 6000 && __pedal.sent.includes("HRSET lpf=6000") && ' + el('hrLpf') + '.value === "6000" && ' + quiet, 'the low-pass at 6 kHz')
    require(cdp.evaluate('gdDirty && gdLinesG().includes("HRSET lpf=6000") && gdLinesG().includes("HRSET press=0")'), 'the low-pass is not among the unsaved settings')
    top()
    cdp.screenshot(output / 'settings-changed.png')
    # closed without saving: asked, and the pedal goes back to what was saved
    cdp.evaluate(el('setX') + '.click()')
    page.wait('!!document.querySelector(".mdlg")', 'the question')
    cdp.evaluate('[...document.querySelectorAll(".mdlg button")].find(b => /Don.t save/.test(b.innerText)).click()')
    page.wait(TOASTS + '.some(e => /back to what you had saved/i.test(e.innerText)) && ' + quiet, 'back to what was saved', 40)
    require(cdp.evaluate('JSON.stringify({...__pedal.globals, pages: 0, cal: 0}) === __pedal.kept') and values() == ['55', True, '-3', '100', True, True, True] and shown()['knobs'] == [3, 0, -2, 0, 0],
            f"after the way back: {cdp.evaluate('__pedal.globals')} {values()} {shown()}")
    require(cdp.evaluate('__pedal.hrset.lpf === 0 && __pedal.sent.includes("HRSET lpf=0") && ' + el('hrLpf') + '.value === "0"'), 'the low-pass did not go back with the others')
    lines = [c for c in cdp.evaluate('__pedal.sent')[n:] if re.match(r'(?:GEQ|HPF|LIM|SPILL|GLIDE|SPUR) ', c)]
    require(len(lines) >= 20 and cdp.evaluate('__pedal.refused_globals') == 0, f'a line the pedal refused: {lines}')
    # no room: a band that comes on is not sent, one that is on goes on
    page.wait(quiet, 'a quiet page')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove()); __pedal.ticks = 21400; ' + el('setBtn') + '.click()')
    page.wait('S.cpu[0] >= 22500 && ' + quiet, 'a full pedal')
    n = cdp.evaluate('__pedal.sent.length')
    press(4, 'ArrowUp')
    page.wait(TOASTS + '.some(e => /room/i.test(e.innerText))', 'no room, said')
    press(0, 'ArrowUp')
    page.wait(at + '.geq[0] === 4 && ' + quiet, 'a band that is on already')
    require(shown()['knobs'] == [4, 0, -2, 0, 0] and not [c for c in cdp.evaluate('__pedal.sent')[n:] if c.startswith('GEQ 4')], 'a band without room was sent')
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    choose('hrLpf', '5000')
    page.wait(TOASTS + '.some(e => /low-pass/i.test(e.innerText))', 'no room for the low-pass, said')
    require(cdp.evaluate('__pedal.hrset.lpf === 0 && ' + el('hrLpf') + '.value === "0"') and not [c for c in cdp.evaluate('__pedal.sent')[n:] if c.startswith('HRSET lpf=5')],
            'a low-pass without room was sent')
    cdp.evaluate('__pedal.ticks = 0')
    page.wait('S.cpu[0] < 5000 && ' + quiet, 'room again')
    # refused by the pedal, and an answer that is not one: the page shows what the pedal has
    for answer in ('ERR GEQ usage', 'GEQ 1 2'):
        cdp.evaluate(TOASTS + f'.forEach(e => e.remove()); __pedal.wrong = {json.dumps(answer)}')
        press(1, 'ArrowUp', 5)
        page.wait(TOASTS + '.some(e => /did not take/i.test(e.innerText)) && ' + quiet, 'a refusal, said')
        cdp.evaluate('__pedal.wrong = null')
        require(shown()['knobs'] == [4, 0, -2, 0, 0], f'after a refusal: {shown()}')
    press(1, 'ArrowUp')
    page.wait(at + '.geq[1] === 1 && ' + quiet, 'and then it is taken')
    # stereo is told
    cdp.evaluate('S.stw = {...(S.stw || {}), w: 100}; hrEqShow()')
    require('mono' in shown()['say'], 'stereo with an EQ in use')
    cdp.evaluate('S.stw.w = 0; hrEqShow()')
    # left as it was
    cdp.evaluate(el('hrEqFlat') + '.click()')
    page.wait(at + '.geq.every(v => v === 0) && ' + quiet, 'flat')
    cdp.click('#gsave')
    page.wait('!gdDirty', 'kept')
    out = {'sent': len(lines), 'kinds': sorted({c.split(' ')[0] for c in lines}), 'toasts': toasts()}
    cdp.evaluate(el('setX') + '.click(); ' + TOASTS + '.forEach(e => e.remove())')
    page.wait('!' + el('settings') + '.classList.contains("on")', 'the settings closed')
    return out


def calibration(page, quiet, output):
    """The calibration of the input: it listens, suggests, and sets the trim only when asked; another capture, no sound, the end by itself."""
    cdp, out = page.cdp, {}
    el = lambda name: f'document.getElementById("{name}")'
    listens = 'Cal.open && __pedal.globals.cal.running === 1 && ' + quiet
    closed = '!Cal.open && __pedal.globals.cal.running === 0 && ' + quiet
    reading = lambda peak, rms: cdp.evaluate(f'__pedal.tell(__pedal.reading({peak}, {rms}))')

    def begin():
        page.wait(quiet, 'a quiet page')
        cdp.evaluate(TOASTS + '.forEach(e => e.remove()); ' + el('ampCal') + '.click()')
        page.wait(listens, 'the calibration listens')

    page.wait(quiet, 'a quiet page')
    cdp.click('[data-id="amp"]')
    page.wait('S.audio === 2 && !!' + el('ampCal'), 'the amp panel')
    slot, gain = cdp.evaluate('__pedal.cap_slot'), cdp.evaluate('__pedal.gain')
    cdp.evaluate('__pedal.gain = [0, 0]')
    begin()
    page.wait('/[0-9]/.test(' + el('calNow') + '.textContent)', 'the level of the input')
    text = cdp.evaluate(el('calm') + '.innerText')
    require('listens' in text and 'dBFS' not in text and 'dBu' not in text and cdp.evaluate(el('calNext') + '.disabled'), f'the first step: {text!r}')
    for peak, rms in ((-200, -260), (-120, -190), (-300, -350)):
        reading(peak, rms)
    page.wait(el('calWin') + '.textContent === "3" && ' + el('calPk') + '.textContent.includes("12.0") && !' + el('calNext') + '.disabled', 'three readings, the loudest of them')
    cdp.screenshot(output / 'calibrate-listen.png')
    n = cdp.evaluate('__pedal.sent.length')
    cdp.click('#calNext')
    page.wait('Cal.phase === 2 && __pedal.globals.cal.running === 0 && ' + el('calApply') + '.style.display === ""', 'the suggestion')
    out['said'] = ' '.join(cdp.evaluate(el('calRes') + '.innerText').split())
    cdp.screenshot(output / 'calibrate-result.png')
    sent = cdp.evaluate('__pedal.sent')[n:]
    require('6.0 dB' in out['said'] and cdp.evaluate(f'__pedal.caps[{slot}].trim') == 0 and sent.count('CALIB stop') == 1 and not [c for c in sent if c.startswith('CTRIM')], f"the suggestion: {out['said']} {sent}")
    cdp.click('#calApply')
    page.wait(f'__pedal.caps[{slot}].trim === -6 && !Cal.open && ' + quiet, 'the trim')
    # right as it is, with the input gain of the preset: nothing to set
    cdp.evaluate('__pedal.gain = [4, 0]')
    begin()
    reading(-160, -190)
    page.wait('!' + el('calNext') + '.disabled', 'a reading')
    cdp.click('#calNext')
    page.wait('Cal.phase === 2 && /nothing to change/.test(' + el('calRes') + '.innerText) && /input gain of .?4/.test(' + el('calRes') + '.innerText)', 'the trim is right')
    require(cdp.evaluate(el('calApply') + '.style.display') == 'none', 'a trim that is right is offered')
    cdp.click('#calX')
    page.wait(closed, 'closed')
    # no sound at all
    begin()
    reading(-999, -999)
    page.wait('!' + el('calNext') + '.disabled && /Nothing is heard/.test(' + el('calRes') + '.innerText)', 'nothing heard')
    cdp.click('#calNext')
    page.wait('/No sound was heard/.test(' + el('calRes') + '.innerText)', 'no suggestion without sound')
    cdp.click('#calX')
    page.wait(closed, 'closed')
    # another capture plays: what was found is not for it
    begin()
    reading(-200, -260)
    page.wait('!' + el('calNext') + '.disabled', 'a reading')
    cdp.evaluate('__pedal.cap_slot = 14')
    reading(-150, -200)
    page.wait(closed + ' && ' + TOASTS + '.some(e => /another capture/i.test(e.innerText))', 'another capture')
    cdp.evaluate(f'__pedal.cap_slot = {slot}')
    # it ends by itself
    begin()
    cdp.evaluate('__pedal.globals.cal.running = 0; __pedal.tell("ERR CALIB stopped (timeout)")')
    page.wait('!Cal.open && ' + TOASTS + '.some(e => /3 minutes/i.test(e.innerText))', 'the end by itself')
    # given up, and a reading that comes late is passed over
    begin()
    cdp.click('#calX')
    page.wait(closed, 'given up')
    reading(-100, -150)
    page.wait(quiet, 'a quiet page')
    require(not cdp.evaluate('Cal.open'), 'a late reading opens it')
    cdp.evaluate(f'void applyTrim({slot}, 0)')
    cdp.evaluate(f'__pedal.gain = {gain}')
    page.wait(f'__pedal.caps[{slot}].trim === 0 && ' + quiet, 'the trim as it was')
    out['sent'] = sorted({c for c in cdp.evaluate('__pedal.sent') if c.startswith('CALIB')})
    require(out['sent'] == ['CALIB start', 'CALIB stop'], f"the words of the calibration: {out['sent']}")
    cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
    return out


def stage_far(page, output):
    """The stage view for two metres (app/mini/product-stage.js), at the sizes of a tablet across and upright: two rows of large tiles, names that
    fit and are never cut, lock and close large and above the tiles; the bank's steps and a preset of it; Quick EQ, live, and closed by Escape
    with the stage view still open; the tuner over the whole screen."""
    cdp, out = page.cdp, {}
    look = '''(() => { const vis = e => !!e.offsetParent, r = e => e.getBoundingClientRect();
      const tiles = [...document.querySelectorAll("#stage .hrsttile, #stage .sttile, #stage .hrsthalf")].filter(vis);
      const names = [...document.querySelectorAll("#stage .hrfit, #stFs .sttile .big")].filter(vis);
      const top = Math.min(...tiles.map(t => r(t).top)), head = ["stLock", "stClose"].map(id => r(document.getElementById(id)));
      return JSON.stringify({tiles: tiles.length, rows: new Set(tiles.map(t => Math.round(r(t).top))).size, smallest: Math.round(Math.min(...tiles.map(t => r(t).height))),
        font: Math.min(...names.map(n => parseFloat(getComputedStyle(n).fontSize))),
        cut: names.filter(n => n.scrollWidth > n.clientWidth + 1 || n.scrollHeight > n.clientHeight + 1).map(n => n.textContent),
        targets: head.map(b => [Math.round(b.width), Math.round(b.height)]), above: head.every(b => b.bottom + 8 <= top),
        lay: document.getElementById("stage").dataset.hrlay, bank: typeof hrStBank === "function" ? hrStBank() : null,
        upper: !document.getElementById("hrStTop").hidden || !document.getElementById("stFs").hidden}); })()'''
    try:
        for w, h in ((1180, 820), (820, 1180)):
            cdp.call('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})
            time.sleep(0.8)
            cdp.evaluate('stSig = ""; stRender()')
            time.sleep(0.8)
            seen = out[f'{w}x{h}'] = json.loads(cdp.evaluate(look))
            cdp.screenshot(output / f'stage-{w}x{h}.png')
            # in Presets the upper row is the preset's scenes: none when it has fewer than two, and the bank alone fills the view
            require(seen['tiles'] >= 3 and seen['rows'] >= (2 if seen['upper'] else 1) and seen['smallest'] >= 150 and seen['font'] >= 28 and not seen['cut']
                    and all(x >= 56 and y >= 56 for x, y in seen['targets']) and seen['above'], f'the stage view at {w}x{h}: {seen}')
        cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1180, 'height': 820, 'deviceScaleFactor': 1, 'mobile': False})
        time.sleep(0.5)
        # the banks: the next and back, ten of them
        first = cdp.evaluate('hrStBank()')
        cdp.click('#hrStBank [data-hr="bank:1"]')
        time.sleep(0.4)
        nxt = cdp.evaluate('hrStBank()')
        cdp.click('#hrStBank [data-hr="bank:-1"]')
        cdp.click('#hrStBank [data-hr="bank:-1"]')
        time.sleep(0.4)
        before = cdp.evaluate('hrStBank()')
        out['banks'] = [first, nxt, before, cdp.evaluate('document.querySelector("#hrStBank .hrstbankn b").textContent')]
        require(nxt == (first + 1) % 10 and before == (first + 9) % 10 and out['banks'][3] == str(before + 1), f"the stage view's banks: {out['banks']}")
        cdp.click('#hrStBank [data-hr="bank:1"]')
        time.sleep(0.4)
        # a preset of the bank, that is there and does not play
        pick = cdp.evaluate('(() => { const t = document.querySelector("#hrStBank .hrsttile:not(.empty):not(.act)"); return t ? t.dataset.hr : null; })()')
        if pick:
            cdp.evaluate('__pedal.sent.length = 0')
            cdp.click(f'#hrStBank [data-hr="{pick}"]')
            page.wait(f'__pedal.sent.includes("PLOAD {pick.split(":")[1]}")', 'the preset of a tile of the stage view')
            page.wait(f'curPreset === {pick.split(":")[1]} && !!document.querySelector(\'#hrStBank [data-hr="{pick}"]\')?.classList.contains("act")', 'the tile that plays')
        out['preset'] = pick
        # Quick EQ: open, a band and the high-pass sent as they move, Escape closes it and not the stage view
        cdp.click('#hrStEqBtn')
        page.wait('!document.getElementById("hrStEq").hidden', 'Quick EQ')
        cdp.evaluate('(() => { const o = document.getElementById("hrStEqOff"); if (!o.hidden) document.getElementById("hrStEqOn").click(); })()')
        time.sleep(0.5)
        was = cdp.evaluate('[S.geq[1], S.hpf]')
        cdp.evaluate('__pedal.sent.length = 0')
        cdp.evaluate('(() => { const s = document.getElementById("hrStEq1"); s.value = "3"; s.dispatchEvent(new Event("input", {bubbles: true})); '
                     'const h = document.getElementById("hrStHpf"); h.value = String(HR_ST_HPF.indexOf(80)); h.dispatchEvent(new Event("input", {bubbles: true})); })()')
        page.wait('__pedal.sent.includes("GEQ 1 3") && __pedal.sent.includes("HPF 80") && S.geq[1] === 3 && S.hpf === 80', 'Quick EQ sent as it moves')
        cdp.screenshot(output / 'stage-quick-eq.png')
        out['quick_eq'] = cdp.evaluate('[S.geq[1], S.hpf, document.getElementById("hrStEqV1").textContent, document.getElementById("hrStHpfV").textContent]')
        cdp.evaluate(f'(() => {{ const s = document.getElementById("hrStEq1"); s.value = "{was[0] or 0}"; s.dispatchEvent(new Event("input", {{bubbles: true}})); '
                     f'const h = document.getElementById("hrStHpf"); h.value = String(Math.max(0, HR_ST_HPF.indexOf({was[1] if was[1] is not None else 55}))); '
                     'h.dispatchEvent(new Event("input", {bubbles: true})); })()')
        page.wait(f'S.geq[1] === {was[0] or 0}', 'the band put back')
        time.sleep(0.4)
        cdp.evaluate('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        time.sleep(0.4)
        out['escape'] = cdp.evaluate('[document.getElementById("hrStEq").hidden, document.body.classList.contains("staging")]')
        require(out['escape'] == [True, True], f'Escape closes Quick EQ and leaves the stage view open: {out["escape"]}')
        # the tuner over the whole screen
        cdp.evaluate('void tunerOpen()')
        page.wait('tuOpen', 'the tuner in the stage view')
        time.sleep(0.6)
        out['tuner'] = cdp.evaluate('(() => { const n = document.getElementById("tuNote"), b = document.querySelector("#tuner .box").getBoundingClientRect(); '
                                    'return [parseFloat(getComputedStyle(n).fontSize), Math.round(b.width), Math.round(b.height), innerWidth, innerHeight]; })()')
        cdp.screenshot(output / 'stage-tuner.png')
        cdp.evaluate('void tunerClose()')
        page.wait('!tuOpen', 'the tuner closed')
        require(out['tuner'][0] >= 180 and out['tuner'][1] >= out['tuner'][3] - 80 and out['tuner'][2] >= out['tuner'][4] - 80, f'the tuner: {out["tuner"]}')
    finally:
        cdp.call('Emulation.clearDeviceMetricsOverride')
        time.sleep(0.5)
    return out


QUIET = 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
# How much longer every wait may last: on a slower machine (HYPERRIG_CHECK_SLOW), and with pages in parallel. A wait only says when
# something did not come; a longer one changes no result, it fails later.
SLOW = float(os.environ.get('HYPERRIG_CHECK_SLOW') or 1)


def prelude(page, steps, product, output):
    """What every part starts from: the page, the connection, the tempo, the tuner, the amp, a new preset with two blocks in two
    paths stored in 1A and 1B, the footswitch that loads one, two scenes, stereo and mono. The commands sent."""
    cdp = page.cdp

    page.opened('!!document.getElementById("miniPortStatus")')
    steps['note'] = cdp.evaluate('document.getElementById("miniPortStatus").textContent')
    test = bool(product) and '-' in product['version']                  # a release does not call itself a test version
    said = ('development build', 'not qualified') if not product else (f"HyperRig {product['version']}", *(('Test version', 'not everything has been tried') if test else ()))
    require(all(text in steps['note'] for text in said) and (not product or test or 'Test version' not in steps['note']), 'the page hides what it is')
    require(cdp.evaluate('__pedal.opened') == 0, 'the page connected by itself')
    # The tour may come a moment after the page, more so with other pages at work: it is skipped, and the connection asked again
    for attempt in range(3):
        cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
        cdp.evaluate('void connect()')
        try:
            page.wait('S.connected && typeof lvlTimer !== "undefined" && !!lvlTimer', 'the connection', 30 if attempt < 2 else 60)
            break
        except ValueError:
            if attempt == 2:
                raise
    time.sleep(1.5)
    if product:            # the port that is asked for: the pedal's numbers, and the ones before; the one that is known is found again
        asked = cdp.evaluate('(async () => { await navigator.serial.requestPort({filters: [{usbVendorId: 1}]}); return JSON.stringify(__pedal.asked); })()')
        require(json.loads(asked) == {'filters': [{'usbVendorId': 0x4C4A, 'usbProductId': 0x5155}, {'usbVendorId': 0x3654}]}, f'the port that is asked for: {asked}')
        known = cdp.evaluate('(async () => { const g = navigator.serial.getPorts, of = (v, p) => ({getInfo: () => ({usbVendorId: v, usbProductId: p}), of: [v, p]}), out = []; '
                             'for (const list of [[of(0x4c4a, 0xc755), of(0x4c4a, 0x5155)], [of(0x4c4a, 0xc755), of(0x3654, 0x5155)], [of(0x4c4a, 0xc755), of(0x1209, 2)]]) { '
                             'navigator.serial.getPorts = async () => list; const k = await SerialTransport.known(); out.push(k ? k.of : null); } navigator.serial.getPorts = g; return out; })()')
        require(known == [[0x4C4A, 0x5155], [0x3654, 0x5155], None], f'the port that is known: {known}')
    steps['connected'] = cdp.evaluate('({fw: S.fw, preset: curPreset, sent: __pedal.sent.length})')
    cdp.evaluate('document.querySelector(".ccall .tskip")?.click()')
    # Tap: five presses half a second apart, through the button.
    cdp.evaluate('''(async () => { for (let i = 0; i < 5; i++) { document.getElementById("tap").click();
                     await new Promise(r => setTimeout(r, 500)); } })()''')
    time.sleep(0.5)
    steps['tap'] = cdp.evaluate('({pedal: __pedal.bpm, shown: document.getElementById("bpm").value, '
                                'sent: __pedal.sent.filter(c => /^BPM \\d/.test(c))})')
    require(1150 <= steps['tap']['pedal'] <= 1250 and steps['tap']['sent'], 'the taps did not reach the pedal')
    # A tempo typed in the field.
    cdp.evaluate('''(() => { const e = document.getElementById("bpm"); e.focus(); e.value = "95.5";
                     e.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true})); })()''')
    page.wait('__pedal.bpm === 955', 'the typed tempo')
    steps['typed'] = cdp.evaluate('({pedal: __pedal.bpm, shown: document.getElementById("bpm").value})')
    # The tuner.
    cdp.evaluate('document.getElementById("tunerBtn").click()')
    page.wait('__pedal.tuner[0] === 1 && __pedal.sent.includes("TUNE")', 'the tuner')
    page.wait('/A/.test(document.querySelector("#tuner .note")?.textContent || "")', 'the note shown')
    steps['tuner'] = cdp.evaluate('({pedal: __pedal.tuner.slice(), note: document.querySelector("#tuner .note").textContent})')
    steps['tuner_picture'] = cdp.screenshot(output / 'tuner.png')['path']
    if product:
        cdp.evaluate('__pedal.full = true')
        page.wait('/^No memory for the tuner/.test(document.getElementById("tuStat").textContent) && document.querySelector("#tuner .note").textContent === "–"',
                  'the tuner says that it has no memory, and shows no note')
        steps['tuner_full'] = cdp.evaluate('''(() => { const e = document.getElementById("tuStat"), b = document.querySelector("#tuner .box").getBoundingClientRect(),
            r = e.getBoundingClientRect(); return {note: document.querySelector("#tuner .note").textContent, inside: r.left >= b.left && r.right <= b.right && r.bottom <= b.bottom}; })()''')
        require(steps['tuner_full']['inside'] and steps['tuner_full']['note'] == '–', 'the tuner without memory')
        steps['tuner_full_picture'] = cdp.screenshot(output / 'tuner-full.png')['path']
        cdp.evaluate('delete __pedal.full')
        page.wait('/A/.test(document.querySelector("#tuner .note")?.textContent || "")', 'the note again')
    cdp.evaluate('document.getElementById("tuClose").click()')
    page.wait('__pedal.tuner[0] === 0', 'the tuner closed')
    # The amp, as a person does it: select its block, then its Bypass button, then again.
    cdp.click('[data-id="amp"]')
    page.wait('!!document.getElementById("ampOn")', 'the amp panel')
    for wanted in (0, 1):
        page.wait('S.connected && !refreshing && !txn && !saveRun && !Pedal.busy', 'a quiet page')
        time.sleep(0.5)
        cdp.click('#ampOn')
        page.wait(f'__pedal.amp === {wanted} && S.amp === {wanted}', f'the amp at {wanted}')
        steps[f'amp_{wanted}'] = cdp.evaluate('document.getElementById("ampOn").innerText.trim()')
    cdp.evaluate('Pedal.cmd("AMPEQ 1 600", "AMPEQ ")')
    page.wait('__pedal.ampeq[1] === 600', 'an amp control')
    steps['amp_picture'] = cdp.screenshot(output / 'amp.png')['path']
    # A new preset on an empty slot: the slot is chosen, the chain is built, Save goes there.
    toasts = '[...document.querySelectorAll(".toast, .toasts > *, #toasts > *")].map(e => e.innerText.trim().replace(/\\n+/g, " | ")).filter(Boolean)'
    quiet = 'S.connected && !refreshing && !txn && !saveRun && !Pedal.busy'
    cdp.evaluate('document.querySelectorAll(".toast, .toasts > *, #toasts > *").forEach(e => e.remove())')
    cdp.evaluate('void (async () => { const p = newPedalboard(0); await new Promise(r => setTimeout(r, 400)); '
                 'const b = [...document.querySelectorAll("button")].find(e => e.offsetParent && e.innerText.trim() === "Start new"); '
                 'if (b) b.click(); await p; })()')
    page.wait('__pedal.sent.includes("PNEW") && hrSlot === 0', 'the new preset')
    page.wait('__pedal.ampx === 0 && S.ampPresent === 0 && ' + quiet, 'a new preset without the amp')
    require(cdp.evaluate('__pedal.chain.P.length + __pedal.chain.Q.length') == 0, 'a new preset is not empty')
    cdp.evaluate('void (async () => { await Pedal.cmd("AMPX 1", "AMPX"); await loadChain(); })()')       # put back for the steps below
    page.wait('__pedal.ampx === 1 && S.ampPresent === 1 && ' + quiet, 'the amp added like a block')
    steps['new_preset_label'] = cdp.evaluate('document.getElementById("presetLbl").innerText')
    page.wait(quiet, 'a quiet page')
    cdp.evaluate('void addFx("gate")')
    page.wait('__pedal.chain.Q.length === 1 && ' + quiet, 'a block added')
    cdp.click('#saveGo')
    page.wait('__pedal.store[0] && __pedal.store[0].chain.Q.length === 1 && curPreset === 0 && ' + quiet, 'Save into the chosen slot')
    time.sleep(2.0)
    steps['saved_new'] = cdp.evaluate('({name: __pedal.presets[0], scenes: __pedal.store[0].scenes, shown: presetName()})')
    require(steps['saved_new']['scenes'] == ('10000000' if product else '1000'), 'the first scene was not made')
    # A second block before the amp, added there at once, then moved behind the gate by its drop place.
    cdp.evaluate('void addFx("boost", {t: "serial", si: 0})')
    page.wait('__pedal.chain.P.length === 1 && ' + quiet, 'a block before the amp')
    cdp.evaluate('void moveBlock(__pedal.chain.P[0].id, {t: "serial", si: 3})')
    page.wait('__pedal.chain.P.length === 0 && __pedal.chain.Q.length === 2 && ' + quiet, 'a block moved over the amp')
    steps['moved'] = cdp.evaluate('__pedal.chain.Q.map(x => x.type)')
    require(steps['moved'] == ['gate', 'boost'], f"the order is {steps['moved']}")
    cdp.evaluate('void moveBlock(__pedal.chain.Q[1].id, {t: "serial", si: 1})')
    page.wait('__pedal.chain.Q.map(x => x.type).join() === "boost,gate" && ' + quiet, 'a block moved within its section')
    # In parallel with the other one, and back in series.
    cdp.evaluate('void moveBlock(__pedal.chain.Q[1].id, {t: "newgrp", si: 1})')
    time.sleep(1.5)
    steps['lanes'] = cdp.evaluate('__pedal.chain.Q.map(x => [x.type, x.lane || 0])')
    page.wait(quiet, 'a quiet page')
    cdp.click('#saveGo')
    page.wait('__pedal.store[0].chain.Q.length === 2 && edCount() === 0 && ' + quiet, 'Save of a loaded preset')
    time.sleep(1.0)
    cdp.evaluate('void savePreset(1)')
    page.wait('__pedal.presets[1] && curPreset === 1 && ' + quiet, 'a second preset')
    time.sleep(3.0)
    # The footswitch selects the first one, then a change and Save: refused before revision mini-dev-02.
    cdp.evaluate('document.querySelectorAll(".toast, .toasts > *, #toasts > *").forEach(e => e.remove())')
    cdp.evaluate('__pedal.press(0)')
    page.wait('curPreset === 0', 'the page following the footswitch')
    time.sleep(2.5)
    before = cdp.evaluate('__pedal.chain.Q.find(x => x.type === "gate").on')
    cdp.evaluate('void toggle(__pedal.chain.Q.find(x => x.type === "gate").id)')
    page.wait(f'__pedal.chain.Q.find(x => x.type === "gate").on !== {before} && ' + quiet, 'a block switched after the footswitch')
    cdp.click('#saveGo')
    page.wait(f'__pedal.store[0].chain.Q.find(x => x.type === "gate").on !== {before} && edCount() === 0', 'Save after the footswitch')
    steps['after_footswitch'] = cdp.evaluate(toasts)
    require(not [x for x in steps['after_footswitch'] if 'outside' in x or 'Couldn' in x], 'an edit was refused')
    time.sleep(1.5)
    # Scenes: the second tab is empty and makes one; the first goes back.
    cdp.click('#snaps .snap[data-snap="1"]')
    page.wait('/^110+$/.test(__pedal.scenes) && S.snap === 1', 'a scene made from its tab')
    cdp.click('#snaps .snap[data-snap="0"]')
    page.wait('__pedal.scene === 0 && S.snap === 0', 'a scene chosen from its tab')
    steps['scenes'] = cdp.evaluate('({pedal: __pedal.scenes, page: S.snaps})')
    time.sleep(1.0)
    # Stereo and mono.
    page.wait('!document.getElementById("stSw").hidden', 'the stereo switch')
    for wanted in (100, 0):
        cdp.evaluate('void stwToggle()')
        page.wait(f'__pedal.stereo === {wanted}', f'stereo at {wanted}')
    steps['stereo'] = cdp.evaluate('__pedal.sent.filter(c => /^STW \\d/.test(c))')
    # The tab with the pedal's mode and bank: preset mode, live mode and back.
    cdp.click('#saveGo')
    page.wait('edCount() === 0 && ' + quiet, 'the change saved')
    cdp.evaluate('Pedal.cmd("FSMODE", "FSMODE").then(r => fmApply(parseFsMode(r[0])))')
    return cdp.evaluate('__pedal.sent')


def part_switches(page, steps, product, output):
    """What A, B and C do, ramps, 0.7.0's controls, the footswitch panel."""
    cdp, quiet = page.cdp, QUIET
    if product:
        steps['setups'] = setups(page, output)
        steps['ramps'] = ramps(page, output)
        steps["setup_0_7"] = setup_0_7(page, output)
    else:
        page.wait('!document.getElementById("fmChip").hidden', 'the mode tab')
        for wanted in ('live', 'preset'):
            page.wait(quiet, 'a quiet page')
            cdp.evaluate('document.getElementById("fmChip").click()')
            page.wait(f'__pedal.sent.includes("FSMODE mode={wanted}") && S.fm.live === {str(wanted == "live").lower()}', f'{wanted} mode')
    steps['mode_tab'] = cdp.evaluate('document.getElementById("fmChip").textContent')
    # The footswitch panel: it opens, an action changes, and its Save keeps the settings.
    page.wait('!document.getElementById("fswBtn").disabled', 'the Footswitches button')
    cdp.evaluate('document.getElementById("fswBtn").click()')
    time.sleep(1.5)
    steps['footswitches_open'] = cdp.evaluate('document.getElementById("fsm").classList.contains("on")')
    cdp.screenshot(output / 'footswitches.png')
    if not steps['footswitches_open']:
        cdp.evaluate('void fsOpen()')
        page.wait('document.getElementById("fsm").classList.contains("on")', 'the footswitch panel')
        time.sleep(0.8)
        cdp.screenshot(output / 'footswitches.png')
    steps['switches_in_panel'] = cdp.evaluate('document.querySelectorAll("#fsCols .fsk").length')
    require(steps['switches_in_panel'] == (3 if product else 4), f"the panel shows {steps['switches_in_panel']} switches")
    cdp.evaluate('void fsSetPress(0, 0)')
    page.wait('__pedal.press_bits[0] === 0', 'a footswitch setting')
    cdp.evaluate('void fsSaveAll()')
    page.wait('__pedal.saved_settings === 1', 'the footswitch settings kept')
    cdp.evaluate('fsClose()')


def part_library(page, steps, product, output):
    """Cab IRs, captures, knobs, the cuts of the cab, the battery, an overload, cabs of scenes, the cable again."""
    quiet = QUIET
    if product:
        steps['cab_irs'] = cab_irs(page, quiet, output)
        steps['captures'] = captures(page, quiet, output)
        steps['knobs'] = knobs(page, quiet, output)
        steps['cab_cuts'] = cab_cuts(page, output)
        steps['mod_levels'] = mod_levels(page, output)
        steps['battery'] = battery(page, output)
        steps['overload'] = overload(page, quiet, output)
        steps['scene_cabs'] = scene_cabs(page, quiet, output)
        steps['replugged'] = replugged(page, quiet, output)


def part_blocks(page, steps, product, output):
    """The acoustic block, the own effects, the harmonizer, a full chain, a block replaced."""
    quiet = QUIET
    if product:
        steps['acoustic'] = acoustic(page, output)
        steps['own_effects'] = own_effects(page, output)
        steps['harmonizer'] = harmonizer(page, output)
        steps['full_chain'] = full_chain(page, output)
        steps['replace'] = replace(page, output)


def part_settings(page, steps, product, output):
    """Saving, the settings for every preset, the calibration, the controls, MIDI."""
    quiet = QUIET
    if product:
        steps['saving'] = saving(page, quiet)
        steps['settings_navigation'] = settings_navigation(page, quiet, output)
        steps['global_settings'] = global_settings(page, quiet, output)
        steps['calibration'] = calibration(page, quiet, output)
        steps['controls'] = controls(page, quiet, output)
        steps['midi'] = midi(page, quiet, output)
        steps['clock_speed'] = clock_speed(page, quiet, output)
        steps['bluetooth_start'] = bluetooth_start(page, quiet, output)
        steps['meter_disconnect'] = meter_disconnect(page, quiet, output)


def part_presets(page, steps, product, output):
    """Names, the save line, eight scenes, preset files, all of them imported, the backup."""
    quiet = QUIET
    if product:
        steps['names'] = names(page, output)
        steps['save_line'] = save_line(page, output)
        steps['eight_scenes'] = eight_scenes(page, output)
        steps['preset_files'] = preset_files(page)
        steps['import_all'] = import_all(page, output)
        steps['backup'] = backup(page, output)


def stored_presets(page, n):
    """At least n presets stored on the simulated pedal: what plays saved into free slots. Nothing when the parts before made them."""
    cdp = page.cdp
    while len(cdp.evaluate('Object.keys(__pedal.store)')) < n:
        free = next(k for k in range(30) if not cdp.evaluate(f'!!__pedal.store[{k}]'))
        cdp.evaluate(f'void Pedal.cmd("PSAVE {free} Stored{free}", "PSAVE", 6000).then(() => loadPresets())')
        page.wait(f'!!__pedal.store[{free}] && ' + QUIET, 'a preset stored for a part that runs alone', 30)


def part_later(page, steps, product, output):
    """A capture for each scene, a long delay, the same volume, blocks undone."""
    quiet = QUIET
    if product:
        steps['scene_captures'] = scene_captures(page, output)
        steps['long_delay'] = long_delay(page)
        stored_presets(page, 3)                     # same_volume takes three
        steps['same_volume'] = same_volume(page, output)
        steps['undo_blocks'] = undo_blocks(page, output)


def rows_hex(rows):
    """The bytes of the stage view's rows as the editor makes them (product-stage.js, hrStRowsHex): "" for those of the start."""
    if rows == [(2, []), (1, [])]:
        return ''
    out = [1]
    for kind, items in rows:
        out += [kind, len(items)] + [v for x in items for v in (x if isinstance(x, (list, tuple)) else [x])]
    return bytes(out).hex()


def guitars(page, output):
    """The guitar profiles in a window of their own (app/mini/product-profiles.js): GUITAR in the main row beside Footswitches, with the
    name of the one in use; the window with which one is in use and the four guitars; a name, the one in use and a low cut sent to the pedal
    at once (GTR) and marked to be saved; Save to pedal; Close and Escape; nothing of it left in the settings."""
    cdp, out = page.cdp, {}
    gtr = '__pedal.gtr'

    def open_window():
        cdp.evaluate(TOASTS + '.forEach(e => e.remove())')
        page.wait(QUIET + ' && !document.fullscreenElement', 'the connected main view')
        cdp.evaluate('document.getElementById("hrGtrBtn").scrollIntoView({block: "center", behavior: "instant"}); '
                     'new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        page.wait('(() => { const b = document.getElementById("hrGtrBtn"), r = b.getBoundingClientRect(), '
                  'hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); '
                  'return !b.hidden && !b.disabled && r.width > 0 && r.height > 0 && !!hit && b.contains(hit); })()', 'an unobscured GUITAR button')
        cdp.click('#hrGtrBtn')
        try:
            page.wait('document.getElementById("hrGtrm").classList.contains("on") && ' + QUIET, 'the window Guitars')
        except ValueError:
            state = cdp.evaluate('(() => { const b = document.getElementById("hrGtrBtn"), r = b.getBoundingClientRect(), '
                                 'hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); '
                                 'return {connected: S.connected, busy: Pedal.busy, refreshing, txn, saving: !!saveRun, '
                                 'fullscreen: !!document.fullscreenElement, size: [innerWidth, innerHeight], '
                                 'button: r.toJSON(), handler: typeof b.onclick, hit: hit && [hit.id, hit.className], '
                                 'dialogs: [...document.querySelectorAll(".modal.on, .mdlg")].map(e => e.id)}; })()')
            raise ValueError(f'Guitars did not become ready after a physical click: {state}') from None

    # stageClose does not return the exitFullscreen promise; observe it without changing the native operation.
    cdp.evaluate('''(async () => {
      const exit = document.exitFullscreen; let pending = Promise.resolve();
      try {
        if (exit) document.exitFullscreen = function (...args) { pending = exit.apply(this, args); return pending; };
        if (typeof stageClose === "function") stageClose(); else document.body.classList.remove("staging");
        await pending;
      } finally { if (exit) document.exitFullscreen = exit; }
    })()''')
    page.wait('!stOpen && !document.fullscreenElement', 'the stage view and fullscreen closed')
    fresh = cdp.evaluate('__pedal.gtr = "01ff00000000000000000000000000000080000000000000000000000000000000800000000000000000000000000000008000000000000000000000000000000080"; hrGtrSay("")')
    require(fresh and fresh['active'] == -1, f'the fresh guitar state: {fresh}')
    page.wait('!document.getElementById("hrGtrBtn").hidden && !!document.getElementById("hrGtrBtn").offsetParent', 'the button GUITAR')
    out['row'] = cdp.evaluate('(b => [b.previousElementSibling && b.previousElementSibling.id, b.nextElementSibling && b.nextElementSibling.id, b.innerText.trim()])(document.getElementById("hrGtrBtn"))')
    require(out['row'][:2] == ['tunerBtn', 'fswBtn'] and out['row'][2].upper() == 'GUITAR', f"the button in the main row: {out['row']}")
    require(cdp.evaluate('document.querySelectorAll("#app > .hr-tools > button").length === 4 && !!document.querySelector(".board .perf #stSw") && '
                         '!document.querySelector("#stageBtn svg, #stSw svg") && !document.getElementById("fswDots").offsetWidth'),
            'the device toolbar and the preset controls should be separate')
    require(not cdp.evaluate('!!document.querySelector("#settings #hrGtr")'), 'the guitars are still in the settings')
    open_window()
    out['window'] = cdp.evaluate('({use: [...document.querySelectorAll("#hrGtrm .hrgtruse button")].map(b => [b.textContent, b.getAttribute("aria-checked")]), '
                                 'cards: [...document.querySelectorAll("#hrGtrm .hrgtrcard")].filter(c => !!c.offsetParent).length})')
    require(out['window'] == {'use': [['None', 'true'], ['Guitar 1', 'false'], ['Guitar 2', 'false'], ['Guitar 3', 'false'], ['Guitar 4', 'false']], 'cards': 4},
            f"the window: {out['window']}")
    cdp.evaluate('(i => { i.value = "Strat"; i.dispatchEvent(new Event("change", {bubbles: true})); })(document.querySelector(\'#hrGtrm [data-hrgtr="0"] input\'))')
    page.wait(f'{gtr}.slice(4, 14) === "5374726174"', 'the name sent')
    cdp.click('#hrGtrm .hrgtruse button[data-k="0"]')
    page.wait(f'{gtr}.slice(2, 4) === "00" && document.querySelector("#hrGtrBtn .hrgtrbtn-n").textContent === "Strat"', 'Strat in use, on the button')
    cdp.evaluate('(s => { s.value = "100"; s.dispatchEvent(new Event("change", {bubbles: true})); })(document.querySelector(\'#hrGtrm [data-hrgtr="0"] .hrgtrcut\'))')
    page.wait(f'{gtr}.slice(26, 28) === "14"', 'the low cut sent (100 Hz: 20 steps of 5)')
    out['marked'] = cdp.evaluate('gdDirty && !document.querySelector("#hrGtrm .gdnote").hidden')
    require(out['marked'], 'the change is not marked to be saved')
    cdp.screenshot(output / 'guitars.png')
    saves = cdp.evaluate('__pedal.sent.filter(c => c === "GSAVE").length')
    cdp.click('#hrGtrSave')
    page.wait(f'__pedal.sent.filter(c => c === "GSAVE").length === {saves + 1} && !gdDirty', 'Save to pedal')
    cdp.click('#hrGtrX')
    page.wait('!document.getElementById("hrGtrm").classList.contains("on")', 'Close')
    open_window()
    cdp.call('Input.dispatchKeyEvent', {'type': 'keyDown', 'key': 'Escape', 'code': 'Escape', 'windowsVirtualKeyCode': 27})
    cdp.call('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': 'Escape', 'code': 'Escape', 'windowsVirtualKeyCode': 27})
    page.wait('!document.getElementById("hrGtrm").classList.contains("on")', 'Escape')
    for _ in range(3):
        open_window()
        cdp.click('#hrGtrX')
        page.wait('!document.getElementById("hrGtrm").classList.contains("on")', 'repeated Close')
    out['reopened'] = 4
    cdp.evaluate('__pedal.gtr = "01ff00000000000000000000000000000080000000000000000000000000000000800000000000000000000000000000008000000000000000000000000000000080"; hrGtrSay("")')
    page.wait('document.querySelector("#hrGtrBtn .hrgtrbtn-n").textContent === ""', 'none in use again')
    return out


def stage_rows(page, output):
    """The rows of the stage view as the player sets them up (app/mini/product-stage.js, Rows), kept on the pedal (TILES): each kind in each
    row, the kinds a single row shows changing places; sent at once and marked to be saved; a setlist of eight across and upright, nothing
    cut, moved and taken out in Rows; a tap of a setlist's preset and of a scene; my tiles of each action, chosen in Rows, and a tap of each;
    Save to pedal; read again from the pedal; Escape closes Rows and not the stage view; As at first keeps nothing."""
    cdp, out = page.cdp, {}
    look = '''(() => { const vis = e => !!e.offsetParent, r = e => e.getBoundingClientRect();
      const tiles = [...document.querySelectorAll("#stage .hrsttile, #stage .sttile, #stage .hrsthalf")].filter(vis);
      const names = [...document.querySelectorAll("#stage .hrfit, #stFs .sttile .big")].filter(vis);
      const probe = [], sample = names.find(n => n.textContent.includes(" "));
      if (sample && names.some(n => parseFloat(getComputedStyle(n).fontSize) < 28)) {
        const was = sample.style.fontSize, range = document.createRange(); range.selectNodeContents(sample);
        for (const size of [80, 70, 60, 40, 20]) {
          sample.style.fontSize = size + "px"; const box = range.getBoundingClientRect(), style = getComputedStyle(sample);
          probe.push({size, computed: style.fontSize, height: sample.clientHeight, scroll: sample.scrollHeight,
            width: sample.clientWidth, scrollWidth: sample.scrollWidth, textHeight: box.height, textWidth: box.width,
            lineHeight: style.lineHeight, transition: style.transition, wrap: style.whiteSpace});
        }
        sample.style.fontSize = was;
      }
      const header = document.getElementById("stName");
      return JSON.stringify({probe, header_cut: header.scrollWidth > header.clientWidth + 1,
        rows: [...document.querySelectorAll("#stage .hrstrows > *")].filter(e => !e.hidden).map(e => e.id), tiles: tiles.length,
        lines: new Set(tiles.map(t => Math.round(r(t).top))).size, smallest: Math.round(Math.min(...tiles.map(t => r(t).height))),
        narrowest: Math.round(Math.min(...tiles.map(t => r(t).width))), font: Math.min(...names.map(n => parseFloat(getComputedStyle(n).fontSize))),
        fonts: [...document.fonts].map(f => ({family: f.family, status: f.status})),
        names: names.map(n => ({text: n.textContent, font: getComputedStyle(n).fontSize, family: getComputedStyle(n).fontFamily,
          width: n.clientWidth, height: n.clientHeight, scrollWidth: n.scrollWidth, scrollHeight: n.scrollHeight})),
        cut: names.filter(n => n.scrollWidth > n.clientWidth + 1 || n.scrollHeight > n.clientHeight + 1).map(n => n.textContent)}); })()'''
    shown = 'JSON.stringify([...document.querySelectorAll("#stage .hrstrows > *")].filter(e => !e.hidden).map(e => e.id))'
    rows = [(2, []), (1, [])]

    def choose(sel, value):
        cdp.evaluate(f'(() => {{ const s = document.getElementById("{sel}"); s.value = "{value}"; s.dispatchEvent(new Event("change", {{bubbles: true}})); }})()')

    def settled(what):
        hx = rows_hex(rows)
        try:
            page.wait(f'__pedal.tiles === "{hx}" && !HR_ST.sending && hrStTilesHex(HR_ST.rows) === "{hx}"', what)
        except ValueError:
            state = cdp.evaluate('JSON.stringify({pedal: __pedal.tiles, sending: HR_ST.sending, rows: HR_ST.rows, known: HR_ST.known, '
                                 'sent: __pedal.sent.filter(c => c.startsWith("TILES")).slice(-4)})')
            raise ValueError(f'timeout: {what}: wanted {hx!r}, {state}') from None

    def free(taken):
        return next(n for n in range(30) if n not in taken)

    def near(on):
        if cdp.evaluate('HR_ST.near') != on:
            cdp.click('#hrStNear')
        page.wait(f'HR_ST.near === {json.dumps(on)} && (getComputedStyle(document.getElementById("hrStRowsBtn")).display === "none") === {json.dumps(not on)}',
                  'the near view' if on else 'the far view')

    def rows_open():
        near(True)
        cdp.click('#hrStRowsBtn')
        page.wait('!document.getElementById("hrStSet").hidden', 'Rows')

    try:
        cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1180, 'height': 820, 'deviceScaleFactor': 1, 'mobile': False})
        time.sleep(0.5)
        cdp.evaluate('__pedal.tiles = ""; HR_ST.rows = null; HR_ST.known = false; void hrStRowsLoad(true)')
        page.wait('HR_ST.known && !HR_ST.rows', 'the rows of the start, read from the pedal')
        near(False)
        out['far_header'] = cdp.evaluate('getComputedStyle(document.getElementById("hrStRowsBtn")).display')
        require(out['far_header'] == 'none', f"Rows in the header of the far view: {out['far_header']}")
        rows_open()
        out['start'] = cdp.evaluate('[document.getElementById("hrStSetK0").value, document.getElementById("hrStSetK1").value]')
        require(out['start'] == ['2', '1'], f"Rows at first: {out['start']}")
        # each kind in each row; Switches, Bank and Scenes change places with the other row
        seen = []
        for i, kind in ((0, 3), (0, 4), (0, 5), (0, 1), (0, 6), (0, 2), (1, 4), (1, 5), (1, 3), (1, 6), (1, 2)):
            if kind in (1, 2, 4) and rows[1 - i][0] == kind:
                rows[1 - i] = rows[i]
            rows[i] = (kind, [])
            choose(f'hrStSetK{i}', kind)
            settled(f'row {i + 1} as kind {kind}')
            ids = json.loads(cdp.evaluate(shown))
            switches = [y for y in ids if y in ('hrStTop', 'stFs')][:1]
            expect = [x for r, (k, _) in enumerate(rows) for x in {1: ['hrStBank'], 2: switches, 6: []}.get(k, [f'hrStX{r}'])]
            seen.append([i, kind, rows_hex(rows), ids])
            require(ids == expect, f'the rows shown with row {i + 1} as kind {kind}: {ids}, not {expect}')
        out['kinds'] = seen
        out['note'] = cdp.evaluate('document.getElementById("hrStSetNote").textContent')
        require(out['note'] == 'Changed: Save to pedal keeps it.', f"Rows does not say that the change is to be saved: {out['note']!r}")
        # a setlist of eight above, the bank below; one moved down, one taken out and another added
        choose('hrStSetK0', 3)
        choose('hrStSetK1', 1)
        have = cdp.evaluate('plist.map(p => p[0])')
        eight = (have + [n for n in range(30) if n not in have])[:8]
        for n in eight:
            choose('hrStSetA0', n)
        rows = [(3, list(eight)), (1, [])]
        settled('a setlist of eight')
        out['setlist_full'] = cdp.evaluate('document.querySelector("#hrStSet .hrstsetm").textContent')
        require(out['setlist_full'] == 'Eight is the most a row shows.', f"a full setlist: {out['setlist_full']!r}")
        cdp.click('#hrStSet0d0')
        eight[0], eight[1] = eight[1], eight[0]
        cdp.click('#hrStSet0x7')
        eight.pop()
        rows = [(3, list(eight)), (1, [])]
        settled('a preset moved down and one taken out')
        added = free(eight)
        choose('hrStSetA0', added)
        eight.append(added)
        rows = [(3, list(eight)), (1, [])]
        settled('a preset added again')
        cdp.evaluate('document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}))')
        time.sleep(0.4)
        out['escape'] = cdp.evaluate('[document.getElementById("hrStSet").hidden, document.body.classList.contains("staging")]')
        require(out['escape'] == [True, True], f'Escape closes Rows and leaves the stage view open: {out["escape"]}')
        cdp.screenshot(output / 'stage-rows-near.png')
        near(False)
        for motion, w, h in (('no-preference', 1180, 820), ('no-preference', 820, 1180), ('reduce', 1180, 820), ('reduce', 820, 1180)):
            cdp.call('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-motion', 'value': motion}]})
            cdp.call('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})
            time.sleep(0.8)
            cdp.evaluate('stSig = ""; stRender()')
            time.sleep(0.8)
            suffix = '-reduced-motion' if motion == 'reduce' else ''
            seen = out[f'setlist-{w}x{h}{suffix}'] = json.loads(cdp.evaluate(look))
            cdp.screenshot(output / f'stage-rows-{w}x{h}{suffix}.png')
            require(seen['rows'] == ['hrStX0', 'hrStBank'] and seen['tiles'] == 11 and seen['smallest'] >= 150 and seen['font'] >= 28 and not seen['cut'] and not seen['header_cut'],
                    f'eight presets in a row at {w}x{h}: {seen}')
        cdp.call('Emulation.setDeviceMetricsOverride', {'width': 1180, 'height': 820, 'deviceScaleFactor': 1, 'mobile': False})
        time.sleep(0.5)
        pick = next((n for n in eight if n in have and n != cdp.evaluate('curPreset')), None)
        if pick is not None:
            cdp.evaluate('__pedal.sent.length = 0')
            cdp.click(f'#hrStX0 [data-hr="preset:{pick}"]')
            page.wait(f'__pedal.sent.includes("PLOAD {pick}") && curPreset === {pick} && '
                      f'!!document.querySelector(\'#hrStX0 [data-hr="preset:{pick}"]\')?.classList.contains("act")', 'a preset of the setlist')
        out['setlist_tap'] = pick
        # the scenes of the preset below, and a tap of one
        rows_open()
        choose('hrStSetK1', 4)
        rows = [(3, list(eight)), (4, [])]
        settled('the scenes below')
        cdp.click('#hrStSetX')
        out['scenes'] = cdp.evaluate('[...document.querySelectorAll("#hrStX1 .hrsttile")].map(e => e.dataset.hr)')
        now = cdp.evaluate('S.snap')
        other = next((k for k in out['scenes'] if k.startswith('scene:') and int(k[6:]) != now), None)
        if other:
            cdp.evaluate('__pedal.sent.length = 0')
            cdp.click(f'#hrStX1 [data-hr="{other}"]')
            page.wait(f'__pedal.sent.includes("SNAP {other[6:]}") && S.snap === {other[6:]}', 'a scene of the row')
        out['scene_tap'] = other
        # my tiles below: one of each action, chosen in Rows, then saved
        rows_open()
        choose('hrStSetK1', 5)
        acts = [1, 2, 3, 5, 7, 8, 9, 10]
        mine = []
        for k, act in enumerate(acts):
            cdp.click('#hrStSetA1')
            choose(f'hrStSet1a{k}', act)
            mine.append([2, max(0, cdp.evaluate('curPreset')), 255] if act == 2 else [8, 0, 0] if act == 8 else [act, 0, 255])
        blocks = cdp.evaluate('typeof fsBlks === "function" ? fsBlks().map(q => fsIdent(q)) : []')
        if blocks:
            k = acts.index(8)
            choose(f'hrStSet1a{k}b', cdp.evaluate('String(fsBlks()[0].id)'))
            mine[k] = [8] + list(blocks[0])
        choose('hrStSet1a0s', 1)
        mine[0] = [1, 1, 255]
        rows = [(3, list(eight)), (5, mine)]
        settled('my tiles of each action')
        cdp.evaluate('__pedal.sent.length = 0')
        cdp.click('#hrStSetSave')
        page.wait('__pedal.sent.includes("GSAVE")', 'Save to pedal in Rows')
        cdp.screenshot(output / 'stage-rows-set-up.png')
        cdp.click('#hrStSetX')
        page.wait('document.getElementById("hrStSet").hidden', 'Rows closed')
        near(False)
        cdp.evaluate('stSig = ""; stRender()')
        time.sleep(0.5)
        out['mine'] = json.loads(cdp.evaluate('JSON.stringify([...document.querySelectorAll("#hrStX1 .hrsttile")].map(e => [e.dataset.hr, e.getAttribute("aria-label")]))'))
        require(len(out['mine']) == 8, f"my tiles: {out['mine']}")
        taps = {}

        def press(k, done, what):
            """A tap of my tile k, and what it does: the page answers each tap in its turn, after what the one before sent."""
            cdp.evaluate('__pedal.sent.length = 0')
            cdp.click(f'#hrStX1 [data-hr="mine:{8 + k}"]')
            try:
                page.wait(done, what)
            except ValueError:
                raise ValueError(f'{what}: sent {cdp.evaluate("__pedal.sent.slice()")}, {cdp.evaluate("[curPreset, S.snap, plist.map(p => p[0])]")}') from None
            time.sleep(0.3)
            return cdp.evaluate('__pedal.sent.slice()')

        if cdp.evaluate('!!S.snaps[1]'):
            taps['scene'] = press(0, 'S.snap === 1 && __pedal.sent.includes("SNAP 1")', 'a tile of scene 2')
        if len(have) > 1:
            taps['next_preset'] = press(2, '__pedal.sent.some(c => c.startsWith("PLOAD "))', 'a tile of the next preset')
        taps['preset'] = press(1, f'curPreset === {mine[1][1]}', f'a tile of preset {mine[1][1]}')
        was = cdp.evaluate('typeof tapLast === "undefined" ? null : tapLast')
        taps['tap'] = press(4, f'typeof tapLast !== "undefined" && tapLast !== {json.dumps(was)}', 'a tile of tap tempo')
        taps['tuner'] = press(6, 'tuOpen', 'a tile of the tuner')
        cdp.evaluate('void tunerClose()')
        page.wait('!tuOpen', 'the tuner closed')
        if blocks:
            taps['block'] = press(5, '__pedal.sent.some(c => c.startsWith("FXE "))', 'a tile of a block')
        if cdp.evaluate('!!S.ampPresent'):
            taps['amp'] = press(7, '__pedal.sent.some(c => c.startsWith("AMP "))', 'a tile of the amp')
        out['taps'] = taps
        # a step never loads what plays (as the pedal's own from 1.3.0): with one preset, and with one scene, the stage's step sends nothing
        cdp.evaluate('''window.__alone = null; void (async () => {
          const all = plist.slice(), snaps = S.snaps.slice(), sent = () => __pedal.sent.filter(c => /^(PLOAD|SNAP) /.test(c)).length;
          const out = {preset: curPreset, scene: S.snap};
          try {
            plist.length = 0; plist.push(...all.filter(p => p[0] === curPreset));
            __pedal.sent.length = 0; await stDo([3, 0, 255]); await stDo([4, 0, 255]); out.presets = sent();
            if (S.snap >= 0 && S.snaps[S.snap]) { S.snaps = S.snaps.map((v, k) => k === S.snap ? v : 0); __pedal.sent.length = 0; await stDo([5, 0, 255]); await stDo([6, 0, 255]); out.scenes = sent(); }
          } finally { plist.length = 0; plist.push(...all); S.snaps = snaps; }
          out.after = [curPreset, S.snap]; window.__alone = out; stSig = ""; stRender();
        })()''')
        page.wait('window.__alone !== null', 'the steps with one preset and one scene')
        out['alone'] = cdp.evaluate('window.__alone')
        require(out['alone'].get('presets') == 0 and out['alone'].get('scenes', 0) == 0 and out['alone']['after'] == [out['alone']['preset'], out['alone']['scene']],
                f"a step with one preset or one scene loaded something: {out['alone']}")
        # a pair's bank step on the stage, as the pedal does it: nothing is loaded for an empty place; with a preset there (put into the
        # simulated pedal for this, and taken out again) the same place in the next bank is loaded, and the bank before leads back
        was = cdp.evaluate('curPreset')
        there = cdp.evaluate('plist.map(p => p[0])')
        to = (max(0, was) + 3) % 30
        quiet_now = 'S.connected && !refreshing && !txn && !saveRun && !pioBusy && !Pedal.busy'

        def bank(kind, done, what):
            cdp.evaluate(f'__pedal.sent.length = 0; window.__banked = false; void hrStMine([{kind}, 0, 255]).then(() => {{ window.__banked = true; }})')
            page.wait(f'window.__banked === true && {done}', what)
            time.sleep(0.3)
            return [c for c in cdp.evaluate('__pedal.sent.slice()') if c.startswith('PLOAD ')]

        out['bank_step'] = {'from': was, 'to': to, 'stored': there}
        if was >= 0 and to not in there:
            out['bank_step']['empty'] = bank(22, f'curPreset === {was}', "a pair's next bank on the stage, onto an empty place")
            require(out['bank_step']['empty'] == [], f"a bank step onto an empty place loaded something: {out['bank_step']}")
            cdp.evaluate(f'(__pedal.store[{to}] = JSON.parse(JSON.stringify(__pedal.store[{was}])), __pedal.presets[{to}] = "Bank step", loadPresets())')
            page.wait(f'plist.some(p => p[0] === {to}) && ' + quiet_now, 'a preset in that place of the next bank', 20)
            out['bank_step']['next'] = bank(22, f'curPreset === {to}', "a pair's next bank on the stage")
            out['bank_step']['before'] = bank(23, f'curPreset === {was}', "a pair's bank before on the stage: back")
            require(out['bank_step']['next'] == [f'PLOAD {to}'] and out['bank_step']['before'] == [f'PLOAD {was}'], f"the bank steps on the stage: {out['bank_step']}")
            cdp.evaluate(f'(delete __pedal.store[{to}], delete __pedal.presets[{to}], loadPresets())')
            page.wait(f'!plist.some(p => p[0] === {to}) && ' + quiet_now, 'that preset taken out again', 20)
            cdp.evaluate('stSig = ""; stRender()')
        # read again from the pedal, as on another connection
        cdp.evaluate('HR_ST.rows = null; HR_ST.known = false; HR_ST.asked = false; void hrStRowsLoad()')
        page.wait(f'HR_ST.known && hrStTilesHex(HR_ST.rows) === "{rows_hex(rows)}"', 'the rows read again from the pedal')
        out['kept'] = cdp.evaluate('__pedal.tiles')
        # As at first: nothing kept; the switches and the bank
        rows_open()
        cdp.click('#hrStSetFirst')
        rows = [(2, []), (1, [])]
        settled('as at first')
        cdp.click('#hrStSetX')
        near(False)
        out['first'] = json.loads(cdp.evaluate(shown))
        require(out['first'][-1:] == ['hrStBank'] and len(out['first']) in (1, 2), f"as at first: {out['first']}")
    finally:
        cdp.call('Emulation.setEmulatedMedia', {'features': []})
        cdp.call('Emulation.clearDeviceMetricsOverride')
        time.sleep(0.5)
    return out


def part_stage(page, steps, product, output):
    """The stage view, ten banks and the far view; what stays blocked; the key over USB. The commands sent."""
    cdp, quiet = page.cdp, QUIET
    # Stage.
    cdp.evaluate('void stageOpen()')
    page.wait('document.body.classList.contains("staging")', 'the stage view')
    time.sleep(1.0)
    steps['stage_tiles'] = cdp.evaluate('[...document.querySelectorAll("#stFs .sttile")].map(e => e.querySelector(".num").textContent)')
    require(steps['stage_tiles'] == (['A', 'B', 'C'] if product else ['1', '2', '3', '4']), f"the stage shows {steps['stage_tiles']}")
    cdp.screenshot(output / 'stage.png')
    if product:
        # A bank above nine, and the presets of a bank of three.
        cdp.evaluate('__pedal.bank = 10; Pedal.cmd("FSMODE", "FSMODE").then(r => fmApply(parseFsMode(r[0])))')
        page.wait('S.fm && S.fm.bank === 10', 'bank 10 of the FSMODE answer')
        steps['banks'] = cdp.evaluate('({slots: [fmSlot(1, 0), fmSlot(1, 2), fmSlot(2, 0), fmSlot(10, 2)], '
                                      'level: parseLvlFm("LVL x fm=0,1,10,0 y"), chip: document.getElementById("fmChip").textContent})')
        require(steps['banks']['slots'] == [0, 2, 3, 29] and steps['banks']['level']['bank'] == 10, f"banks: {steps['banks']}")
        cdp.evaluate('__pedal.bank = 1')
        steps['stage_far'] = stage_far(page, output)
        steps['stage_rows'] = stage_rows(page, output)
        steps['guitars'] = guitars(page, output)
    cdp.evaluate('typeof stageClose === "function" ? void stageClose() : document.body.classList.remove("staging")')
    time.sleep(0.5)
    # What stays blocked never reaches the wire. The editor of a product build asks the pedal for its Bluetooth key over USB
    # (BLE key), on the build it was made for; one built from source does not.
    held = ["CSAVE 15 A", "ISAVE 8 A", "UBOOT", "AUTH x", "CALIB 1", "CALIB sens 12.0", "GEQ 5 1", "LIM 1 -201 100", "HPF 81", "PDEL 9"] + ([] if product else ["BLE key"])
    steps['blocked'] = cdp.evaluate('''(async () => { const out = {}; for (const c of %s)
                                       out[c] = (await Pedal.cmd(c, c.split(" ")[0])).join(" "); return out; })()''' % json.dumps(held))
    require(all(v.startswith('ERR MINI_APP') for v in steps['blocked'].values()), 'a blocked command was sent')
    sent = cdp.evaluate('__pedal.sent')
    require(not [c for c in sent if c.split(' ')[0] in ('UBOOT', 'AUTH') + (() if product else ('ISAVE', 'CSAVE', 'CALIB')) or
                 c in tuple(held)], 'a blocked command was sent')
    if product:
        # The key, the minute for letting another device in and forgetting every phone and computer (the menu of the connection).
        steps['key_over_usb'] = cdp.evaluate('''(async () => { const out = {}; for (const c of ["BLE key", "BLE pair", "BLE forget"])
                                               out[c] = (await Pedal.cmd(c, "BLE")).join(" "); return out; })()''')
        sent = cdp.evaluate('__pedal.sent')
        require(not [c for c, v in steps['key_over_usb'].items() if v.startswith('ERR MINI_APP') or c not in sent],
                f"the key, the minute and forgetting over USB: {steps['key_over_usb']}")
    return sent


# The parts of the page check, in the order of the one sequence they make. Each starts from the prelude; in the sequence (one job) they
# follow one another on one page, as the check always ran; in parallel each has a page of its own, in a folder of its own.
PARTS = ['switches', 'library', 'blocks', 'settings', 'stage', 'presets', 'later']
APART = ['trying', 'other_builds']              # pages of their own in either way


def other_builds(bundle, output, product, page_class, steps):
    for name, other in (('another_build', f"HRID 1 {product['version']} 0123456789abcdef banks=3"), ('no_identity', None),
                        ('newer_build', 'HRID 1 99.0.0 0123456789abcdef banks=3')):
        page = page_class(bundle, output, other)
        try:
            steps[name] = only_reads(page, output / f'{name}.png', name == 'newer_build')
        finally:
            page.close()


def one_page(bundle, output, product, page_class, names, steps):
    """The prelude and these parts on one page, then its errors. The commands sent, for the report."""
    identity = f"HRID 1 {product['version']} {product['build_id']} banks=3" if product else None
    page = page_class(bundle, output, identity)
    try:
        sent = prelude(page, steps, product, output)
        for name in names:
            got = globals()['part_' + name](page, steps, product, output)
            sent = got if isinstance(got, list) else sent
        key = 'page_errors' if len(names) != 1 else f'page_errors_{names[0]}'
        steps[key] = page.cdp.evaluate('__errors')
        require(not steps[key], f"page errors: {steps[key]}")
        if len(names) != 1:
            steps['picture'] = page.cdp.screenshot(output / 'page.png')['path']
        return sent
    except BaseException:
        try:
            steps['failed_sent'] = page.cdp.evaluate('__pedal.sent')
            steps['failed_page_errors'] = page.cdp.evaluate('__errors')
            page.cdp.screenshot(output / 'failure.png')
        except Exception:
            pass
        raise
    finally:
        if page.process.poll() is None:
            page.close()


def run(bundle, output, page_class=Page, parts=None, jobs=1):
    """The page check. parts: some of PARTS and APART, all by default; jobs: pages at once. With one job and all parts it is the one
    sequence it always was. In parallel, each part starts from the prelude on a page of its own, in output/part-<name>."""
    editor.check(bundle)
    output = Path(output).resolve()
    require(output.is_relative_to(ROOT / 'build') and not output.exists(), 'use a fresh directory under build/')
    output.mkdir(parents=True)
    report = {'kind': 'hyperrig-mini-development-editor-page-check', 'bundle': str(bundle), 'device_io': False,
              'hardware_apis_replaced': True, 'steps': {}, 'result': 'fail'}
    product = json.loads((Path(bundle) / 'editor/profile.json').read_bytes())['development'].get('product')
    wanted = list(parts or PARTS + APART)
    require(all(x in PARTS + APART for x in wanted), f'no such parts: {wanted}')
    global SLOW
    SLOW = max(SLOW, 1 + 0.5 * (min(jobs, 4) - 1))
    on_page = [x for x in PARTS if x in wanted] if product else [x for x in ('switches', 'stage') if x in wanted]   # what a build without the product has
    steps = report['steps']
    try:
        if jobs <= 1 or not product:
            report['sent'] = one_page(bundle, output, product, page_class, on_page, steps)
            if product and 'trying' in wanted:
                from tools import check_mini_try
                steps['trying'] = check_mini_try.run(bundle, output, page_class)
            if product and 'other_builds' in wanted:
                other_builds(bundle, output, product, page_class, steps)
        else:
            import concurrent.futures
            from tools import check_mini_try

            owns = {}                                       # each part's steps, kept in the report when it fails

            def go(name):
                out, own = output / f'part-{name}', owns.setdefault(name, {})
                out.mkdir()
                if name == 'trying':
                    own['trying'] = check_mini_try.run(bundle, out, page_class)
                    return own, []
                if name == 'other_builds':
                    other_builds(bundle, out, product, page_class, own)
                    return own, []
                return own, one_page(bundle, out, product, page_class, [name], own)

            failed = []
            with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
                futures = {n: pool.submit(go, n) for n in on_page + [x for x in APART if x in wanted]}
                for n, f in futures.items():
                    try:
                        own, sent = f.result()
                        steps.update(own)
                        report.setdefault('sent', []).extend(sent)
                    except Exception as e:                  # noqa: BLE001 - every part is waited for; the first failure is raised after
                        failed.append(f'{n}: {e}')
                        steps[f'failed_part_{n}'] = owns.get(n, {})
            require(not failed, f'parts that failed: {failed}')
        report['parts'], report['jobs'] = wanted, jobs
        report['result'] = 'pass'
    finally:
        (output / 'report.json').write_bytes(editor.encoded(report))
    return report



def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--parts', nargs='+', help=f"some of {', '.join(PARTS + APART)}; all by default")
    parser.add_argument('--jobs', type=int, default=1, help='pages at once; with 1, the parts are the one sequence it always was')
    args = parser.parse_args(argv)
    report = run(args.bundle, args.output, parts=args.parts, jobs=args.jobs)
    print(json.dumps({k: v for k, v in report.items() if k != 'sent'}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
