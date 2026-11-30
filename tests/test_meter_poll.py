"""Background meter reads discard cancelled or stale replies without hiding real failures."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which('node'), reason='no node')
@pytest.mark.parametrize('command', ['LVL', 'LVLSUB 100'])
def test_meter_poll_connection_boundaries(command):
    script = r'''
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
let open = true;
const transport = {isOpen: () => open};
const context = vm.createContext({S: {connected: true}, Pedal: {gen: 7, lost: false, tr: transport}, setInterval: () => 0});
vm.runInContext(input.source, context);
const reset = () => { open = true; context.S.connected = true; Object.assign(context.Pedal, {gen: 7, lost: false, tr: transport}); };
const read = () => context.hrPollCommand(input.command, input.command.split(' ')[0], 800);
(async () => {
  const lines = ['answer'];
  context.Pedal.cmd = async (...args) => { assert.deepEqual(args, [input.command, input.command.split(' ')[0], 800]); return lines; };
  assert.equal(await read(), lines);
  for (const cancel of [() => {context.S.connected = false;}, () => {context.Pedal.lost = true;},
                        () => {context.Pedal.gen++;}, () => {open = false;}, () => {context.Pedal.tr = {isOpen: () => true};}]) {
    reset();
    context.Pedal.cmd = async () => { cancel(); throw new Error('not connected'); };
    assert.equal(await read(), null, 'expected cancellation');
  }
  for (const stale of [() => {context.S.connected = false;}, () => {context.Pedal.gen++;},
                       () => {open = false;}, () => {context.Pedal.tr = {isOpen: () => true};}]) {
    reset();
    let finish;
    context.Pedal.cmd = () => new Promise(resolve => {finish = resolve;});
    const pending = read(); stale(); finish(lines);
    assert.equal(await pending, null, 'stale success must not update a connection');
  }
  reset();
  context.Pedal.cmd = async () => { throw new Error('not connected'); };
  await assert.rejects(read(), /not connected/, 'unexpected rejection on a live connection stays visible');
  context.Pedal.cmd = async () => { context.Pedal.gen++; throw new Error('unexpected failure'); };
  await assert.rejects(read(), /unexpected failure/, 'other faults are not swallowed, even after reconnecting');
  console.log('meter poll checks passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
'''
    result = subprocess.run(['node', '-e', script],
                            input=json.dumps({'command': command, 'source': (ROOT / 'app/mini/product-globals.js').read_text(encoding='utf-8')}),
                            capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == 'meter poll checks passed'
