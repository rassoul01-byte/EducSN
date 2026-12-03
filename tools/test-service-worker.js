// Checks the rules of frontend/sw.js in a simulated service-worker environment:
// the API is never cached, app files are network-first with an offline fallback,
// pinned CDN files are cache-first, old caches are removed. Run: npm run test:sw
import { fileURLToPath } from 'node:url';
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const ORIGIN = 'https://educsn.example';
const listeners = {};
const stores = new Map(); // cache name -> Map(url -> Response)
let online = true;
const networkLog = [];

function key(req) { return typeof req === 'string' ? new URL(req, ORIGIN).href : req.url; }
const cacheApi = (name) => {
    if (!stores.has(name)) stores.set(name, new Map());
    const m = stores.get(name);
    return {
        async add(req) { const r = await fakeFetch(req); if (!r.ok) throw new Error('add failed'); m.set(key(req), r); },
        async put(req, res) { m.set(key(req), res); },
        async match(req, opts = {}) {
            const k = key(req);
            if (m.has(k)) return m.get(k).clone();
            if (opts.ignoreSearch) {
                const bare = k.split('?')[0];
                for (const [u, r] of m) if (u.split('?')[0] === bare) return r.clone();
            }
            return undefined;
        },
        async keys() { return [...m.keys()].map(u => new Request(u)); },
    };
};
async function fakeFetch(req) {
    const url = key(req);
    networkLog.push(url);
    if (!online) throw new TypeError('Failed to fetch');
    const r = new Response(`body of ${url}`, { status: 200, headers: { 'Content-Type': 'text/plain' } });
    Object.defineProperty(r, 'type', { value: url.startsWith(ORIGIN) ? 'basic' : 'cors' });
    return r;
}

globalThis.self = {
    location: new URL(ORIGIN + '/sw.js'),
    addEventListener: (type, fn) => { listeners[type] = fn; },
    skipWaiting: () => {},
    clients: { claim: async () => {} },
};
globalThis.caches = {
    open: async (n) => cacheApi(n),
    keys: async () => [...stores.keys()],
    delete: async (n) => stores.delete(n),
};
globalThis.fetch = fakeFetch;
// In a browser, relative URLs resolve against the service worker's location
const NativeRequest = globalThis.Request;
globalThis.Request = class extends NativeRequest {
    constructor(input, init) { super(typeof input === 'string' ? new URL(input, ORIGIN) : input, init); }
};

const code = readFileSync(fileURLToPath(new URL('../frontend/sw.js', import.meta.url)), 'utf8');
new Function(code)();

async function dispatchFetch(url, init = {}) {
    let responded = null;
    const request = new Request(new URL(url, ORIGIN), init);
    if (init.navigate) Object.defineProperty(request, 'mode', { value: 'navigate' });
    listeners.fetch({ request, respondWith: (p) => { responded = p; } });
    return responded ? await responded : 'passthrough';
}

// install: shell precached
let waits = [];
listeners.install({ waitUntil: (p) => waits.push(p) });
await Promise.all(waits);
const shell = stores.get('educsn-shell-v3');
assert.ok(shell.size >= 20, 'shell precached');
console.log('install: precached', shell.size, 'files');

// API: never intercepted, never stored
assert.equal(await dispatchFetch('/api/students'), 'passthrough');
assert.equal(await dispatchFetch('http://localhost:8000/api/summary'), 'passthrough');
assert.equal(await dispatchFetch('/api/payments/cash', { method: 'POST' }), 'passthrough');
for (const [, m] of stores) for (const u of m.keys()) assert.ok(!u.includes('/api/'), 'no API response cached: ' + u);
console.log('api: passthrough, nothing cached');

// Online: network first (fresh code after a deploy)
networkLog.length = 0;
const r1 = await dispatchFetch('/app.js');
assert.ok(networkLog.some(u => u.endsWith('/app.js')), 'network used first');
assert.equal(await r1.text(), `body of ${ORIGIN}/app.js`);
console.log('online: network first');

// Offline: cached shell, versioned CSS found despite ?v=, navigation falls back to index.html
online = false;
assert.equal(await (await dispatchFetch('/app.js')).text(), `body of ${ORIGIN}/app.js`);
assert.ok(await dispatchFetch('/style.css?v=19.5.0'), 'css with version query served from cache');
const nav = await dispatchFetch('/#/caisse', { navigate: true });
assert.match(await nav.text(), /body of https:\/\/educsn\.example\/(index\.html)?/);
await assert.rejects(dispatchFetch('/not-cached.js'), 'unknown file offline: network error');
console.log('offline: shell served from cache, navigation -> index.html');

// Vendored libraries (fonts, icons, Chart.js): served offline like the rest of the application
online = false;
for (const file of ['/vendor/chartjs/chart.umd.js', '/vendor/fonts/fonts.css', '/vendor/fontawesome/css/all.min.css']) {
    assert.equal(await (await dispatchFetch(file)).text(), `body of ${ORIGIN}${file}`, 'offline: ' + file);
}
// No third-party host is handled (nor cached) any more
online = true;
assert.equal(await dispatchFetch('https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js'), 'passthrough');
for (const [, m] of stores) for (const u of m.keys()) assert.ok(u.startsWith(ORIGIN), 'only this site is cached: ' + u);
console.log('vendor: served offline, no CDN');

// activate: old caches removed
stores.set('educsn-shell-v2', new Map());
stores.set('educsn-cdn-v1', new Map());
waits = [];
listeners.activate({ waitUntil: (p) => waits.push(p) });
await Promise.all(waits);
assert.ok(!stores.has('educsn-shell-v2') && !stores.has('educsn-cdn-v1'), 'old caches deleted');
console.log('activate: old caches deleted');
console.log('ALL SERVICE WORKER CHECKS PASSED');
