'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto, createHash} = require('node:crypto');
const {test} = require('node:test');

const source = fs.readFileSync(__dirname + '/tone3000-mobile.js', 'utf8');
const MiB = 1024 * 1024;
const service = 'https://www.tone3000.com';
const callback = 'com.hyperrig.editor://tone3000/callback';
const nam = {architecture: 'WaveNet', metadata: {name: 'Café'}};
const namBytes = Buffer.from(JSON.stringify(nam));
const response = (data, status = 200, headers = {}) => ({status, data, headers});
const deferred = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return {promise, resolve, reject}; };
async function until(predicate) {
  for (let i = 0; i < 100; i++) { if (predicate()) return; await new Promise(setImmediate); }
  assert.fail('Expected asynchronous operation did not complete');
}

function harness(options = {}) {
  const listeners = new Map(), requests = [], opens = [], forwarded = [], timers = new Map();
  let nextTimer = 1, now = 0, closed = 0, removed = 0;
  const h = {listeners, requests, opens, forwarded, timers};
  const setTimer = (fn, delay) => { const id = nextTimer++; timers.set(id, {fn, at: now + delay}); return id; };
  h.advance = async ms => {
    now += ms;
    for (const [id, timer] of [...timers]) if (timer.at <= now && timers.delete(id)) timer.fn();
    await new Promise(setImmediate);
  };
  h.emit = (name, value) => { for (const fn of [...(listeners.get(name) || [])]) fn(value); };
  const addListener = (name, fn) => {
    if (!listeners.has(name)) listeners.set(name, new Set());
    listeners.get(name).add(fn);
    const handle = {remove: () => { removed++; listeners.get(name).delete(fn); return options.remove?.() || Promise.resolve(); }};
    return options.listen ? options.listen(name, fn, handle, h) : handle;
  };
  const defaultRequest = o => {
    if (o.url.endsWith('/oauth/token')) {
      const fields = new URLSearchParams(o.data), q = new URL(opens.at(-1)).searchParams;
      assert.equal(o.method, 'POST');
      assert.equal(o.headers['content-type'], 'application/x-www-form-urlencoded');
      assert.equal(o.headers.authorization, undefined);
      assert.equal(fields.get('grant_type'), 'authorization_code');
      assert.equal(fields.get('redirect_uri'), callback);
      assert.equal(fields.get('client_id'), 't3k_pub_example123');
      assert.equal(fields.get('code'), 'one-time-code');
      assert.match(fields.get('code_verifier'), /^[A-Za-z0-9_-]{64}$/);
      assert.equal(createHash('sha256').update(fields.get('code_verifier')).digest('base64url'), q.get('code_challenge'));
      return response({access_token: ['test', 'token'].join('-'), token_type: 'Bearer'});
    }
    if (o.url.includes('/api/v1/tones/1')) {
      assert.equal(o.headers.authorization, 'Bearer test-token');
      return response({id: 1, title: 'Tone', format: options.kind === 'ir' ? 'ir' : 'nam', user: {username: 'Creator'}, license: 'CC BY', images: options.images || []});
    }
    if (o.url.includes('/api/v1/models?')) return response({data: options.models || [
      {id: 2, name: 'Model.nam', model_url: service + '/model', architecture_version: 2},
      {id: 3, name: 'Other', model_url: service + '/other', architecture_version: 1},
      {id: 4, name: 'Foreign', model_url: 'https://tone3000.com.evil.example/model', architecture_version: 2},
      {id: 5, name: 'IR.wav', model_url: service + '/ir', architecture_version: null}
    ]});
    if (o.url === service + '/model') return response(namBytes.toString('base64'), 200, {'content-type': 'application/json'});
    if (o.url === service + '/ir') {
      const wav = Buffer.alloc(44); wav.write('RIFF'); wav.write('WAVE', 8);
      return response(wav.toString('base64'), 200, {'content-type': 'audio/wav'});
    }
    if (o.url === 'https://cdn.example/picture') return response(Buffer.from('picture').toString('base64'), 200, {'Content-Type': 'IMAGE/PNG ; charset=binary'});
    throw new Error('Unexpected mocked request: ' + o.url);
  };
  const plugins = {
    App: {addListener},
    Browser: {addListener, close: () => { closed++; return options.close?.() || Promise.resolve(); }, open: args => {
      opens.push(args.url);
      const q = new URL(args.url).searchParams;
      assert.equal(q.get('code_challenge_method'), 'S256');
      assert.equal(q.get('response_type'), 'code');
      assert.equal(q.get('redirect_uri'), callback);
      assert.equal(q.get('format'), options.kind === 'ir' ? 'ir' : 'nam');
      assert.equal(q.get('architecture'), options.kind === 'ir' ? null : '2');
      assert.match(q.get('state'), /^[A-Za-z0-9_-]{32}$/);
      if (options.open) return options.open(args, h);
      queueMicrotask(() => h.callback());
      return Promise.resolve();
    }},
    ServiceHttp: {request: async o => {
      requests.push(o);
      assert.equal(o.responseType, o.url.includes('/api/v1/') ? 'json' : 'arraybuffer');
      const expected = o.responseType === 'json' ? 2 * MiB : o.url.includes('picture') ? 3 * MiB : options.kind === 'ir' ? 24 * MiB : 8 * MiB;
      assert.equal(o.maxBytes, expected, 'Every native response must be bounded before crossing the bridge');
      assert.equal(o.disableRedirects, undefined, 'Native ServiceHttp never follows redirects');
      return options.request ? options.request(o, defaultRequest, h) : defaultRequest(o);
    }}
  };
  if (options.missingTransport) { delete plugins.ServiceHttp; plugins.CapacitorHttp = {request() { assert.fail('Unbounded transport used'); }}; }
  const location = new URL('https://localhost/tank-mini.html');
  const window = {Capacitor: {Plugins: plugins}, fetch: async (...args) => { forwarded.push(args); return new Response('native export'); }};
  const context = {window, location, URL, URLSearchParams, Response, Blob, TextEncoder, TextDecoder, Uint8Array, crypto: webcrypto, btoa, atob,
    setTimeout: setTimer, clearTimeout: id => timers.delete(id), HYPERRIG_TONE3000_KEY: options.key || 't3k_pub_example123'};
  vm.runInNewContext(source, context);
  h.callback = (fields = {}, address = callback) => {
    const state = opens.length ? new URL(opens.at(-1)).searchParams.get('state') : 'retained-old-state';
    const q = new URLSearchParams({code: 'one-time-code', tone_id: '1', state, ...fields});
    h.emit('appUrlOpen', {url: address + '?' + q});
  };
  h.fetch = window.fetch;
  h.json = async path => (await window.fetch('tone3000/' + path, {method: 'POST'})).json();
  h.select = () => h.json('select?kind=' + (options.kind || 'capture'));
  h.picture = context.hyperrigTonePicture;
  h.clean = () => {
    assert.equal([...listeners.values()].reduce((sum, set) => sum + set.size, 0), 0, 'No OAuth listeners left');
    assert.equal(timers.size, 0, 'No OAuth timers left');
  };
  h.closed = () => closed;
  h.removed = () => removed;
  return h;
}

test('Injected Plugins contract: PKCE exchange, compatible NAM, metadata, image, signout', async () => {
  const h = harness({images: ['https://cdn.example/picture']});
  assert.equal((await h.json('status')).available, true);
  const selected = await h.select();
  assert.equal(selected.tone.creator, 'Creator');
  assert.equal(selected.tone.license, 'CC BY');
  assert.equal(selected.tone.format, 'nam');
  assert.equal(selected.tone.picture, true);
  assert.ok(h.picture().startsWith('blob:'));
  assert.deepEqual(selected.models.map(m => m.id), [2]);
  h.clean();
  const file = await h.fetch('/tone3000/model?id=2');
  assert.equal(file.status, 200);
  assert.equal(decodeURIComponent(file.headers.get('x-file-name')), 'Model.nam');
  assert.deepEqual(await file.json(), nam);
  const picture = await h.fetch('/tone3000/picture?id=1');
  assert.equal(picture.headers.get('content-type'), 'image/png');
  for (const r of h.requests.filter(r => r.url.startsWith('https://cdn.'))) assert.equal(r.headers.authorization, undefined);
  await h.json('signout');
  assert.equal((await h.json('status')).signedIn, false);
  assert.equal(h.picture(), null);
  assert.equal((await h.fetch('/tone3000/model?id=2')).status, 502);
});

test('NAM downloads accept binary base64 and JSON parsed-or-string without corrupting UTF-8', async t => {
  for (const [name, data] of [['base64', namBytes.toString('base64')], ['object', nam], ['string', JSON.stringify(nam)]]) {
    await t.test(name, async () => {
      const h = harness({request: (o, fallback) => o.url === service + '/model' ? response(data) : fallback(o)});
      await h.select();
      const file = await h.fetch('/tone3000/model?id=2');
      assert.equal(file.status, 200);
      assert.deepEqual(await file.json(), nam);
    });
  }
});

test('JSON service answers may be strings; IR selection uses null architecture and a bounded WAV', async () => {
  const h = harness({kind: 'ir', request: (o, fallback) => {
    const r = fallback(o);
    if (o.responseType === 'json') r.data = JSON.stringify(r.data);
    return r;
  }});
  const selected = await h.select();
  assert.deepEqual(selected.models.map(m => m.id), [5]);
  assert.ok(!h.requests.find(r => r.url.includes('/models?')).url.includes('architecture'));
  const file = await h.fetch('/tone3000/model?id=5');
  assert.equal(file.status, 200);
  assert.equal(file.headers.get('x-file-name'), 'IR.wav');
  assert.equal((await file.arrayBuffer()).byteLength, 44);
  h.clean();
});

test('OAuth callback validation and cancellation never exchange unauthorized codes', async t => {
  for (const [name, fields, pattern] of [
    ['wrong state', {state: 'wrong'}, /state/], ['missing state', {state: ''}, /state/],
    ['missing code', {code: ''}, /not completed/], ['invalid id', {tone_id: '-1'}, /not completed/],
    ['OAuth error', {error: 'access_denied'}, /not completed/],
    ['cancel without state', {state: '', canceled: 'true'}, null],
    ['bound cancel', {canceled: 'true'}, null], ['cancel wrong state', {canceled: 'true', state: 'wrong'}, /state/]
  ]) await t.test(name, async () => {
    const h = harness({open: (_, h) => { h.callback(fields); }});
    const selected = await h.select();
    if (pattern) assert.match(selected.error.message, pattern); else assert.equal(selected.canceled, true);
    assert.equal(h.requests.length, 0);
    h.clean();
  });
});

test('Unrelated URLs and credential-bearing callbacks are ignored, duplicate fields rejected', async () => {
  const h = harness({open: () => {}});
  const selected = h.select();
  await until(() => h.opens.length);
  for (const address of ['https://tone3000/callback', 'com.hyperrig.editor://other/callback', 'com.hyperrig.editor://tone3000/not-callback', 'com.hyperrig.editor://user@tone3000/callback']) h.callback({}, address);
  h.emit('appUrlOpen', {url: 'not a URL'});
  assert.equal(h.requests.length, 0);
  assert.ok(h.listeners.get('appUrlOpen').size);
  const q = new URL(h.opens[0]).searchParams;
  h.emit('appUrlOpen', {url: callback + '?state=' + q.get('state') + '&state=other&code=one-time-code&tone_id=1'});
  assert.match((await selected).error.message, /callback/);
  h.clean();
});

test('Retained callback during listener registration removes the late handle and never opens browser', async () => {
  const registration = deferred();
  const h = harness({listen: (name, fn, handle) => {
    if (name === 'appUrlOpen') { fn({url: callback + '?canceled=true'}); registration.handle = handle; return registration.promise; }
    return handle;
  }});
  assert.equal((await h.select()).canceled, true);
  assert.equal(h.opens.length, 0);
  registration.resolve(registration.handle);
  await until(() => h.removed() === 1);
  h.clean();
});

test('Timeout covers pending listener registration; late handle is cleaned, next attempt works', async () => {
  const registration = deferred();
  let delay = true;
  const h = harness({listen: (_, __, handle) => {
    if (delay) { delay = false; registration.handle = handle; return registration.promise; }
    return handle;
  }});
  const pending = h.select();
  await until(() => registration.handle);
  await h.advance(180000);
  assert.match((await pending).error.message, /timed out/);
  registration.resolve(registration.handle);
  await until(() => h.removed() === 1);
  h.clean();
  assert.ok((await h.select()).tone);
  h.clean();
});

test('Browser finish and pause/resume cancel with callback grace; initial resume does not cancel', async t => {
  for (const event of ['browserFinished', 'resume']) await t.test(event, async () => {
    const h = harness({open: () => {}}), pending = h.select();
    await until(() => h.opens.length);
    h.emit('resume');
    await h.advance(1200);
    assert.equal(h.closed(), 0);
    if (event === 'resume') h.emit('pause');
    h.emit(event); h.emit(event);
    await h.advance(1199);
    assert.equal(h.closed(), 0);
    await h.advance(1);
    assert.equal((await pending).canceled, true);
    h.clean();
  });
  const h = harness({open: () => {}}), pending = h.select();
  await until(() => h.opens.length);
  h.emit('pause'); h.emit('resume'); h.emit('browserFinished');
  await h.advance(1000);
  h.callback();
  assert.ok((await pending).tone);
  h.clean();
});

test('Late/rejected Browser.open and hanging cleanup do not strand selection', async t => {
  for (const lateReject of [false, true]) await t.test(lateReject ? 'reject' : 'resolve', async () => {
    const opening = deferred();
    const h = harness({open: () => opening.promise, close: () => new Promise(() => {}), remove: () => new Promise(() => {})});
    const pending = h.select();
    await until(() => h.opens.length);
    await h.advance(180000);
    assert.match((await pending).error.message, /timed out/);
    h.clean();
    if (lateReject) opening.reject(new Error('late browser failure')); else opening.resolve();
    await new Promise(setImmediate);
    assert.equal(h.requests.length, 0);
    h.clean();
  });
});

test('Android completion never starts a browser-close controller', async t => {
  for (const newer of [false, true]) await t.test(newer ? 'newer authorization' : 'signed-out authorization', async () => {
    const opening = deferred();
    const h = harness({open: (_, h) => h.opens.length === 1 ? opening.promise : undefined});
    const first = h.select();
    await until(() => h.opens.length === 1);
    await h.json('signout');
    await first;
    let next;
    if (newer) { next = h.select(); await until(() => h.opens.length === 2); }
    assert.equal(h.closed(), 0);
    opening.resolve();
    await new Promise(setImmediate);
    assert.equal(h.closed(), 0);
    if (newer) { h.callback(); assert.ok((await next).tone); }
    h.clean();
  });
});

test('Registration and browser errors clean up and release the busy guard', async t => {
  for (const site of ['listener', 'open']) await t.test(site, async () => {
    let failing = true;
    const h = harness({
      listen: (name, _, handle) => {
        if (site === 'listener' && name === 'browserFinished' && failing) { failing = false; handle.remove(); throw new Error('listener failure'); }
        return handle;
      },
      open: (_, h) => { if (site === 'open' && failing) { failing = false; throw new Error('open failure'); } h.callback(); }
    });
    assert.match((await h.select()).error.message, /failure/);
    h.clean();
    assert.ok((await h.select()).tone);
    h.clean();
  });
});

test('Single active selection; signout cancels OAuth and rejects late token resurrection', async t => {
  await t.test('pending browser', async () => {
    const h = harness({open: () => {}}), pending = h.select();
    await until(() => h.opens.length);
    assert.match((await h.select()).error.message, /already open/);
    await h.json('signout');
    assert.match((await pending).error.message, /again/);
    h.callback();
    assert.equal(h.requests.length, 0);
    h.clean();
  });
  for (const stage of ['/oauth/token', '/api/v1/tones/', '/api/v1/models?', 'https://cdn.example/picture']) await t.test(stage, async () => {
    const delayed = deferred();
    const h = harness({images: ['https://cdn.example/picture'], request: (o, fallback) => {
      if (o.url.includes(stage)) { delayed.answer = fallback(o); return delayed.promise; }
      return fallback(o);
    }});
    const pending = h.select();
    await until(() => delayed.answer);
    await h.json('signout');
    delayed.resolve(delayed.answer);
    assert.match((await pending).error.message, /again/);
    assert.equal((await h.json('status')).signedIn, false);
    assert.equal(h.picture(), null);
    assert.equal((await h.fetch('/tone3000/model?id=2')).status, 502);
    h.clean();
  });
});

test('Redirects strip credentials permanently, including return to TONE3000', async () => {
  const h = harness({request: (o, fallback) => {
    if (o.url === service + '/model') { assert.equal(o.headers.authorization, 'Bearer test-token'); return response('', 302, {Location: 'https://cdn.example/model'}); }
    if (o.url === 'https://cdn.example/model') { assert.equal(o.headers.authorization, undefined); return response('', 307, {location: service + '/returned'}); }
    if (o.url === service + '/returned') { assert.equal(o.headers.authorization, undefined); return response(namBytes.toString('base64')); }
    return fallback(o);
  }});
  await h.select();
  assert.equal((await h.fetch('/tone3000/model?id=2')).status, 200);
});

test('Unsafe, missing, looping and POST redirects fail without leaking codes or tokens', async t => {
  for (const target of ['http://cdn.example/model', 'https://' + 'user:pass' + '@cdn.example/model', 'https://cdn.example:444/model', '', '/model']) await t.test(target || 'missing', async () => {
    const h = harness({request: (o, fallback) => o.url === service + '/model' ? response('', 302, {location: target}) : fallback(o)});
    await h.select();
    assert.equal((await h.fetch('/tone3000/model?id=2')).status, 502);
    assert.ok(h.requests.filter(r => r.url === service + '/model').length <= 5);
    assert.ok(h.requests.every(r => r.url.startsWith(service)));
  });
  const h = harness({request: (o, fallback) => o.url.endsWith('/oauth/token') ? response('', 307, {location: 'https://cdn.example/token'}) : fallback(o)});
  assert.match((await h.select()).error.message, /redirect/);
  assert.equal(h.requests.length, 1);
  assert.equal((await h.json('status')).signedIn, false);
});

test('Model metadata refuses foreign, insecure and incompatible addresses', async () => {
  const h = harness({models: [
    {id: 2, architecture_version: 1, model_url: service + '/model'},
    ...['https://evil.example/model', 'http://www.tone3000.com/model', 'https://user@www.tone3000.com/model', 'https://www.tone3000.com:444/model', 'not a URL'].map(model_url => ({id: 3, architecture_version: 2, model_url}))
  ]});
  assert.match((await h.select()).error.message, /compatible/);
  assert.equal((await h.fetch('/tone3000/model?id=3')).status, 502);
});

test('Malformed service answers, invalid bearer type, and service errors are rejected', async t => {
  for (const [name, stage, answer] of [
    ['token type', '/oauth/token', response({access_token: 'x', token_type: 'Basic'})],
    ['token newline', '/oauth/token', response({access_token: ['bad', 'token'].join('\r\n')})],
    ['token malformed', '/oauth/token', response('not json')],
    ['tone mismatch', '/tones/1', response({id: 99})],
    ['models invalid', '/models?', response({data: {}})],
    ['JSON too large', '/tones/1', response(JSON.stringify({id: 1, text: 'a'.repeat(2 * MiB)}))],
    ['JSON length', '/tones/1', response({}, 200, {'content-length': 2 * MiB + 1})],
    ['unauthorized', '/tones/1', response({}, 401)], ['busy', '/tones/1', response({}, 429)],
    ['invalid status', '/tones/1', response({}, '200')]
  ]) await t.test(name, async () => {
    const h = harness({request: (o, fallback) => o.url.includes(stage) ? answer : fallback(o)});
    assert.ok((await h.select()).error);
    if (name === 'unauthorized' || stage === '/oauth/token') assert.equal((await h.json('status')).signedIn, false);
    h.clean();
  });
});

test('File bounds, native rejection, malformed payloads and download errors', async t => {
  for (const [name, answer] of [
    ['declared too large', response('', 200, {'content-length': 8 * MiB + 1})],
    ['base64 too large', response(Buffer.alloc(8 * MiB + 1).toString('base64'))],
    ['JSON too large', response({architecture: 'WaveNet', padding: 'x'.repeat(8 * MiB)})],
    ['invalid base64', response('!!!')], ['null binary', response(null)],
    ['invalid NAM', response(Buffer.from('{}').toString('base64'))],
    ['download forbidden', response({}, 403)], ['download unauthorized', response({}, 401)],
    ['native bound rejection', new Error('Response exceeds maxBytes')]
  ]) await t.test(name, async () => {
    const h = harness({request: (o, fallback) => {
      if (o.url !== service + '/model') return fallback(o);
      if (answer instanceof Error) throw answer;
      return answer;
    }});
    await h.select();
    const file = await h.fetch('/tone3000/model?id=2');
    assert.equal(file.status, 502);
    assert.ok((await file.json()).error.message);
    if (name === 'download unauthorized') assert.equal((await h.json('status')).signedIn, false);
  });
  const h = harness({kind: 'ir', request: (o, fallback) => o.url === service + '/ir' ? response(namBytes.toString('base64')) : fallback(o)});
  await h.select();
  assert.match((await h.json('model?id=5')).error.message, /WAV/);
});

test('Bad or oversized optional pictures cannot fail compatible model selection', async t => {
  for (const answer of [response('image', 200, {'content-length': 3 * MiB + 1}), response('!!!'), response('aW1hZ2U=', 200, {'content-type': 'text/html'})]) await t.test('picture failure', async () => {
    const h = harness({images: ['https://cdn.example/picture'], request: (o, fallback) => o.url.includes('cdn.example') ? answer : fallback(o)});
    const selected = await h.select();
    assert.equal(selected.tone.picture, false);
    assert.equal(h.picture(), null);
    assert.equal(selected.models[0].id, 2);
  });
});

test('Only same-origin TONE3000 routes are intercepted; native export fetch is preserved', async () => {
  const h = harness();
  const inputs = ['/file-export', '/patchstorage/status', 'https://evil.example/tone3000/signout', new Request('https://localhost/download/file')];
  for (const input of inputs) {
    const opts = {method: 'POST', body: 'native bytes'};
    assert.equal(await (await h.fetch(input, opts)).text(), 'native export');
    assert.equal(h.forwarded.at(-1)[0], input);
    assert.equal(h.forwarded.at(-1)[1], opts);
  }
  assert.equal((await h.fetch(new Request('https://localhost/tone3000/status'))).status, 200);
  assert.equal((await h.fetch('/tone3000/unknown')).status, 404);
  assert.equal(h.requests.length, 0);
  for (const options of [{missingTransport: true}, {key: 't3k_cs_example123'}]) {
    const disabled = harness(options);
    assert.equal(await (await disabled.fetch('/tone3000/status')).text(), 'native export');
    assert.equal(disabled.requests.length, 0);
  }
});
