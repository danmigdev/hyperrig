/* Android's native, bounded transport for the shared read-only Patchstorage core. */
(() => {
  'use strict';
  const core = globalThis.hyperrigPatchstorageCore;
  const native = window.Capacitor?.Plugins?.ServiceHttp;
  if (!core || typeof native?.request !== 'function') return;
  const originalFetch = window.fetch.bind(window);
  const encoder = new TextEncoder();
  let working = false, budget = core.LIMIT.json;
  const json = (value, status = 200) => new Response(JSON.stringify(value), {
    status, headers: {'content-type': 'application/json', 'cache-control': 'no-store'}
  });
  const error = (code, message, status = 400) => json({error: {code, message}}, status);
  const header = (headers, name) => Object.entries(headers || {}).find(([k]) => k.toLowerCase() === name)?.[1];
  const own = u => u.origin === core.SERVICE && !u.username && !u.password && !u.hash;

  async function transport(address, options) {
    const u = new URL(address);
    if (!own(u) || options.method !== 'GET') throw new Error('Invalid Patchstorage request.');
    // ServiceHttp enforces this budget while reading, before crossing the native bridge.
    const r = await native.request({url: u.href, method: 'GET', headers: {
      accept: 'application/json', 'user-agent': 'HyperRig'
    }, responseType: budget === core.LIMIT.file ? 'arraybuffer' : 'json', maxBytes: budget});
    if (!r || !Number.isInteger(r.status) || r.status < 200 || r.status > 599) throw new Error('Invalid response.');
    if (Number(header(r.headers, 'content-length')) > budget) throw new Error('Response too large.');
    const headers = new Headers();
    for (const name of ['location', 'content-length', 'content-type', 'x-wp-totalpages', 'x-wp-total']) {
      const value = header(r.headers, name);
      if (value !== undefined) headers.set(name, String(value));
    }
    // Redirects and errors have no useful body. The core validates each redirect origin.
    if (r.status >= 300 || r.status === 204 || r.status === 205) return new Response(null, {status: r.status, headers});
    let data;
    if (budget === core.LIMIT.file) {
      if (typeof r.data !== 'string' || r.data.length > 4 * Math.ceil(budget / 3) ||
          (r.data.length % 4 !== 0 || !/^[A-Za-z0-9+/]*={0,2}$/.test(r.data))) throw new Error('Invalid file response.');
      const raw = atob(r.data);
      if (raw.length > budget) throw new Error('Response too large.');
      data = Uint8Array.from(raw, c => c.charCodeAt(0));
    } else {
      const raw = typeof r.data === 'string' ? r.data : JSON.stringify(r.data);
      if (typeof raw !== 'string' || raw.length > budget) throw new Error('Invalid JSON response.');
      data = encoder.encode(raw);
    }
    if (data.length > budget) throw new Error('Response too large.');
    return new Response(data, {status: r.status, headers});
  }
  const shares = core.connect({platform: 12712, fetch: transport});
  const schemas = {status: [], search: ['q', 'page', 'order'], patch: ['id'], file: ['id', 'file']};
  const id = v => typeof v === 'string' && /^[1-9][0-9]{0,15}$/.test(v) && Number.isSafeInteger(Number(v));
  async function answer(path, q, method, hasBody) {
    if (!Object.hasOwn(schemas, path)) return error('route', 'Unknown Patchstorage request.', 404);
    if (method !== (path === 'status' ? 'GET' : 'POST')) return error('method', 'Unsupported Patchstorage method.', 405);
    if (hasBody || [...q.keys()].some(k => !schemas[path].includes(k) || q.getAll(k).length !== 1)) return error('input', 'Invalid Patchstorage input.');
    if (path === 'status') return json({available: true, upload: core.UPLOAD});
    if (path === 'search' && (q.has('page') && (!id(q.get('page')) || Number(q.get('page')) > 500) ||
        q.has('order') && !['new', 'downloads', 'likes'].includes(q.get('order')) || (q.get('q') || '').length > 60)) return error('input', 'Invalid Patchstorage search.');
    if ((path === 'patch' || path === 'file') && (!id(q.get('id')) || path === 'file' && !id(q.get('file')))) return error('input', 'Invalid preset selection.');
    if (working) return error('busy', 'Wait for Patchstorage to answer.', 409);
    working = true;
    budget = path === 'file' ? core.LIMIT.file : core.LIMIT.json;
    try {
      if (path === 'search') return json(await shares.search(q.get('q'), q.get('page'), q.get('order')));
      if (path === 'patch') return json(await shares.patch(q.get('id')));
      return new Response(await shares.file(q.get('id'), q.get('file')), {headers: {
        'content-type': 'application/octet-stream', 'cache-control': 'no-store', 'x-content-type-options': 'nosniff'
      }});
    } catch (e) {
      return error(e instanceof core.ShareError ? e.code : 'other', e instanceof core.ShareError ? e.message : 'Something went wrong with Patchstorage. Try again.', 502);
    } finally { working = false; budget = core.LIMIT.json; }
  }
  window.fetch = async (input, options) => {
    const request = typeof Request !== 'undefined' && input instanceof Request;
    const u = new URL(request ? input.url : input, location.href);
    if (u.origin !== location.origin || !u.pathname.startsWith('/patchstorage/')) return originalFetch(input, options);
    if (u.username || u.password || u.hash) return error('input', 'Invalid Patchstorage address.');
    const signal = options?.signal || (request ? input.signal : null);
    if (signal?.aborted) throw new DOMException('The operation was aborted.', 'AbortError');
    const method = String(options?.method || (request ? input.method : 'GET')).toUpperCase();
    const hasBody = options?.body != null || (request && input.body != null);
    return answer(u.pathname.slice('/patchstorage/'.length), u.searchParams, method, hasBody);
  };
  globalThis.hyperrigPatchstorageMobile = true;
})();
