/* Offline checks: injected Capacitor.Plugins.ServiceHttp, no network or device. */
'use strict';
const assert = require('node:assert/strict');
const {test} = require('node:test');
const vm = require('node:vm');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const fs = require('node:fs');
const root = path.resolve(__dirname, '../..');
const python = process.env.PYTHON || (process.platform === 'win32' ? 'C:/Python312/python.exe' : 'python3');
const generated = spawnSync(python, ['-I', '-c',
  'import json,sys; sys.path.insert(0,sys.argv[1]); from tools.android_patchstorage_adapter import extra_files,adapt,_SAVE_OLD; print(json.dumps({"assets":{k:v.decode("utf-8") for k,v in extra_files().items()},"save":adapt("product-share.js", (\'  if (location.protocol !== "hyperrig:") return;\\n\'+_SAVE_OLD).encode()).decode().split("\\n",1)[1]}))', root], {encoding: 'utf8'});
assert.equal(generated.status, 0, generated.stderr);
const {assets, save} = JSON.parse(generated.stdout);
const SERVICE = 'https://patchstorage.com';
const record = (id = 7, more = {}) => ({id, platform: {id: 12712}, title: '<b>Clean &amp; bright</b>',
  author: {name: 'The Maker'}, url: SERVICE + '/clean/', excerpt: 'A <i>preset</i>', content: 'Long<br>description',
  license: {name: 'CC BY', custom_license_text: 'Credit the creator'}, download_count: 3, like_count: 4,
  files: [{id: 77, filename: 'Clean.json', filesize: 400, url: 'https://evil.example/never'}], ...more});
const ok = (data, headers = {}) => ({status: 200, headers, data});
const binary = data => ok(Buffer.from(typeof data === 'string' ? data : JSON.stringify(data)).toString('base64'));
function setup(responder = () => ok([]), enabled = true, coreEnabled = true) {
  const calls = [], passthrough = [];
  const window = {Capacitor: {Plugins: enabled ? {ServiceHttp: {request: async options => {
    calls.push(options); return responder(options, calls.length);
  }}} : {}}, fetch: async (...args) => { passthrough.push(args); return new Response('untouched'); }};
  const context = vm.createContext({window, location: new URL('https://localhost/tank-mini.html'),
    URL, URLSearchParams, TextEncoder, TextDecoder, Uint8Array, Response, Request, Headers, DOMException, atob});
  if (coreEnabled) vm.runInContext(assets['patchstorage-core.js'], context);
  vm.runInContext(assets['patchstorage-mobile.js'], context);
  return {context, calls, passthrough, fetch: window.fetch,
    ask: (url, options = {}) => window.fetch('/patchstorage/' + url, {method: url === 'status' ? 'GET' : 'POST', ...options})};
}
async function failed(response, code, status) {
  assert.equal(response.status, status || 502);
  const body = await response.json();
  assert.equal(body.error.code, code);
  assert.ok(body.error.message);
}

test('loads the shared browser core without Node globals and advertises status without network', async () => {
  const s = setup();
  assert.equal(s.context.hyperrigPatchstorageMobile, true);
  assert.equal(s.context.Buffer, undefined);
  assert.deepEqual(await (await s.ask('status')).json(), {available: true, upload: SERVICE + '/upload-a-patch/'});
  assert.equal(s.calls.length, 0);
});

test('requires injected Plugins API and core, never registerPlugin', async () => {
  for (const [native, core] of [[false, true], [true, false]]) {
    const s = setup(undefined, native, core);
    assert.equal(s.context.hyperrigPatchstorageMobile, undefined);
    assert.equal(await (await s.ask('status')).text(), 'untouched');
  }
  assert.ok(!assets['patchstorage-mobile.js'].includes('registerPlugin'));
});

test('intercepts only same-origin Patchstorage and preserves other fetch arguments', async () => {
  const s = setup();
  for (const url of ['/tone3000/status', '/product-share.js', 'https://evil.example/patchstorage/status', '/patchstoragex/status']) {
    const options = {method: 'GET', headers: {example: 'yes'}};
    assert.equal(await (await s.fetch(url, options)).text(), 'untouched');
    assert.equal(s.passthrough.at(-1)[0], url);
    assert.equal(s.passthrough.at(-1)[1], options);
  }
  assert.equal(s.calls.length, 0);
});

test('Request and URL inputs work and already-aborted requests do not start native reads', async () => {
  const s = setup();
  assert.equal((await s.fetch(new URL('https://localhost/patchstorage/status'))).status, 200);
  assert.equal((await s.fetch(new Request('https://localhost/patchstorage/search', {method: 'POST'}))).status, 200);
  const controller = new AbortController(); controller.abort();
  await assert.rejects(s.ask('search', {signal: controller.signal}), {name: 'AbortError'});
  assert.equal(s.calls.length, 1);
});

test('rejects invalid methods, unknown routes, bodies and malformed/duplicate parameters before network', async () => {
  const s = setup();
  const cases = [
    ['status', {method: 'POST'}, 'method', 405], ['search', {method: 'GET'}, 'method', 405],
    ['upload', {}, 'route', 404], ['search?q=a&q=b', {}, 'input', 400],
    ['search?page=0', {}, 'input', 400], ['search?page=501', {}, 'input', 400],
    ['search?order=evil', {}, 'input', 400], ['search?q=' + 'x'.repeat(61), {}, 'input', 400],
    ['patch?id=-7', {}, 'input', 400], ['patch?id=1e2', {}, 'input', 400],
    ['patch?id=9007199254740992', {}, 'input', 400], ['file?id=7', {}, 'input', 400],
    ['file?id=7&file=77&url=https://evil.example', {}, 'input', 400],
    ['search', {body: '{}'}, 'input', 400], ['search#fragment', {}, 'input', 400]
  ];
  for (const [url, options, code, status] of cases) await failed(await s.ask(url, options), code, status);
  assert.equal(s.calls.length, 0);
});

test('search is platform-bound, 20 per page, sorted, filtered and attributed', async () => {
  const s = setup(() => ok([record(), record(8, {platform: {id: 1}})], {'X-WP-TotalPages': '4', 'x-wp-total': '65'}));
  for (const [order, expected] of [['new', 'date'], ['downloads', 'download_count'], ['likes', 'like_count']]) {
    const result = await (await s.ask('search?q=clean&page=2&order=' + order)).json();
    assert.equal(result.list.length, 1);
    assert.equal(result.page, 2); assert.equal(result.pages, 4); assert.equal(result.total, 65);
    assert.equal(result.list[0].title, 'Clean & bright'); assert.equal(result.list[0].creator, 'The Maker');
    assert.equal(result.list[0].address, SERVICE + '/clean/');
    const request = s.calls.at(-1), url = new URL(request.url);
    assert.equal(url.origin + url.pathname, SERVICE + '/api/beta/patches');
    assert.deepEqual(Object.fromEntries(url.searchParams), {'platforms[]': '12712', per_page: '20', page: '2', orderby: expected, order: 'desc', search: 'clean'});
    assert.equal(request.method, 'GET'); assert.equal(request.responseType, 'json'); assert.equal(request.maxBytes, 2 * 1024 * 1024);
    assert.deepEqual(Object.keys(request.headers).sort(), ['accept', 'user-agent']);
    assert.equal(request.data, undefined);
  }
});

test('parsed and string JSON are accepted; page lists remain bounded', async () => {
  for (const stringify of [false, true]) {
    const data = Array.from({length: 30}, (_, i) => record(i + 1));
    const s = setup(() => ok(stringify ? JSON.stringify(data) : data));
    assert.equal((await (await s.ask('search')).json()).list.length, 20);
  }
});

test('details keep creator/license, sanitize text, and filter incompatible file entries', async () => {
  const s = setup(() => ok(record(7, {files: [
    {id: 77, filename: 'Clean.json', filesize: 400}, {id: 78, filename: 'Capture.nam', filesize: 100},
    {id: 79, filename: 'Too big.json', filesize: 4 * 1024 * 1024 + 1}
  ]})));
  const result = await (await s.ask('patch?id=7')).json();
  assert.equal(result.creator, 'The Maker'); assert.equal(result.license, 'CC BY: Credit the creator');
  assert.equal(result.about, 'Long\ndescription'); assert.deepEqual(result.files, [{id: 77, name: 'Clean.json', size: 400}]);
});

test('downloads are selected-patch/file bound and construct URL rather than trusting service file URL', async () => {
  const preset = {format: 'hyperrig-preset', version: 1};
  const s = setup(options => options.responseType === 'json' ? ok(record()) : binary(preset));
  await failed(await s.ask('file?id=7&file=77'), 'gone'); assert.equal(s.calls.length, 0);
  await s.ask('patch?id=7');
  await failed(await s.ask('file?id=8&file=77'), 'gone');
  await failed(await s.ask('file?id=7&file=999'), 'gone'); assert.equal(s.calls.length, 1);
  assert.deepEqual(await (await s.ask('file?id=7&file=77')).json(), preset);
  assert.equal(s.calls.at(-1).url, SERVICE + '/api/beta/patches/7/files/77/download/');
  assert.equal(s.calls.at(-1).maxBytes, 4 * 1024 * 1024); assert.equal(s.calls.at(-1).responseType, 'arraybuffer');
});

test('failed selection invalidates old file binding', async () => {
  const s = setup((_, n) => n === 1 ? ok(record()) : ok(record(8, {platform: {id: 999}})));
  await s.ask('patch?id=7'); await failed(await s.ask('patch?id=8'), 'answer');
  await failed(await s.ask('file?id=7&file=77'), 'gone'); assert.equal(s.calls.length, 2);
});

test('same-origin redirects remain manual with the same byte budget', async () => {
  const s = setup((options, n) => n === 1 ? ok(record()) : n === 2 ?
    {status: 302, headers: {Location: '/redirected-file'}, data: ''} : binary({format: 'hyperrig-preset'}));
  await s.ask('patch?id=7'); assert.equal((await s.ask('file?id=7&file=77')).status, 200);
  assert.equal(s.calls[2].url, SERVICE + '/redirected-file');
  assert.equal(s.calls[2].maxBytes, 4 * 1024 * 1024);
  assert.equal(s.calls[2].responseType, 'arraybuffer');
});

test('cross-origin, credentials, downgrade and nonstandard-port redirects never reach native transport', async () => {
  for (const address of ['https://evil.example/file', 'https://patchstorage.com.evil.example/file',
    'https://' + 'u:p' + '@patchstorage.com/file', 'http://patchstorage.com/file', 'https://patchstorage.com:8443/file', 'file:///local']) {
    const s = setup(() => ({status: 302, headers: {location: address}}));
    await failed(await s.ask('search'), 'service'); assert.equal(s.calls.length, 1, address);
  }
});

test('redirect loops are bounded and requests recover afterward', async () => {
  let loop = true;
  const s = setup(() => loop ? {status: 302, headers: {location: '/loop'}} : ok([]));
  await failed(await s.ask('search'), 'service'); assert.equal(s.calls.length, 4);
  loop = false; assert.equal((await s.ask('search')).status, 200);
});

test('service statuses and network errors are mapped without leaking native details', async () => {
  for (const [status, code] of [[400, 'gone'], [403, 'gone'], [404, 'gone'], [429, 'limit'], [500, 'service']]) {
    await failed(await setup(() => ({status, headers: {}})).ask('search'), code);
  }
  const r = await setup(() => { throw new Error('private native diagnostic'); }).ask('search');
  await failed(r.clone(), 'network'); assert.ok(!(await r.text()).includes('private native'));
});

test('malformed JSON, wrong shape and wrong selected patch fail', async () => {
  for (const data of ['not JSON', '{}', null]) await failed(await setup(() => ok(data)).ask('search'), 'answer');
  await failed(await setup(() => ok(record(8))).ask('patch?id=7'), 'answer');
});

test('native budgets plus defensive byte checks reject oversized JSON and file payloads', async () => {
  for (const data of [' '.repeat(2 * 1024 * 1024 + 1), '"' + '\u00e9'.repeat(1024 * 1024) + '"']) {
    await failed(await setup(() => ok(data)).ask('search'), 'network');
  }
  await failed(await setup(() => ok([], {'Content-Length': String(2 * 1024 * 1024 + 1)})).ask('search'), 'network');
  const s = setup((_, n) => n === 1 ? ok(record()) : binary('x'.repeat(4 * 1024 * 1024 + 1)));
  await s.ask('patch?id=7'); await failed(await s.ask('file?id=7&file=77'), 'network');
});

test('large valid binary preset succeeds and malformed base64 / nonpreset files fail', async () => {
  for (const data of [binary({format: 'hyperrig-preset', padding: 'x'.repeat(3 * 1024 * 1024)}),
    ok('not base64!!'), binary('not JSON'), binary({format: 'other'})]) {
    const s = setup((_, n) => n === 1 ? ok(record()) : data);
    await s.ask('patch?id=7'); const r = await s.ask('file?id=7&file=77');
    if (data.data.length > 1024) assert.equal(r.status, 200);
    else assert.equal(r.status, 502);
  }
});

test('concurrent requests are refused without changing an active download budget', async () => {
  let release;
  const s = setup((_, n) => n === 1 ? ok(record()) : new Promise(resolve => { release = resolve; }));
  await s.ask('patch?id=7');
  const pending = s.ask('file?id=7&file=77');
  await failed(await s.ask('search'), 'busy', 409);
  assert.equal(s.calls.length, 2); assert.equal(s.calls[1].maxBytes, 4 * 1024 * 1024);
  release(binary({format: 'hyperrig-preset'})); assert.equal((await pending).status, 200);
});

test('derived save reports success only after acknowledged file save, not cancellation or failures', async () => {
  const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
  const run = new AsyncFunction('pioSaveFile', 'pioFileName', 'fileOf', 'got', 'r', 'told', save);
  for (const [result, message] of [['file', 'Saved, with its creator and its licence inside.'],
    ['cancel', 'Save cancelled. No file was saved.'], ['native', 'Android did not confirm the file was saved.'],
    [undefined, 'Android did not confirm the file was saved.']]) {
    const told = {};
    await run(async () => result, x => x, () => '{}', {title: 'Preset'}, {items: []}, told);
    assert.equal(told.textContent, message);
  }
  const told = {};
  await run(async () => { throw new Error('Disk full'); }, x => x, () => '{}', {title: 'Preset'}, {items: []}, told);
  assert.equal(told.textContent, 'No file was saved: Disk full');
});

const baseline = process.env.HYPERRIG_ANDROID_TEST_BUNDLE || path.resolve(root, '../w19/build/release-parts-c1b3180/editor');
const sharePath = path.join(baseline, 'editor/web/product-share.js');
test('checked source bundle contains expected attribution and file UI anchors', {
  skip: fs.existsSync(sharePath) ? false : 'Checked editor bundle unavailable; set HYPERRIG_ANDROID_TEST_BUNDLE to its bundle root.'
}, () => {
  const source = fs.readFileSync(sharePath, 'utf8');
  assert.ok(source.includes('license: p.license, address: p.address'));
  assert.ok(source.includes('hrTry.presetItems'));
  assert.ok(source.includes('fetch("patchstorage/'));
});
