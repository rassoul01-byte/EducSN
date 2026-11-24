// EducSN service worker: lets the application open without network (poor mobile coverage)
// and be installed on the phone's home screen.
//
// Rules:
//   * NEVER cache the API (/api/...): grades, payments, children's data stay on the server and
//     are always fresh; offline, the screens show "Pas de connexion" (frontend/ui_states.js).
//     Only exception, outside this file: the teacher's class lists for the attendance sheet
//     (frontend/attendance_queue.js), removed at logout.
//   * Application files (HTML, JS, CSS, icons): network first, so a new version is used as
//     soon as it is online; the cached copy is only used when the network fails.
//   * Pinned CDN files (fonts, icons, Chart.js — fixed versions): cache first.

const SHELL = 'educsn-shell-v1';
const CDN = 'educsn-cdn-v1';
const SHELL_FILES = [
    '/',
    '/index.html',
    '/style.css',
    '/app.js',
    '/api.js',
    '/attendance_queue.js',
    '/theme_init.js',
    '/logo.js',
    '/a11y.js',
    '/ui_states.js',
    '/manifest.webmanifest',
    '/assets/icons/icon.svg',
    '/assets/icons/icon-192.png',
    '/assets/wave_logo.png',
    '/assets/orange_money.png',
    '/components/bulletin_generator.js',
    '/components/comptable_portal.js',
    '/components/director_dashboard.js',
    '/components/import_students_modal.js',
    '/components/landing_portal.js',
    '/components/login_portal.js',
    '/components/onboarding_portal.js',
    '/components/parent_portal.js',
    '/components/privacy_portal.js',
    '/components/sms_portal.js',
    '/components/student_portal.js',
    '/components/subscription_portal.js',
    '/components/super_admin_portal.js',
    '/components/teacher_portal.js',
    '/components/team_portal.js',
    '/components/timetable_portal.js',
];
const CDN_HOSTS = ['cdn.jsdelivr.net', 'cdnjs.cloudflare.com', 'fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', (event) => {
    // allSettled: one missing file must not prevent the installation
    event.waitUntil(caches.open(SHELL).then(cache =>
        Promise.allSettled(SHELL_FILES.map(url => cache.add(new Request(url, { cache: 'reload' }))))));
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(caches.keys()
        .then(keys => Promise.all(keys.filter(k => ![SHELL, CDN].includes(k)).map(k => caches.delete(k))))
        .then(() => self.clients.claim()));
});

function isApi(url) {
    return url.pathname.startsWith('/api/') || url.port === '8000';
}

async function networkFirst(request) {
    const cache = await caches.open(SHELL);
    try {
        const response = await fetch(request);
        if (response.ok && response.type === 'basic') cache.put(request, response.clone());
        return response;
    } catch (err) {
        const cached = await cache.match(request, { ignoreSearch: true })
            || (request.mode === 'navigate' ? await cache.match('/index.html') : undefined);
        if (cached) return cached;
        throw err;
    }
}

async function cacheFirst(request) {
    const cache = await caches.open(CDN);
    const cached = await cache.match(request);
    if (cached) return cached;
    const response = await fetch(request);
    if (response.ok || response.type === 'opaque') cache.put(request, response.clone());
    return response;
}

self.addEventListener('fetch', (event) => {
    const { request } = event;
    if (request.method !== 'GET') return;
    const url = new URL(request.url);
    if (isApi(url)) return; // personal data: straight to the network, never stored
    if (url.origin === self.location.origin) {
        event.respondWith(networkFirst(request));
    } else if (CDN_HOSTS.includes(url.hostname)) {
        event.respondWith(cacheFirst(request));
    }
});
