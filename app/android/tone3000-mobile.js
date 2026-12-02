/* Android transport for the editor's TONE3000 interface. Tokens are kept in memory. */
(() => {
  'use strict';
  const service = 'https://www.tone3000.com';
  const callback = 'com.hyperrig.editor://tone3000/callback';
  const key = globalThis.HYPERRIG_TONE3000_KEY;
  const native = window.Capacitor?.Plugins;
  if (!/^t3k_pub_[A-Za-z0-9_-]{6,200}$/.test(key || '') || !native?.ServiceHttp || !native?.Browser || !native?.App) return;
  const originalFetch = window.fetch.bind(window);
  let token = null, models = new Map(), pictures = new Map(), pictureUrl = null, busy = false;
  let generation = 0, cancelAuthorization = null;
  const limits = {json: 2 * 1024 * 1024, capture: 8 * 1024 * 1024, ir: 24 * 1024 * 1024, picture: 3 * 1024 * 1024};
  globalThis.hyperrigTonePicture = () => pictureUrl;
  const encoder = new TextEncoder();
  const json = (value, status = 200) => new Response(JSON.stringify(value), {status, headers: {'content-type': 'application/json'}});
  const b64url = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const random = n => b64url(crypto.getRandomValues(new Uint8Array(n)));
  const own = url => url.protocol === 'https:' && !url.username && !url.password && !url.port && (url.hostname === 'tone3000.com' || url.hostname.endsWith('.tone3000.com'));
  const whole = v => Number.isSafeInteger(Number(v)) && Number(v) > 0 ? Number(v) : null;
  const clean = (v, max) => String(v ?? '').replace(/[\u0000-\u001f\u007f]/g, ' ').trim().slice(0, max);
  const fail = text => { throw new Error(text); };
  const header = (headers, name) => Object.entries(headers || {}).find(([k]) => k.toLowerCase() === name)?.[1] || '';

  const current = epoch => { if (epoch !== generation) fail('Choose the tone again.'); };
  function clearSelection() {
    models.clear(); pictures.clear();
    if (pictureUrl) URL.revokeObjectURL(pictureUrl);
    pictureUrl = null;
  }
  function parsed(data) {
    let value = data;
    if (typeof value === 'string') {
      if (encoder.encode(value).length > limits.json) fail('The response is too large.');
      try { value = JSON.parse(value); } catch (_) { fail('Invalid TONE3000 response.'); }
    }
    if (!value || typeof value !== 'object' || encoder.encode(JSON.stringify(value)).length > limits.json) fail('Invalid TONE3000 response.');
    return value;
  }
  async function request(address, options = {}) {
    let url = new URL(address), headers = {...options.headers};
    const maxBytes = options.limit || limits.json;
    for (let i = 0; i < 5; i++) {
      if (options.epoch !== undefined) current(options.epoch);
      if (url.protocol !== 'https:' || url.username || url.password || url.port) fail('Invalid download address.');
      // Once a redirect leaves TONE3000, credentials stay stripped for the entire chain.
      if (!own(url)) for (const name of Object.keys(headers)) if (name.toLowerCase() === 'authorization') delete headers[name];
      const r = await native.ServiceHttp.request({url: url.href, method: options.method || 'GET', headers: {...headers},
        data: options.data, responseType: options.binary ? 'arraybuffer' : 'json', maxBytes});
      if (options.epoch !== undefined) current(options.epoch);
      if (!r || !Number.isInteger(r.status) || r.status < 100 || r.status > 599) fail('Invalid TONE3000 response.');
      if (Number(header(r.headers, 'content-length')) > maxBytes) fail('The file is too large.');
      if (![301, 302, 303, 307, 308].includes(r.status)) return r;
      if (options.method && options.method !== 'GET') fail('Unexpected redirect.');
      const location = header(r.headers, 'location');
      if (!location) fail('Missing redirect address.');
      url = new URL(location, url);
    }
    fail('Too many redirects.');
  }
  async function api(path, epoch) {
    current(epoch);
    if (!token) fail('Sign in to TONE3000 again.');
    const r = await request(service + '/api/v1' + path, {headers: {authorization: 'Bearer ' + token}, epoch});
    if (r.status === 401) { token = null; clearSelection(); }
    if (r.status < 200 || r.status >= 300) fail('TONE3000 did not accept the request.');
    return parsed(r.data);
  }
  async function authorize(kind, epoch) {
    const verifier = random(48), state = random(24);
    const challenge = b64url(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(verifier))));
    current(epoch);
    const q = new URLSearchParams({client_id: key, redirect_uri: callback, response_type: 'code', code_challenge: challenge,
      code_challenge_method: 'S256', state, prompt: 'select_tone', menubar: 'true', format: kind === 'capture' ? 'nam' : 'ir'});
    if (kind === 'capture') q.set('architecture', '2');
    const result = await new Promise((resolve, reject) => {
      const handles = new Set();
      let grace, done = false, opening = false, paused = false;
      const quietly = action => { try { Promise.resolve(action()).catch(() => {}); } catch (_) {} };
      const finish = (value, error) => {
        if (done) return;
        done = true; clearTimeout(deadline); clearTimeout(grace);
        if (cancelAuthorization === cancel) cancelAuthorization = null;
        for (const handle of handles) quietly(() => handle.remove());
        handles.clear();
        // Android returns through the deep link or Custom Tab's own dismissal.
        // Browser.close can create a stranded translucent controller after a return.
        if (error) reject(error); else resolve(value);
      };
      const cancel = () => finish(null);
      const deadline = setTimeout(() => finish(null, new Error('TONE3000 sign-in timed out. Try again.')), 180000);
      cancelAuthorization = cancel;
      const returning = () => {
        if (!done && opening && !grace) grace = setTimeout(cancel, 1200);
      };
      // Retained native events can fire before addListener returns its handle.
      const listen = async (plugin, name, fn) => {
        const handle = await plugin.addListener(name, event => { if (!done) fn(event); });
        if (done) quietly(() => handle.remove()); else handles.add(handle);
      };
      (async () => {
        await listen(native.App, 'appUrlOpen', e => {
          let u; try { u = new URL(e?.url); } catch (_) { return; }
          if (u.protocol !== 'com.hyperrig.editor:' || u.host !== 'tone3000' || u.pathname !== '/callback' || u.username || u.password || u.hash) return;
          const params = u.searchParams;
          if (['state', 'code', 'tone_id', 'canceled', 'error'].some(name => params.getAll(name).length > 1)) return finish(null, new Error('Invalid TONE3000 callback.'));
          const bound = params.get('state') === state;
          if (params.get('canceled') === 'true' && (!params.get('state') || bound)) return finish(null);
          if (!bound) return finish(null, new Error('Invalid TONE3000 authorization state.'));
          if (params.has('error')) return finish(null, new Error('TONE3000 authorization was not completed.'));
          const id = whole(params.get('tone_id')), code = params.get('code');
          if (!code || code.length > 4096 || /[\u0000- \u007f]/.test(code) || !id) return finish(null, new Error('TONE3000 authorization was not completed.'));
          finish({id, code});
        });
        if (done) return;
        await listen(native.Browser, 'browserFinished', returning);
        if (done) return;
        await listen(native.App, 'pause', () => { if (opening) paused = true; });
        if (done) return;
        await listen(native.App, 'resume', () => { if (paused) returning(); });
        if (done) return;
        opening = true;
        await native.Browser.open({url: service + '/api/v1/oauth/authorize?' + q});
        // A late completion cannot revive this authorization or launch a close activity.
      })().catch(error => finish(null, error));
    });
    current(epoch);
    if (!result) return null;
    const data = new URLSearchParams({grant_type: 'authorization_code', code: result.code, code_verifier: verifier, redirect_uri: callback, client_id: key}).toString();
    const r = await request(service + '/api/v1/oauth/token', {method: 'POST', headers: {'content-type': 'application/x-www-form-urlencoded'}, data, epoch});
    if (r.status !== 200) fail('TONE3000 sign-in failed.');
    const got = parsed(r.data);
    if (typeof got.access_token !== 'string' || !got.access_token || got.access_token.length > 16384 || /[\u0000- \u007f]/.test(got.access_token) || String(got.token_type || 'bearer').toLowerCase() !== 'bearer') fail('TONE3000 sign-in failed.');
    token = got.access_token;
    return result.id;
  }
  async function select(kind) {
    if (!['capture', 'ir'].includes(kind)) fail('Unknown tone type.');
    if (busy) fail('TONE3000 is already open.');
    busy = true;
    const epoch = ++generation;
    token = null; clearSelection();
    try {
      const id = await authorize(kind, epoch);
      if (!id) return {canceled: true};
      const suffix = kind === 'capture' ? '?architecture=2' : '';
      const raw = await api('/tones/' + id + suffix, epoch);
      const result = await api('/models?tone_id=' + id + '&page=1&page_size=100' + (kind === 'capture' ? '&architecture=2' : ''), epoch);
      const list = Array.isArray(result) ? result : result.data;
      if (!Array.isArray(list) || whole(raw.id) !== id) fail('Invalid TONE3000 response.');
      const user = raw.user || {}, image = Array.isArray(raw.images) ? raw.images.find(s => typeof s === 'string' && s.startsWith('https://')) : null;
      const tone = {id, title: clean(raw.title, 120) || 'Untitled', creator: clean(user.username || user.display_name, 80) || 'unknown',
        gear: clean(raw.gear, 40), format: clean(raw.format, 20), license: clean(raw.license, 40), description: clean(raw.description, 600),
        makes: Array.isArray(raw.makes) ? raw.makes.slice(0, 6).map(m => clean(m?.name ?? m, 60)).filter(Boolean) : [],
        address: typeof raw.url === 'string' && raw.url.startsWith(service + '/') ? raw.url.slice(0, 300) : service + '/tones/' + id, picture: false};
      clearSelection();
      if (image) {
        pictures.set(id, image);
        try {
          const picture = await binary(image, false, limits.picture, epoch);
          if (['image/png', 'image/jpeg', 'image/webp', 'image/gif', 'image/avif'].includes(picture.type)) {
            pictureUrl = URL.createObjectURL(new Blob([picture.data], {type: picture.type}));
            tone.picture = true;
          }
        } catch (_) {}
      }
      current(epoch);
      for (const m of list) {
        if (!whole(m?.id) || typeof m.model_url !== 'string') continue;
        if (kind === 'capture' ? String(m.architecture_version) !== '2' : m.architecture_version != null && m.architecture_version !== '') continue;
        let url; try { url = new URL(m.model_url); } catch (_) { continue; }
        if (!own(url)) continue;
        models.set(whole(m.id), {id: whole(m.id), name: clean(m.name, 120) || 'Model ' + m.id, size: clean(m.size, 20), url: url.href, kind});
      }
      if (!models.size) fail('This tone has no compatible model.');
      return {tone, models: [...models.values()].map(({id, name, size}) => ({id, name, size}))};
    } finally { busy = false; }
  }
  const bytes = (data, limit, nam) => {
    let out;
    if (nam && data && typeof data === 'object') out = encoder.encode(JSON.stringify(data));
    else if (nam && typeof data === 'string' && data.trimStart().startsWith('{')) out = encoder.encode(data);
    else {
      if (typeof data !== 'string') fail('Invalid file response.');
      if (data.length > 4 * Math.ceil(limit / 3)) fail('The file is too large.');
      let s; try { s = atob(data); } catch (_) { fail('Invalid file response.'); }
      out = new Uint8Array(s.length);
      for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
    }
    if (out.length > limit) fail('The file is too large.');
    return out;
  };
  async function binary(url, authorized, limit, epoch = generation, nam = false) {
    current(epoch);
    if (authorized && (!token || !own(new URL(url)))) fail('Invalid model address.');
    const r = await request(url, {binary: true, limit, epoch, headers: authorized ? {authorization: 'Bearer ' + token} : {}});
    if (r.status === 401 && authorized) { token = null; clearSelection(); }
    if (r.status < 200 || r.status >= 300) fail('The file could not be fetched.');
    const data = bytes(r.data, limit, nam);
    return {data, type: String(header(r.headers, 'content-type')).split(';')[0].trim().toLowerCase()};
  }
  async function answer(path, query) {
    if (path === 'status') return json({available: true, signedIn: !!token});
    if (path === 'signout') { ++generation; token = null; clearSelection(); cancelAuthorization?.(); return json({signedIn: false}); }
    if (path === 'select') return json(await select(query.get('kind')));
    if (path === 'picture') {
      const url = pictures.get(whole(query.get('id'))); if (!url) return new Response('', {status: 404});
      const r = await binary(url, false, limits.picture);
      if (!['image/png', 'image/jpeg', 'image/webp', 'image/gif', 'image/avif'].includes(r.type)) fail('Invalid image.');
      return new Response(r.data, {headers: {'content-type': r.type}});
    }
    if (path === 'model') {
      const m = models.get(whole(query.get('id'))); if (!m || !token) fail('Choose the tone again.');
      const r = await binary(m.url, true, limits[m.kind], generation, m.kind === 'capture');
      if (m.kind === 'ir') { if (r.data.length < 44 || new TextDecoder().decode(r.data.slice(0, 4)) !== 'RIFF' || new TextDecoder().decode(r.data.slice(8, 12)) !== 'WAVE') fail('Invalid WAV file.'); }
      else { let j; try { j = JSON.parse(new TextDecoder().decode(r.data)); } catch (_) {} if (!j?.architecture) fail('Invalid NAM file.'); }
      const name = (m.name.normalize('NFC').replace(/\.(nam|wav|json)$/i, '').replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'TONE3000') + (m.kind === 'ir' ? '.wav' : '.nam');
      return new Response(r.data, {headers: {'content-type': 'application/octet-stream', 'x-file-name': encodeURIComponent(name)}});
    }
    return new Response('', {status: 404});
  }
  window.fetch = async (input, options) => {
    const u = new URL(typeof input === 'string' || input instanceof URL ? input : input.url, location.href);
    if (u.origin !== location.origin || !u.pathname.startsWith('/tone3000/')) return originalFetch(input, options);
    try { return await answer(u.pathname.slice('/tone3000/'.length), u.searchParams); }
    catch (e) { return json({error: {message: clean(e?.message || 'TONE3000 error', 200)}}, u.pathname.endsWith('/select') ? 200 : 502); }
  };
})();
