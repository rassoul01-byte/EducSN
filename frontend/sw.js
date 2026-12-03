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
//   * Fonts, icons and Chart.js are served by the site itself (frontend/vendor): same rule as the
//     application files. No third-party host is ever contacted.

const SHELL = 'educsn-shell-v3';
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
    '/assets/illustrations/ecole-senegal.webp',
    '/assets/illustrations/ecole-senegal.jpg',
    '/vendor/fonts/fonts.css',
    '/vendor/fonts/outfit-latin-400-normal.woff2',
    '/vendor/fonts/outfit-latin-600-normal.woff2',
    '/vendor/fonts/outfit-latin-700-normal.woff2',
    '/vendor/fonts/fraunces-latin-700-normal.woff2',
    '/vendor/fontawesome/css/all.min.css',
    '/vendor/fontawesome/webfonts/fa-solid-900.woff2',
    '/vendor/fontawesome/webfonts/fa-brands-400.woff2',
    '/vendor/chartjs/chart.umd.js',
    '/components/bulletin_generator.js',
    '/components/comptable_portal.js',
    '/components/direct_pay.js',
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

self.addEventListener('install', (event) => {
    // allSettled: one missing file must not prevent the installation
    event.waitUntil(caches.open(SHELL).then(cache =>
        Promise.allSettled(SHELL_FILES.map(url => cache.add(new Request(url, { cache: 'reload' }))))));
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(caches.keys()
        .then(keys => Promise.all(keys.filter(k => k !== SHELL).map(k => caches.delete(k))))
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

self.addEventListener('fetch', (event) => {
    const { request } = event;
    if (request.method !== 'GET') return;
    const url = new URL(request.url);
    if (isApi(url)) return; // personal data: straight to the network, never stored
    if (url.origin === self.location.origin) {
        event.respondWith(networkFirst(request));
    }
});
