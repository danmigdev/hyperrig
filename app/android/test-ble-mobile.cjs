'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, 'ble-mobile.js'), 'utf8');
const flush = async () => { for (let i = 0; i < 80; i++) await Promise.resolve(); };
const deferred = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return {promise, resolve, reject}; };

async function fixture(options = {}) {
  const context = {TextDecoder, Uint8Array};
  vm.runInNewContext(source, context);
  const calls = [], listeners = [], timers = new Map(), appListeners = {};
  let nextTimer = 0, autoRe = null, connected = false, connecting = false, api;
  const record = (name, value) => calls.push([name, value]);
  const B = {
    initialize: async () => record('initialize'),
    getBondedDevices: async () => ({devices: options.bonded ? [{deviceId: options.bonded}] : []}),
    requestDevice: async () => { record('scan'); return {deviceId: 'scanned'}; },
    addListener: async (name, fn) => {
      const h = {name, fn, removed: false, remove: async () => { h.removed = true; record('remove', name); }};
      listeners.push(h);
      if (options.listener) await options.listener(name);
      return h;
    },
    connect: async ({deviceId}) => { record('connect', deviceId); if (options.connect) await options.connect(deviceId); },
    disconnect: async ({deviceId}) => record('disconnect', deviceId),
    startNotifications: async () => { if (options.notifications) await options.notifications(); },
    stopNotifications: async () => record('stopNotifications'),
    getMtu: async () => ({value: 64}),
    getConnectedDevices: async () => options.connectedDevices ? options.connectedDevices() : {devices: tr.dev ? [{deviceId: tr.dev.ble}] : []}
  };
  const App = {
    addListener: async (name, fn) => { appListeners[name] = fn; return {remove: async () => {}}; },
    getState: async () => options.initialState ? options.initialState() : {isActive: true}
  };
  const tr = {
    dev: null, rxc: null, open() {}, close() {}, lost() {},
    onData: text => record('data', text),
    onClose: error => {
      record('close', error && error.name);
      if (error) {
        connected = false;
        if (!autoRe) { autoRe = {timer: null}; api.recover(autoRe); }
      }
    }
  };
  const env = {
    bluetooth: () => B, platform: () => options.platform || 'android', app: () => App,
    nus: {svc: 'service', tx: 'tx'}, bytes: value => Uint8Array.from(Buffer.from(value, 'hex')),
    bonded: devices => devices[0] && devices[0].deviceId, scan: () => ({}),
    pair: async (_, id) => { record('pair', id); if (options.pair) await options.pair(); },
    setTimeout: (fn, delay) => { const id = ++nextTimer; timers.set(id, {fn, delay}); return id; },
    clearTimeout: id => timers.delete(id),
    ownsTransport: () => true, connected: () => connected,
    allowed: () => !connecting && !options.blocked,
    isRecovery: a => autoRe === a, clearRecovery: a => { if (autoRe === a) autoRe = null; },
    refresh: () => record('refresh'), exhausted: () => record('exhausted'),
    canProbe: () => connected, probe: async () => { record('probe'); if (options.probe) await options.probe(); },
    connect: async (device, opts) => {
      record('flow', {device, opts}); connecting = true;
      try {
        await tr.open(device, opts);
        const session = api.snapshot();
        if (options.handshake) await options.handshake(api);
        api.check(session);
        record('handshake'); connected = true; autoRe = null;
      } finally { connecting = false; }
    }
  };
  api = context.HyperRigAndroidBle.install(tr, env);
  await flush();
  return {
    api, tr, calls, listeners, timers, options,
    get autoRe() { return autoRe; }, get connected() { return connected; },
    async open(id = 'same') { await tr.open(id ? {ble: id} : undefined); connected = true; },
    emit(name) { for (const h of listeners.filter(h => !h.removed && h.name === name)) h.fn({value: '6869'}); },
    async state(isActive) { appListeners.appStateChange({isActive}); await flush(); },
    async tick() { const [id, task] = timers.entries().next().value || []; if (!task) return false; timers.delete(id); task.fn(); await flush(); return true; },
    async lose() { tr.lost(); await flush(); },
    count: name => calls.filter(c => c[0] === name).length
  };
}

for (const mode of ['known-auto', 'scanned', 'fallback']) {
  test('failed ' + mode + ' connection removes every listener and native attempt', async () => {
    const f = await fixture({connect: async () => { throw new Error('unavailable'); }});
    await assert.rejects(f.tr.open(mode === 'scanned' ? undefined : {ble: 'same'}, {auto: mode === 'known-auto'}), /unavailable/);
    assert.equal(f.tr.dev, null);
    assert.ok(f.listeners.length > 0);
    assert.ok(f.listeners.every(h => h.removed));
    assert.equal(f.count('connect'), mode === 'fallback' ? 2 : 1);
    assert.equal(f.count('scan'), mode === 'known-auto' ? 0 : 1);
    for (const h of f.listeners) h.fn({value: '61'});
    assert.equal(f.count('close'), 0);
    assert.equal(f.count('data'), 0);
  });
}

for (const stage of ['notifications', 'pair']) {
  test('failed ' + stage + ' also retires the native link', async () => {
    const f = await fixture({[stage]: async () => { throw new Error(stage); }});
    await assert.rejects(f.tr.open({ble: 'same'}), new RegExp(stage));
    assert.ok(f.listeners.every(h => h.removed));
    assert.equal(f.count('disconnect'), 1);
    assert.equal(f.tr.dev, null);
  });
}

test('fallback success ignores the removed first attempt callback', async () => {
  const f = await fixture({connect: async id => { if (id === 'old') throw new Error('stale'); }});
  await f.open('old');
  const first = f.listeners[0];
  assert.ok(first.removed);
  first.fn();
  assert.equal(f.tr.dev.ble, 'scanned');
  assert.equal(f.count('close'), 0);
  f.emit('notification|scanned|service|tx');
  assert.equal(f.count('data'), 1);
});

test('close during pending open cleans it before a replacement and fences stale events', async () => {
  const gate = deferred();
  let first = true;
  const f = await fixture({connect: async () => { if (first) { first = false; await gate.promise; } }});
  const opening = f.tr.open({ble: 'same'});
  const rejected = assert.rejects(opening, {name: 'AbortError'});
  await flush();
  const closed = f.tr.close();
  const next = f.tr.open({ble: 'same'});
  await flush();
  assert.equal(f.count('connect'), 1, 'native operations must not overlap');
  gate.resolve();
  await rejected; await closed; await next;
  assert.equal(f.tr.dev.ble, 'same');
  assert.equal(f.count('connect'), 2);
  f.listeners[0].fn();
  assert.equal(f.tr.dev.ble, 'same');
  assert.equal(f.count('close'), 0);
});

test('late listener registration is removed after cancellation', async () => {
  const gate = deferred();
  const f = await fixture({listener: async () => gate.promise});
  const opening = f.tr.open({ble: 'same'});
  const rejected = assert.rejects(opening, {name: 'AbortError'});
  await flush();
  const closing = f.tr.close();
  gate.resolve(); await rejected; await closing;
  assert.ok(f.listeners.every(h => h.removed));
  assert.equal(f.count('connect'), 0);
});

test('recovery is bounded to four same-device attempts without a chooser', async () => {
  const f = await fixture();
  await f.open();
  f.options.connect = async () => { throw new Error('out of range'); };
  await f.lose();
  for (let i = 0; i < 4; i++) assert.equal(await f.tick(), true);
  assert.equal(f.count('flow'), 4);
  assert.equal(f.count('connect'), 5);
  assert.equal(f.count('scan'), 0);
  assert.equal(f.count('exhausted'), 1);
  assert.equal(f.autoRe, null);
  assert.equal(f.timers.size, 0);
  assert.ok(f.listeners.every(h => h.removed));
  for (const [, value] of f.calls.filter(c => c[0] === 'flow')) {
    assert.equal(value.device.ble, 'same');
    assert.equal(value.opts.auto, true);
    assert.equal(value.opts.noPongQuiet, true);
  }
});

test('recovery runs pairing and the normal connection flow before success', async () => {
  const f = await fixture(); await f.open(); await f.lose(); await f.tick();
  assert.equal(f.count('pair'), 2);
  assert.equal(f.count('flow'), 1);
  assert.equal(f.count('handshake'), 1);
  assert.equal(f.connected, true);
  assert.equal(f.timers.size, 0);
});

test('failed handshake cleanup preserves the bounded retry', async () => {
  let n = 0;
  const f = await fixture({handshake: async api => {
    if (!n++) { await api.failedClose(); throw new Error('no PONG'); }
  }});
  await f.open(); await f.lose(); await f.tick();
  assert.equal(f.timers.size, 1);
  assert.equal(f.tr.dev, null);
  await f.tick();
  assert.equal(f.connected, true);
  assert.equal(f.count('flow'), 2);
});

test('manual close cancels a waiting retry even with no open device', async () => {
  const f = await fixture(); await f.open(); await f.lose();
  assert.equal(f.timers.size, 1);
  await f.tr.close();
  assert.equal(f.autoRe, null); assert.equal(f.timers.size, 0);
  await f.state(false); await f.state(true);
  assert.equal(f.count('flow'), 0);
});

test('manual cancellation during retry cannot publish success or schedule another try', async () => {
  const gate = deferred();
  const f = await fixture(); await f.open(); await f.lose();
  f.options.connect = async () => gate.promise;
  await f.tick();
  const closing = f.tr.close();
  gate.resolve(); await closing; await flush();
  assert.equal(f.connected, false); assert.equal(f.tr.dev, null);
  assert.equal(f.timers.size, 0); assert.equal(f.autoRe, null);
  assert.equal(f.count('handshake'), 0);
});

test('background loss waits for native App foreground before retrying', async () => {
  const f = await fixture(); await f.open(); await f.state(false); await f.lose();
  assert.equal(f.timers.size, 0);
  await f.state(true); assert.equal(f.timers.size, 1);
  await f.tick(); assert.equal(f.connected, true);
});

test('background transition cancels an in-flight recovery without spending further attempts', async () => {
  const gate = deferred();
  const f = await fixture(); await f.open(); await f.lose();
  f.options.connect = async () => gate.promise;
  await f.tick(); await f.state(false); gate.resolve(); await flush();
  assert.equal(f.connected, false); assert.equal(f.tr.dev, null); assert.equal(f.timers.size, 0);
  f.options.connect = null;
  await f.state(true); await f.tick();
  assert.equal(f.connected, true); assert.equal(f.count('flow'), 2);
});

test('resume reconciles missed native disconnect and re-enters recovery', async () => {
  const f = await fixture({connectedDevices: async () => ({devices: []})});
  await f.open(); await f.state(false); await f.state(true);
  assert.equal(f.connected, false); assert.equal(f.tr.dev, null);
  assert.equal(f.count('close'), 1);
  assert.equal(f.timers.size, 1);
  await f.tick(); assert.equal(f.connected, true);
});

test('healthy resume only probes; stale reconciliation cannot drop a replacement', async () => {
  const f = await fixture(); await f.open(); await f.state(false); await f.state(true);
  assert.equal(f.count('probe'), 1); assert.equal(f.count('flow'), 0);
  const gate = deferred(); f.options.connectedDevices = () => gate.promise;
  await f.state(false); await f.state(true);
  await f.tr.close(); await f.open('new');
  gate.reject(new Error('old resume query')); await flush();
  assert.equal(f.tr.dev.ble, 'new'); assert.equal(f.timers.size, 0);
});

test('resume probe failure detects a dead service even with a cached native link', async () => {
  const f = await fixture({probe: async () => { throw new Error('no PONG'); }});
  await f.open(); await f.state(false); await f.state(true);
  assert.equal(f.tr.dev, null); assert.equal(f.timers.size, 1);
});

test('late initial App state cannot undo a newer background event', async () => {
  const gate = deferred(); const f = await fixture({initialState: () => gate.promise});
  await f.open(); await f.state(false); gate.resolve({isActive: true}); await flush();
  await f.lose(); assert.equal(f.timers.size, 0);
  await f.state(true); assert.equal(f.timers.size, 1);
});

test('old notifications and disconnect callbacks cannot reach a newer session', async () => {
  const f = await fixture(); await f.open('old');
  const old = f.listeners.slice();
  await f.tr.close(); await f.open('new');
  const closes = f.count('close');
  for (const h of old) h.fn({value: '6869'});
  assert.equal(f.tr.dev.ble, 'new'); assert.equal(f.count('close'), closes);
  assert.equal(f.count('data'), 0);
  f.emit('notification|new|service|tx'); assert.equal(f.count('data'), 1);
});

test('control ownership gates stop retries rather than leave an endless timer', async () => {
  const f = await fixture(); await f.open(); await f.lose();
  f.options.blocked = true; await f.tick();
  assert.equal(f.count('flow'), 0); assert.equal(f.timers.size, 0); assert.equal(f.autoRe, null);
});

test('non-Android transport remains unchanged', async () => {
  const f = await fixture({platform: 'ios'});
  assert.equal(f.api, null); assert.equal(f.tr.closeNow, undefined);
});
