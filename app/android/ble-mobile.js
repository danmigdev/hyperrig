/* Android-only lifecycle ownership. Recovery always re-enters the page's full connect flow. */
(function (root) {
  'use strict';
  function install(tr, env) {
    const B = env.bluetooth();
    if (!B || env.platform() !== 'android') return null;
    let current = null, lane = Promise.resolve(), recovery = null;
    let foreground = false, stateRevision = 0;
    const abort = () => Object.assign(new Error('Bluetooth connection cancelled'), {name: 'AbortError'});
    const valid = s => !!s && current === s && s.live;
    const check = s => { if (!valid(s)) throw abort(); };
    const queue = fn => { const p = lane.then(fn); lane = p.catch(() => {}); return p; };
    const remove = async h => { try { await h.remove(); } catch (_) {} };
    async function clean(s) {
      if (!s || s.cleaned) return;
      s.cleaned = true;
      for (const h of s.subs.splice(0)) await remove(h);
      if (s.id) {
        try { await B.stopNotifications({deviceId: s.id, service: env.nus.svc, characteristic: env.nus.tx}); } catch (_) {}
        try { await B.disconnect({deviceId: s.id}); } catch (_) {}
      }
    }
    function stop(clear = true) {
      if (recovery) {
        env.clearTimeout(recovery.a.timer);
        recovery.a.timer = null;
        if (clear) env.clearRecovery(recovery.a);
      }
      recovery = null;
    }
    function retire(s) {
      if (!s) return;
      s.live = false;
      if (current === s) { tr.dev = null; tr.rxc = null; }
    }
    function lost(s) {
      if (!valid(s)) return;
      const ready = s.ready;
      retire(s);
      queue(() => clean(s));
      if (ready && tr.onClose) tr.onClose(Object.assign(new Error('the Bluetooth connection was lost'), {name: 'NetworkError'}));
    }
    tr.open = function (known, opt = {}) {
      if (!opt.auto) stop();
      const previous = current;
      retire(previous);
      const s = current = {live: true, ready: false, id: null, subs: [], cleaned: false};
      tr.closing = false; tr.chunk = 20; tr.q = Promise.resolve();
      const decoder = new TextDecoder();
      return queue(async () => {
        await clean(previous);
        try {
          check(s);
          if (!foreground && opt.auto) throw abort();
          await B.initialize({androidNeverForLocation: true}); check(s);
          let id = known && known.ble;
          if (!id && opt.auto) throw new Error('Automatic Bluetooth reconnect requires the same device');
          if (!id) { try { const r = await B.getBondedDevices(); id = env.bonded(r && r.devices); } catch (_) {} check(s); }
          let scanned = !id;
          if (!id) { id = (await B.requestDevice(env.scan())).deviceId; check(s); }
          async function attach(deviceId) {
            s.id = deviceId;
            const link = s.link = {};
            s.subs.push(await B.addListener('disconnected|' + deviceId, () => { if (s.link === link) lost(s); }));
            check(s);
            await B.connect({deviceId, timeout: 10000}); check(s);
          }
          try { await attach(id); }
          catch (e) {
            if (!valid(s) || scanned || opt.auto) throw e;
            // Fully retire the failed native attempt before opening a chooser or reusing its ID.
            s.link = null;
            for (const h of s.subs.splice(0)) await remove(h);
            try { await B.disconnect({deviceId: id}); } catch (_) {}
            check(s);
            id = (await B.requestDevice(env.scan())).deviceId; check(s);
            scanned = true;
            await attach(id);
          }
          s.subs.push(await B.addListener(`notification|${id}|${env.nus.svc}|${env.nus.tx}`, ev => {
            if (valid(s) && tr.onData) tr.onData(decoder.decode(env.bytes(ev && ev.value), {stream: true}));
          }));
          check(s);
          await B.startNotifications({deviceId: id, service: env.nus.svc, characteristic: env.nus.tx}); check(s);
          try { const m = await B.getMtu({deviceId: id}); if (m && m.value > 23) { check(s); tr.chunk = Math.min(244, m.value - 3); } } catch (_) {}
          check(s);
          await env.pair(B, id); check(s);
          s.ready = true; tr.dev = {ble: id}; tr.hrLast = {ble: id};
        } catch (e) {
          retire(s);
          await clean(s);
          throw e;
        }
      });
    };
    tr.close = async function (opt = {}) {
      if (!opt.retry) stop();
      const s = current, notify = valid(s) && s.ready;
      retire(s); tr.closing = true;
      await queue(() => clean(s));
      // A late close completion must not notify a replacement connection.
      if (current === s && notify && tr.onClose) tr.onClose();
    };
    tr.closeNow = () => { tr.close().catch(() => {}); };
    tr.lost = () => lost(current);
    function active(r) { return recovery === r && env.isRecovery(r.a) && !env.connected(); }
    function schedule(r, delay) {
      if (!active(r) || !foreground || r.running || r.a.timer != null) return;
      r.a.timer = env.setTimeout(() => turn(r), delay);
    }
    async function turn(r) {
      r.a.timer = null;
      if (!active(r)) return;
      if (!foreground) return;
      if (!env.allowed()) { stop(); env.refresh(); return; }
      if (r.attempts >= 4) { stop(); env.exhausted(); return; }
      r.running = true; r.a.hrAir = ++r.attempts;
      env.refresh();
      try { await env.connect({ble: r.id}, {auto: true, quietFail: true, noPongQuiet: true}); }
      catch (_) { if (active(r)) await tr.close({retry: true}); }
      finally { r.running = false; }
      if (!active(r)) { if (recovery === r) stop(false); return; }
      if (r.attempts >= 4) { stop(); env.exhausted(); }
      else schedule(r, 3000);
    }
    function recover(a) {
      if (!a || !tr.hrLast || !tr.hrLast.ble || !env.ownsTransport()) return false;
      if (recovery && recovery.a === a) return true;
      stop(false);
      recovery = {a, id: tr.hrLast.ble, attempts: 0, running: false};
      schedule(recovery, 2000);
      return true;
    }
    async function reconcile(revision) {
      const s = current;
      if (valid(s) && s.ready) {
        try {
          const r = await B.getConnectedDevices({services: [env.nus.svc]});
          if (!foreground || revision !== stateRevision || !valid(s)) return;
          if (!r || !r.devices || !r.devices.some(d => d.deviceId === s.id)) { lost(s); return; }
          if (env.canProbe()) await env.probe();
        } catch (_) {
          if (foreground && revision === stateRevision && valid(s)) lost(s);
        }
      }
      if (foreground && revision === stateRevision && recovery) schedule(recovery, 0);
    }
    function state(active) {
      foreground = !!active;
      const revision = ++stateRevision;
      if (!foreground) {
        if (recovery) { env.clearTimeout(recovery.a.timer); recovery.a.timer = null; }
        // Do not continue an automatic open that crossed into the background.
        if (recovery && recovery.running && current && !env.connected()) tr.close({retry: true}).catch(() => {});
        return;
      }
      reconcile(revision).catch(() => {});
    }
    const App = env.app();
    if (App) {
      const revision = stateRevision;
      Promise.resolve().then(() => App.addListener('appStateChange', ev => state(ev.isActive))).catch(() => {});
      Promise.resolve().then(() => App.getState()).then(s => { if (stateRevision === revision) state(s.isActive); }).catch(() => {});
    }
    return {recover, snapshot: () => current, check, failedClose: () => tr.close({retry: true})};
  }
  root.HyperRigAndroidBle = {install};
})(typeof window !== 'undefined' ? window : globalThis);
