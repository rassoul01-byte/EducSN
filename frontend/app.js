import { renderDirectorDashboard, renderStudentsList, renderRiskAlerts, renderStudentProfile } from './components/director_dashboard.js';
import { renderSubscriptionPortal, subscriptionBannerHtml } from './components/subscription_portal.js';
import { renderTeacherClasses, renderTeacherAttendance, renderTeacherGrades, syncAttendanceQueue } from './components/teacher_portal.js';
import { attendanceStore } from './attendance_queue.js';
import { isStoredLogo } from './logo.js';
import { renderParentDashboard, renderParentPayment, renderParentNotifications, updateParentSmsBadge } from './components/parent_portal.js';
import { renderComptablePortal } from './components/comptable_portal.js';
import { renderStudentPortal } from './components/student_portal.js';
import { renderBulletinGenerator } from './components/bulletin_generator.js';
import { renderSuperAdminPortal } from './components/super_admin_portal.js';
import { renderOnboardingPortal } from './components/onboarding_portal.js';
import { renderLoginPortal, renderActivatePortal } from './components/login_portal.js';
import { renderTeamPortal } from './components/team_portal.js';
import { renderSmsPortal } from './components/sms_portal.js';
import { renderDirectorTimetable, renderTeacherSchedule } from './components/timetable_portal.js';
import { renderLandingPortal } from './components/landing_portal.js';
import { renderPrivacyPortal } from './components/privacy_portal.js';
import { initA11y, announce } from './a11y.js';
import { loadingHtml, errorHtml, notifyError, confirmDialog } from './ui_states.js';
import { fetchDropoutRisk, fetchMyStudents, changePassword, saveTokens, clearTokens, endSession, syncPayment, fetchSubscription, hasSession, resumeSession } from './api.js';

// Backend role -> frontend space
const ROLE_MAP = {
    director: 'director',
    accountant: 'comptable',
    teacher: 'teacher',
    parent: 'parent',
    student: 'student',
    superadmin: 'superadmin'
};

const ROLE_LABELS = {
    director: 'Directeur',
    comptable: 'Comptable / Caissier',
    teacher: 'Enseignant',
    parent: "Parent d'élève",
    student: 'Élève',
    superadmin: 'Super Admin EducSN'
};

// Views each space may open. Every API call is also authorized server-side;
// this only keeps the UI from showing screens the user cannot use.
const VIEWS_BY_ROLE = {
    director: ['director-dashboard', 'director-students', 'director-student-detail', 'director-team', 'director-timetable', 'comptable-portal', 'director-sms', 'director-risk', 'director-pricing', 'bulletin-generator'],
    comptable: ['comptable-portal'],
    teacher: ['teacher-schedule', 'teacher-classes', 'teacher-attendance', 'teacher-grades'],
    parent: ['parent-dashboard', 'parent-schedule', 'parent-payment', 'parent-notifications'],
    student: ['student-portal'],
    superadmin: ['super-admin-portal']
};
const PUBLIC_VIEWS = ['landing', 'login', 'register', 'activate', 'privacy'];

// ---- URL routes ---------------------------------------------------------------
// Each screen has its own address (#/eleves/12, #/caisse...): the browser's back /
// forward buttons work, a refresh keeps the screen and a link can be shared.
// Hash routes need no server configuration (Vercel serves index.html as is); plain
// anchors of the landing page (#tarifs) are not routes and are left alone.
const ROUTES = {
    'landing': '', 'login': 'connexion', 'register': 'inscription', 'activate': 'activation', 'privacy': 'confidentialite',
    'director-dashboard': 'tableau-de-bord', 'director-students': 'eleves', 'director-student-detail': 'eleves/:id',
    'director-team': 'equipe', 'director-timetable': 'emploi-du-temps', 'comptable-portal': 'caisse',
    'director-sms': 'sms', 'director-risk': 'risque', 'director-pricing': 'abonnement', 'bulletin-generator': 'bulletins',
    'teacher-schedule': 'ma-semaine', 'teacher-classes': 'classe', 'teacher-attendance': 'appel', 'teacher-grades': 'notes',
    'parent-dashboard': 'suivi', 'parent-schedule': 'devoirs', 'parent-payment': 'scolarite',
    'parent-notifications': 'messages', 'student-portal': 'mon-espace', 'super-admin-portal': 'console',
};
const TITLES = {
    'landing': 'Gestion scolaire', 'login': 'Connexion', 'register': 'Inscrire mon école', 'activate': 'Activer mon compte',
    'director-dashboard': 'Tableau de bord', 'director-students': 'Classes & élèves', 'director-student-detail': 'Fiche élève',
    'director-team': 'Équipe & comptes', 'director-timetable': 'Emploi du temps', 'comptable-portal': 'Caisse & frais',
    'director-sms': 'SMS & notifications', 'director-risk': 'Risque de décrochage', 'director-pricing': 'Mon abonnement',
    'privacy': 'Confidentialité', 'bulletin-generator': 'Bulletins', 'teacher-schedule': 'Ma semaine', 'teacher-classes': 'Mes classes',
    'teacher-attendance': "Feuille d'appel", 'teacher-grades': 'Saisie des notes', 'parent-dashboard': "Suivi de l'enfant",
    'parent-schedule': 'Emploi du temps & devoirs', 'parent-payment': 'Scolarité', 'parent-notifications': 'Messages',
    'student-portal': 'Mon espace', 'super-admin-portal': 'Console EducSN',
};
const VIEW_BY_SLUG = Object.fromEntries(Object.entries(ROUTES).map(([view, slug]) => [slug, view]));

/** '#/eleves/12?enfant=3' -> { view, id, child }; null when the hash is not a route (e.g. '#tarifs'). */
export function parseRoute(hash) {
    if (hash && !hash.startsWith('#/')) return null;
    const [path, query = ''] = (hash || '#/').slice(2).split('?');
    const params = new URLSearchParams(query);
    const child = parseInt(params.get('enfant'), 10) || null;
    const detail = path.match(/^eleves\/(\d+)$/);
    if (detail) return { view: 'director-student-detail', id: parseInt(detail[1], 10), child };
    const view = VIEW_BY_SLUG[path.replace(/\/$/, '')];
    return view ? { view, id: null, child } : { view: 'landing', id: null, child: null, unknown: true };
}

export function routeFor(view, { id = null, child = null } = {}) {
    let slug = ROUTES[view] ?? '';
    if (view === 'director-student-detail') slug = id ? `eleves/${id}` : 'eleves';
    return `#/${slug}${child ? `?enfant=${child}` : ''}`;
}

function readJson(key) {
    try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (_) { return null; }
}

// Global App State
export const state = {
    role: null,
    view: 'landing',
    token: hasSession() ? 'session' : null,  // a flag: the token itself stays inside api.js
    user: readJson('educsn_user'),
    school: readJson('educsn_school'),
    selectedStudentId: null,        // director viewing a student profile
    selectedTeacherClassId: null,   // set from the school's real classes
    selectedParentStudentId: null,  // child of the parent / the logged-in student
    linkedStudents: [],
    theme: document.body.classList.contains('dark-theme') ? 'dark' : 'light' // applied by theme_init.js
};

document.addEventListener('DOMContentLoaded', () => {
    initA11y();
    if (!state.token) {
        localStorage.removeItem('educsn_school');
        localStorage.removeItem('educsn_user');
        state.school = null;
        state.user = null;
    }

    const mainContainer = document.getElementById('main-viewport');
    const navItems = document.querySelectorAll('.nav-item');
    const themeToggleBtn = document.getElementById('theme-toggle-btn');
    const childSelectDropdown = document.getElementById('child-select-dropdown');
    const headerChildSelector = document.getElementById('header-child-selector');

    const menus = {
        director: document.getElementById('menu-director'),
        comptable: document.getElementById('menu-comptable'),
        teacher: document.getElementById('menu-teacher'),
        parent: document.getElementById('menu-parent'),
        student: document.getElementById('menu-student'),
        superadmin: document.getElementById('menu-superadmin')
    };

    const userDisplay = {
        name: document.getElementById('user-name-display'),
        role: document.getElementById('user-role-display'),
        avatar: document.getElementById('user-avatar')
    };

    function isViewAllowed(view) {
        return PUBLIC_VIEWS.includes(view) || (state.role && VIEWS_BY_ROLE[state.role]?.includes(view));
    }

    function updateUserHeader() {
        const name = state.user?.full_name || '';
        if (userDisplay.name) userDisplay.name.textContent = name;
        if (userDisplay.role) userDisplay.role.textContent = ROLE_LABELS[state.role] || '';
        if (userDisplay.avatar) userDisplay.avatar.textContent = name ? name.charAt(0).toUpperCase() : '?';
    }

    async function loadLinkedStudents() {
        state.linkedStudents = [];
        state.selectedParentStudentId = null;
        if (state.role !== 'parent' && state.role !== 'student') return;
        try {
            state.linkedStudents = await fetchMyStudents();
        } catch (e) {
            console.error(e);
        }
        state.selectedParentStudentId = state.linkedStudents[0]?.id || null;

        if (childSelectDropdown) {
            childSelectDropdown.innerHTML = state.linkedStudents
                .map(s => `<option value="${s.id}">${s.name} (${s.class_name})</option>`)
                .join('');
        }
    }

    /** Child named in the URL (?enfant=), if it is one of the account's children. */
    function selectChild(childId) {
        if (!childId || !state.linkedStudents.some(s => s.id === childId)) return;
        state.selectedParentStudentId = childId;
        if (childSelectDropdown) childSelectDropdown.value = String(childId);
    }

    /** Route to open after the role is set: the one in the URL when allowed, else the role's home. */
    async function setRole(role, route = null) {
        state.role = role;
        state.selectedStudentId = null;

        Object.keys(menus).forEach(key => {
            if (menus[key]) menus[key].style.display = key === role ? 'block' : 'none';
        });

        buildMobileNav(role);

        if (headerChildSelector) {
            headerChildSelector.style.display = role === 'parent' ? 'block' : 'none';
        }
        updateUserHeader();

        await loadLinkedStudents();
        selectChild(route?.child);

        const wanted = route && VIEWS_BY_ROLE[role]?.includes(route.view) ? route : null;
        setView(wanted ? wanted.view : (VIEWS_BY_ROLE[role]?.[0] || 'landing'), wanted?.id, { replace: true });
        updateGlobalBadges();
        refreshSubscriptionBanner();
        syncAttendanceQueue();
    }

    // Trial ending, expired or read-only school: one banner above every screen of the staff.
    async function refreshSubscriptionBanner() {
        const el = document.getElementById('subscription-banner');
        if (!el) return;
        el.style.display = 'none';
        if (!['director', 'comptable', 'teacher'].includes(state.role)) return;
        try {
            const banner = subscriptionBannerHtml(await fetchSubscription(), state.role);
            if (!banner) return;
            el.className = `subscription-banner ${banner.tone}`;
            el.innerHTML = banner.html;
            el.style.display = 'block';
            el.querySelector('[data-goto]')?.addEventListener('click', (e) => {
                e.preventDefault();
                setView(e.currentTarget.dataset.goto);
            });
        } catch (_) { /* the banner is a hint: never block the screen */ }
    }
    window.refreshSubscriptionBanner = refreshSubscriptionBanner;

    function currentRoute() {
        const child = (state.role === 'parent' || state.role === 'student') && state.linkedStudents.length > 1
            ? state.selectedParentStudentId : null;
        return routeFor(state.view, { id: state.selectedStudentId, child });
    }

    /** Opens a screen and records it in the browser history (replace: no new history entry).
     *  focus: after a navigation by the user, the keyboard / screen-reader focus moves to the
     *  new screen's title (otherwise it stays on the menu link of the previous screen). */
    function setView(view, extraId = null, { replace = false, focus = !replace } = {}) {
        if (!isViewAllowed(view)) {
            view = state.role ? VIEWS_BY_ROLE[state.role][0] : 'landing';
        }
        state.view = view;
        if (view === 'director-student-detail') {
            if (extraId) state.selectedStudentId = extraId;
            if (!state.selectedStudentId) state.view = view = 'director-students';
        }

        const target = currentRoute();
        if (window.location.hash !== target) {
            window.history[replace ? 'replaceState' : 'pushState'](null, '', target);
        }
        document.title = `${TITLES[view] || 'EducSN'} · EducSN`;

        navItems.forEach(item => {
            item.classList.toggle('active', item.dataset.view === view);
            if (item.dataset.view === view) item.setAttribute('aria-current', 'page');
            else item.removeAttribute('aria-current');
        });
        updateMobileActiveTab(view);
        render().then(() => { if (focus) focusScreenTitle(); });
    }

    function focusScreenTitle() {
        const title = mainContainer.querySelector('h1, h2') || mainContainer;
        if (!title.hasAttribute('tabindex')) title.tabIndex = -1;
        title.focus({ preventScroll: true });
    }

    // "Aller au contenu" link: first stop of the keyboard, skips the menu
    document.getElementById('skip-to-content')?.addEventListener('click', (e) => {
        e.preventDefault();
        focusScreenTitle();
    });

    /** Back / forward buttons, or an address typed by hand. */
    function onLocationChange() {
        const route = parseRoute(window.location.hash);
        if (!route) return; // in-page anchor of the landing page
        if (route.unknown && state.role) { // mistyped address: back to the user's home
            setView(VIEWS_BY_ROLE[state.role][0], null, { replace: true });
            return;
        }
        if (!isViewAllowed(route.view)) {
            if (!state.role) {
                state.pendingRoute = route; // reopened after login
                setView('login', null, { replace: true });
            } else {
                setView(VIEWS_BY_ROLE[state.role][0], null, { replace: true });
            }
            return;
        }
        selectChild(route.child);
        if (route.view === state.view && route.id === (route.view === 'director-student-detail' ? state.selectedStudentId : null)
            && window.location.hash === currentRoute()) {
            return; // already displayed
        }
        setView(route.view, route.id, { replace: true, focus: true });
    }
    window.addEventListener('popstate', onLocationChange);

    function renderMessage(title, text) {
        const card = document.createElement('div');
        card.className = 'card-bg';
        card.style.cssText = 'padding:40px; border-radius:18px; border:1px solid var(--border-color); text-align:center;';
        const h = document.createElement('h3');
        h.style.cssText = 'color:var(--text-primary); margin-bottom:12px;';
        h.textContent = title;
        const p = document.createElement('p');
        p.style.color = 'var(--text-secondary)';
        p.textContent = text;
        card.append(h, p);
        mainContainer.replaceChildren(card);
    }

    // Main Renderer Router
    async function render() {
        const sidebarEl = document.querySelector('.sidebar');
        const headerEl = document.querySelector('.app-header');
        const mainLayoutEl = document.querySelector('.main-layout');
        const mobileBottomNavEl = document.querySelector('.mobile-bottom-nav');
        const mainContentEl = document.querySelector('.main-content');

        if (!isViewAllowed(state.view)) state.view = 'landing';
        const isPublicView = PUBLIC_VIEWS.includes(state.view);

        if (sidebarEl) sidebarEl.style.display = isPublicView ? 'none' : 'flex';
        if (headerEl) headerEl.style.display = isPublicView ? 'none' : 'flex';
        if (mobileBottomNavEl) mobileBottomNavEl.style.display = isPublicView ? 'none' : ''; // '' lets the CSS hide it on desktop
        if (isPublicView) document.getElementById('subscription-banner')?.style.setProperty('display', 'none');
        if (mainLayoutEl) mainLayoutEl.style.marginLeft = isPublicView ? '0' : 'var(--sidebar-width)';
        if (mainContentEl) mainContentEl.style.padding = isPublicView ? '0' : '24px';
        document.body.classList.toggle('public-view', isPublicView);

        // Same loading state on every screen until the component draws its own content;
        // on a slow connection (common on mobile data), say so instead of spinning silently.
        const renderId = ++renderCounter;
        // Each screen draws in its own element. A screen still waiting for its data when the
        // user moves on (slow connection) can only write to this element, no longer displayed:
        // it cannot overwrite the screen now on view.
        const viewRoot = document.createElement('div');
        viewRoot.className = 'view-root';
        viewRoot.innerHTML = isPublicView ? '' : loadingHtml();
        mainContainer.replaceChildren(viewRoot);
        const slowTimer = setTimeout(() => {
            const text = renderId === renderCounter && mainContainer.querySelector('.state-loading .state-text');
            if (text) text.textContent = 'Le chargement prend plus de temps que prévu… (connexion lente ?)';
        }, 8000);

        if ((state.role === 'parent' || state.role === 'student') && !isPublicView && !state.selectedParentStudentId) {
            clearTimeout(slowTimer);
            renderMessage("Aucun élève rattaché", "Aucun élève n'est encore rattaché à votre compte. Contactez le secrétariat de l'établissement.");
            return;
        }

        try {
            switch (state.view) {
                case 'director-dashboard':
                    await renderDirectorDashboard(viewRoot, (id) => setView('director-student-detail', id));
                    break;
                case 'director-students':
                    await renderStudentsList(viewRoot, (id) => setView('director-student-detail', id));
                    break;
                case 'director-student-detail':
                    if (state.selectedStudentId) {
                        await renderStudentProfile(viewRoot, state.selectedStudentId, () => setView('director-students'));
                    } else {
                        setView('director-dashboard');
                    }
                    break;
                case 'director-team':
                    await renderTeamPortal(viewRoot);
                    break;
                case 'director-sms':
                    await renderSmsPortal(viewRoot);
                    break;
                case 'director-timetable':
                    await renderDirectorTimetable(viewRoot);
                    break;
                case 'teacher-schedule':
                    await renderTeacherSchedule(viewRoot);
                    break;
                case 'parent-schedule':
                    await renderStudentPortal(viewRoot);
                    break;
                case 'director-risk':
                    await renderRiskAlerts(viewRoot);
                    break;
                case 'director-pricing':
                    await renderSubscriptionPortal(viewRoot);
                    break;
                case 'comptable-portal':
                    await renderComptablePortal(viewRoot);
                    break;
                case 'teacher-classes':
                    await renderTeacherClasses(viewRoot, (view) => setView(view));
                    break;
                case 'teacher-attendance':
                    await renderTeacherAttendance(viewRoot);
                    break;
                case 'teacher-grades':
                    await renderTeacherGrades(viewRoot);
                    break;
                case 'parent-dashboard':
                    await renderParentDashboard(viewRoot);
                    break;
                case 'parent-payment':
                    await renderParentPayment(viewRoot, () => setView('parent-dashboard'));
                    break;
                case 'parent-notifications':
                    await renderParentNotifications(viewRoot);
                    break;
                case 'student-portal':
                    await renderStudentPortal(viewRoot);
                    break;
                case 'bulletin-generator':
                    await renderBulletinGenerator(viewRoot);
                    break;
                case 'super-admin-portal':
                    await renderSuperAdminPortal(viewRoot);
                    break;
                case 'landing':
                    renderLandingPortal(viewRoot,
                        () => setView('login'),
                        (plan) => { state.registerPlan = typeof plan === 'string' ? plan : null; setView('register'); }
                    );
                    break;
                case 'privacy':
                    renderPrivacyPortal(viewRoot);
                    break;
                case 'register':
                    renderOnboardingPortal(authLayout(viewRoot, 'register'), (authData) => handleAuthSuccess(authData), state.registerPlan);
                    break;
                case 'login':
                    renderLoginPortal(authLayout(viewRoot, 'login'), (authData) => handleAuthSuccess(authData));
                    break;
                case 'activate':
                    renderActivatePortal(authLayout(viewRoot, 'activate'), (authData) => handleAuthSuccess(authData));
                    break;
                default:
                    setView('landing');
            }
        } catch (err) {
            if (renderId !== renderCounter) return;    // the user already went to another screen
            if (err?.name !== 'ApiError') console.error(err);
            if (!state.token && !isPublicView) return; // session expired: the login page is being shown
            state.lastRenderFailed = true;
            mainContainer.innerHTML = errorHtml(err);
            mainContainer.querySelector('#state-retry')?.addEventListener('click', () => render());
            mainContainer.querySelector('#state-home')?.addEventListener('click', () => setView(state.role ? VIEWS_BY_ROLE[state.role][0] : 'landing'));
            return;
        } finally {
            clearTimeout(slowTimer);
        }
        state.lastRenderFailed = false;
    }
    let renderCounter = 0;
    window.renderCurrentView = render;

    /** Sign-in pages: the school illustration beside the form (above it on a phone).
     *  Returns the element the form is drawn in. */
    function authLayout(viewRoot, kind) {
        const lines = {
            login: ['Bon retour à l\'école', 'Notes, appel, bulletins et scolarité de votre établissement, au même endroit.'],
            activate: ['Bienvenue dans votre école', 'Saisissez le code remis par la direction et choisissez votre mot de passe.'],
            register: ['Votre école en ligne en 3 étapes', 'Élèves, notes, bulletins, scolarité par Wave et Orange Money, messages aux familles.'],
        }[kind];
        viewRoot.classList.add('auth-layout', `auth-layout--${kind}`);
        viewRoot.innerHTML = `
            <aside class="auth-visual">
                <picture>
                    <source srcset="assets/illustrations/ecole-senegal.webp" type="image/webp">
                    <img src="assets/illustrations/ecole-senegal.jpg" alt="" class="auth-visual__img" width="1280" height="715">
                </picture>
                <div class="auth-visual__veil"></div>
                <div class="auth-visual__text">
                    <button type="button" class="auth-brand" id="auth-brand-btn" aria-label="Retour à l'accueil EducSN">
                        <span class="brand-mark" aria-hidden="true"><i class="fa-solid fa-graduation-cap"></i></span>
                        <span class="brand-word">Educ<span>SN</span></span>
                    </button>
                    <p class="auth-visual__title">${lines[0]}</p>
                    <p class="auth-visual__lead">${lines[1]}</p>
                </div>
            </aside>
            <div class="auth-panel"></div>`;
        viewRoot.querySelector('#auth-brand-btn').addEventListener('click', () => setView('landing'));
        return viewRoot.querySelector('.auth-panel');
    } // see refreshView() in ui_states.js

    // Connection lost / back: tell the user, and reload the screen that failed meanwhile
    window.addEventListener('offline', () => window.showToast?.('Connexion Internet perdue : les données affichées peuvent ne plus être à jour.', 'warning'));
    window.addEventListener('online', () => {
        window.showToast?.('Connexion rétablie.');
        syncAttendanceQueue();
        if (state.lastRenderFailed) render();
    });

    async function updateGlobalBadges() {
        const riskBadge = document.getElementById('risk-alert-badge');
        if (state.role === 'director' && riskBadge) {
            try {
                const risks = await fetchDropoutRisk();
                const highRisks = risks.filter(r => r.risk_score >= 70).length;
                riskBadge.textContent = highRisks;
                riskBadge.style.display = highRisks > 0 ? 'inline-block' : 'none';
            } catch (e) {
                console.error("Badge update error:", e);
            }
        } else if (riskBadge) {
            riskBadge.style.display = 'none';
        }

        if (state.role === 'parent' && state.selectedParentStudentId) {
            await updateParentSmsBadge();
        }
    }

    // Real addresses on the menu links: "open in a new tab" and copy-link work too.
    // A plain click stays in the app (no reload).
    const isPlainClick = (e) => e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
    navItems.forEach(item => {
        item.setAttribute('href', routeFor(item.dataset.view));
        item.addEventListener('click', (e) => {
            if (!isPlainClick(e)) return;
            e.preventDefault();
            setView(item.dataset.view);
        });
    });

    // ---- Mobile bottom bar (the sidebar is hidden below 992px) -------------------
    // Built from the current role's sidebar menu: first tabs directly, the rest plus
    // the account actions (password, logout) in a "Plus" sheet.
    const MOBILE_DIRECT_TABS = 4;
    let installPrompt = null; // browser's install offer, kept for our own "Installer" button

    async function installApp() {
        if (!installPrompt) return;
        installPrompt.prompt();
        await installPrompt.userChoice;
        installPrompt = null;
        const btn = document.getElementById('install-app-btn');
        if (btn) btn.hidden = true;
    }

    function navEntries(role) {
        return [...(menus[role]?.querySelectorAll('.nav-item') || [])].map(a => ({
            view: a.dataset.view,
            // Text nodes only: the (often hidden) unread badge is not part of the label
            label: [...a.childNodes].filter(n => n.nodeType === Node.TEXT_NODE).map(n => n.textContent).join(' ').trim().replace(/\s+/g, ' '),
            icon: a.querySelector('.nav-icon i')?.className || 'fa-solid fa-circle'
        }));
    }

    function mobileTab(entry, onClick = () => setView(entry.view)) {
        const a = document.createElement('a');
        a.href = entry.view ? routeFor(entry.view) : '#/';
        a.className = 'mobile-nav-item';
        a.dataset.view = entry.view;
        const i = document.createElement('i');
        i.className = entry.icon;
        const span = document.createElement('span');
        span.textContent = entry.label.length > 14 ? entry.label.slice(0, 13) + '…' : entry.label;
        a.title = entry.label;
        a.append(i, span);
        a.addEventListener('click', (e) => { e.preventDefault(); onClick(); });
        return a;
    }

    function openMoreSheet(extraEntries) {
        document.getElementById('mobile-more-sheet')?.remove();
        const sheet = document.createElement('div');
        sheet.id = 'mobile-more-sheet';
        sheet.setAttribute('role', 'dialog');
        sheet.setAttribute('aria-modal', 'true');
        sheet.style.cssText = 'position:fixed; inset:0; background:rgba(0,0,0,0.5); z-index:100000; display:flex; align-items:flex-end;';
        const panel = document.createElement('div');
        panel.style.cssText = 'background:var(--card-bg); color:var(--text-primary); width:100%; border-radius:18px 18px 0 0; padding:18px; display:grid; gap:8px;';
        const button = (label, icon, onClick) => {
            const b = document.createElement('button');
            b.className = 'sidebar-account-btn';
            b.style.display = 'flex';
            b.style.justifyContent = 'flex-start';
            const ic = document.createElement('i');
            ic.className = icon;
            b.append(ic, ' ', label);
            b.addEventListener('click', () => { sheet.remove(); onClick(); });
            return b;
        };
        extraEntries.forEach(entry => panel.append(button(entry.label, entry.icon, () => setView(entry.view))));
        if (installPrompt) panel.append(button("Installer l'application", 'fa-solid fa-mobile-screen-button', installApp));
        panel.append(
            button('Confidentialité', 'fa-solid fa-shield-halved', () => setView('privacy')),
            button('Changer mon mot de passe', 'fa-solid fa-key', () => document.getElementById('change-password-btn')?.click()),
            button('Se déconnecter', 'fa-solid fa-right-from-bracket', () => document.getElementById('header-logout-btn')?.click())
        );
        sheet.append(panel);
        sheet.addEventListener('click', (e) => { if (e.target === sheet) sheet.remove(); });
        document.body.append(sheet);
    }

    function buildMobileNav(role) {
        const nav = document.querySelector('.mobile-bottom-nav');
        if (!nav) return;
        const entries = navEntries(role);
        const direct = entries.slice(0, MOBILE_DIRECT_TABS);
        const extra = entries.slice(MOBILE_DIRECT_TABS);
        nav.replaceChildren(...direct.map(mobileTab));
        nav.append(mobileTab({ view: '', label: 'Plus', icon: 'fa-solid fa-ellipsis' }, () => openMoreSheet(extra)));
    }

    function updateMobileActiveTab(viewName) {
        document.querySelectorAll('.mobile-nav-item').forEach(item => {
            const current = !!viewName && item.dataset.view === viewName;
            item.classList.toggle('active', current);
            if (current) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
        });
    }

    if (childSelectDropdown) {
        childSelectDropdown.addEventListener('change', (e) => {
            state.selectedParentStudentId = parseInt(e.target.value, 10);
            window.history.replaceState(null, '', currentRoute()); // the child stays selected after a refresh
            render();
            updateParentSmsBadge();
        });
    }

    /** The button shows what a click will do: the sun in dark mode, the moon in light mode. */
    function showThemeButton() {
        const dark = state.theme === 'dark';
        const label = dark ? 'Passer en mode clair' : 'Passer en mode sombre';
        const icon = document.querySelector('#theme-icon i');
        if (icon) icon.className = `fa-solid ${dark ? 'fa-sun' : 'fa-moon'}`;
        themeToggleBtn?.setAttribute('title', label);
        themeToggleBtn?.setAttribute('aria-label', label);
    }
    showThemeButton();

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener('click', () => {
            const dark = state.theme === 'light';
            state.theme = dark ? 'dark' : 'light';
            document.body.classList.toggle('dark-theme', dark);
            document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#16130f' : '#0b6b43');
            try { localStorage.setItem('educsn_theme', state.theme); } catch (_) { /* not remembered, still applied */ }
            showThemeButton();
            if (state.view === 'director-dashboard') render(); // the charts take their colours when drawn
            window.showToast?.(dark ? 'Mode sombre activé.' : 'Mode clair activé.');
        });
    }

    // Toast alerts: the message is inserted as text, never as HTML.
    // tone: 'info' (default), 'warning' or 'error' (stays longer, read out at once)
    window.showToast = function(message, tone = 'info') {
        const toast = document.createElement('div');
        toast.className = `toast-alert toast-${tone}`;
        const icon = document.createElement('span');
        icon.innerHTML = tone === 'error' ? '<i class="fa-solid fa-circle-exclamation"></i>'
            : tone === 'warning' ? '<i class="fa-solid fa-triangle-exclamation"></i>' : '<i class="fa-solid fa-bell"></i>';
        icon.setAttribute('aria-hidden', 'true');
        const body = document.createElement('div');
        body.textContent = String(message ?? '');
        toast.append(icon, ' ', body);
        document.body.appendChild(toast);
        announce(message, { assertive: tone === 'error' }); // screen readers hear it too

        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(20px)';
            setTimeout(() => toast.remove(), 400);
        }, tone === 'error' ? 6000 : 3000);
    };

    const headerLogoutBtn = document.getElementById('header-logout-btn');
    const changePasswordBtn = document.getElementById('change-password-btn');
    const schoolLogoImg = document.getElementById('school-logo-img');
    const schoolNameEl = document.getElementById('school-name-text');

    function updateHeaderSchoolInfo() {
        if (schoolNameEl) {
            schoolNameEl.textContent = state.school?.name || (state.role === 'superadmin' ? 'EducSN' : 'Mon Établissement');
        }
        if (schoolLogoImg) {
            const logo = state.school?.logo_url;
            if (isStoredLogo(logo)) {
                schoolLogoImg.src = logo;
                schoolLogoImg.style.display = 'inline-block';
            } else {
                schoolLogoImg.removeAttribute('src');
                schoolLogoImg.style.display = 'none';
            }
        }
        if (headerLogoutBtn) headerLogoutBtn.style.display = state.user ? 'inline-flex' : 'none';
        if (changePasswordBtn) changePasswordBtn.style.display = state.user ? 'inline-flex' : 'none';
    }

    function handleAuthSuccess(authData) {
        state.token = 'session';
        state.user = authData.user;
        state.school = authData.school;

        saveTokens(authData);
        localStorage.setItem('educsn_user', JSON.stringify(authData.user));
        localStorage.setItem('educsn_school', JSON.stringify(authData.school));

        updateHeaderSchoolInfo();
        // Back to the page that was asked for before logging in (e.g. a shared link)
        attendanceStore.forgetRosterExcept(authData.user.id);
        const route = state.pendingRoute;
        state.pendingRoute = null;
        setRole(ROLE_MAP[authData.user.role] || 'director', route);
    }

    function logout(message) {
        state.token = null;
        state.user = null;
        state.school = null;
        state.role = null;
        state.selectedStudentId = null;
        state.linkedStudents = [];
        clearTokens();
        localStorage.removeItem('educsn_user');
        localStorage.removeItem('educsn_school');
        Object.values(menus).forEach(m => { if (m) m.style.display = 'none'; });
        updateHeaderSchoolInfo();
        if (message && window.showToast) window.showToast(message);
        setView('login');
    }

    // Any API call answered 401 (expired / revoked session) brings the user back to login.
    window.addEventListener('educsn:unauthorized', () => {
        if (state.token) logout("Votre session a expiré. Veuillez vous reconnecter.");
    });

    window.navigateToLogin = () => setView('login');
    /** Called by the settings screen after the director changed the logo. */
    window.setSchoolLogo = (logo) => {
        if (!state.school) return;
        state.school = { ...state.school, logo_url: logo };
        try { localStorage.setItem('educsn_school', JSON.stringify(state.school)); } catch (_) { /* full storage */ }
        updateHeaderSchoolInfo();
    };
    window.navigateToRegister = () => setView('register');
    window.navigateToActivate = () => setView('activate');

    document.getElementById('go-to-landing-btn')?.addEventListener('click', () => setView('landing'));

    const logoContainerEl = document.querySelector('.logo-container');
    if (logoContainerEl) {
        logoContainerEl.style.cursor = 'pointer';
        logoContainerEl.addEventListener('click', () => setView('landing'));
    }

    if (headerLogoutBtn) {
        headerLogoutBtn.addEventListener('click', async () => {
            // Explicit logout only (not an expired session): nothing of the account stays on the phone
            await syncAttendanceQueue();
            const waiting = attendanceStore.pending(state.user?.id).length;
            if (waiting && !await confirmDialog({
                title: 'Se déconnecter quand même ?',
                message: `${waiting} appel(s) n'ont pas encore été envoyés et seront perdus.`,
                confirmLabel: 'Se déconnecter', cancelLabel: 'Rester connecté', danger: true,
            })) return;
            attendanceStore.clear(state.user?.id);
            await endSession();
            logout("Vous avez été déconnecté.");
        });
    }

    // Change own password (any role)
    if (changePasswordBtn) {
        changePasswordBtn.addEventListener('click', () => {
            document.getElementById('password-modal')?.remove();
            const modal = document.createElement('div');
            modal.id = 'password-modal';
            modal.setAttribute('role', 'dialog');
            modal.setAttribute('aria-modal', 'true');
            modal.style.cssText = 'position:fixed; inset:0; background:rgba(0,0,0,0.55); z-index:99999; display:flex; align-items:center; justify-content:center; padding:16px;';
            modal.innerHTML = `
                <form id="password-form" style="background:var(--card-bg); color:var(--text-primary); width:100%; max-width:420px; border-radius:18px; border:1px solid var(--border-color); padding:26px; display:grid; gap:14px;">
                    <h2 style="font-size:19px; font-weight:800; margin:0;"><i class="u-accent fa-solid fa-key"></i> Changer mon mot de passe</h2>
                    <div><label class="phone-input-lbl" for="pwd-current">MOT DE PASSE ACTUEL</label>
                        <input id="pwd-current" type="password" class="u-w-full u-mt-6 phone-text-field" required autocomplete="current-password"></div>
                    <div><label class="phone-input-lbl" for="pwd-new">NOUVEAU MOT DE PASSE</label>
                        <input id="pwd-new" type="password" class="u-w-full u-mt-6 phone-text-field" required minlength="8" autocomplete="new-password" placeholder="8 caractères minimum, lettres et chiffres"></div>
                    <div><label class="phone-input-lbl" for="pwd-new2">CONFIRMER</label>
                        <input id="pwd-new2" type="password" class="u-w-full u-mt-6 phone-text-field" required minlength="8" autocomplete="new-password"></div>
                    <div class="u-flex u-gap-10 u-justify-end">
                        <button type="button" class="table-action-btn" id="pwd-cancel">Annuler</button>
                        <button type="submit" class="save-section-btn">Enregistrer</button>
                    </div>
                </form>`;
            document.body.appendChild(modal);
            modal.querySelector('#pwd-current').focus();
            modal.querySelector('#pwd-cancel').addEventListener('click', () => modal.remove());
            modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
            modal.querySelector('#password-form').addEventListener('submit', async (e) => {
                e.preventDefault();
                const newPassword = modal.querySelector('#pwd-new').value;
                if (newPassword !== modal.querySelector('#pwd-new2').value) {
                    notifyError('Les deux mots de passe ne correspondent pas.');
                    return;
                }
                try {
                    // Other devices are logged out; this session continues with fresh tokens.
                    const data = await changePassword({ current_password: modal.querySelector('#pwd-current').value, new_password: newPassword });
                    saveTokens(data);
                    state.token = 'session';
                    modal.remove();
                    window.showToast?.('Mot de passe modifié. Vos autres appareils ont été déconnectés.');
                } catch (err) {
                    notifyError(err);
                }
            });
        });
    }

    // Back from the payment gateway: ask the server for the real status (never trust the URL)
    async function handlePaymentReturn() {
        const params = new URLSearchParams(window.location.search);
        const ref = params.get('payment_ref');
        if (!ref) return;
        window.history.replaceState(null, '', window.location.pathname + window.location.hash);
        if (!state.token) return;
        try {
            const r = await syncPayment(ref);
            const messages = {
                'Confirmé': `Paiement confirmé. Reçu ${r.receipt_number}.`,
                'Rejeté': "Le paiement n'a pas abouti. Aucun montant n'a été débité.",
            };
            window.showToast?.(messages[r.status] || (params.get('cancelled') ? 'Paiement annulé.' : 'Paiement en cours de validation par l\'opérateur.'));
            if (state.role === 'parent') setView('parent-payment');
        } catch (e) {
            window.showToast?.(e.message);
        }
    }

    // Startup: resume an existing session on the screen of the URL, otherwise show the
    // public page of the URL (a private address asks to log in first, then opens).
    updateHeaderSchoolInfo();
    const startRoute = parseRoute(window.location.hash);
    if (state.token && state.user && ROLE_MAP[state.user.role]) {
        resumeSession().then((outcome) => {
            if (outcome === 'expired') {
                state.pendingRoute = startRoute;
                logout('Votre session a expiré. Veuillez vous reconnecter.');
                return;
            }
            setRole(ROLE_MAP[state.user.role], startRoute).then(handlePaymentReturn);
        });
    } else if (startRoute && !PUBLIC_VIEWS.includes(startRoute.view)) {
        state.pendingRoute = startRoute;
        setView('login', null, { replace: true });
    } else if (startRoute) {
        setView(startRoute.view, null, { replace: true });
    } else {
        // In-page anchor (#tarifs): show the landing page without touching the URL
        state.view = 'landing';
        document.title = `${TITLES.landing} · EducSN`;
        render();
    }

    // ---- Installable application (PWA) -------------------------------------------------------
    // Offline shell + home-screen install. The API is never cached (see sw.js).
    if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
        navigator.serviceWorker.register('/sw.js').catch(err => console.warn('Service worker:', err));
    }
    const installBtn = document.getElementById('install-app-btn');
    window.addEventListener('beforeinstallprompt', (e) => {
        e.preventDefault(); // offered from our own button (sidebar / "Plus" menu) instead
        installPrompt = e;
        if (installBtn) installBtn.hidden = false;
    });
    window.addEventListener('appinstalled', () => {
        installPrompt = null;
        if (installBtn) installBtn.hidden = true;
        window.showToast?.("EducSN est installé : retrouvez-le sur votre écran d'accueil.");
    });
    installBtn?.addEventListener('click', installApp);

    // Refresh badges in the background (director only, see updateGlobalBadges)
    setInterval(updateGlobalBadges, 60000);
    // The browser's "online" event is unreliable on phones: also try regularly
    setInterval(syncAttendanceQueue, 60000);
});
