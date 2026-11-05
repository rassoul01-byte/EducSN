import { renderDirectorDashboard, renderStudentsList, renderRiskAlerts, renderStudentProfile } from './components/director_dashboard.js';
import { renderSubscriptionPortal, subscriptionBannerHtml } from './components/subscription_portal.js';
import { renderTeacherQrCode, renderTeacherAttendance, renderTeacherGrades } from './components/teacher_portal.js';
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
import { fetchDropoutRisk, fetchMyStudents, changePassword, saveTokens, clearTokens, syncPayment, fetchSubscription } from './api.js';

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
    teacher: ['teacher-schedule', 'teacher-qrcode', 'teacher-attendance', 'teacher-grades'],
    parent: ['parent-dashboard', 'parent-schedule', 'parent-payment', 'parent-notifications'],
    student: ['student-portal'],
    superadmin: ['super-admin-portal']
};
const PUBLIC_VIEWS = ['landing', 'login', 'register', 'activate'];

function readJson(key) {
    try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (_) { return null; }
}

// Global App State
export const state = {
    role: null,
    view: 'landing',
    token: localStorage.getItem('educsn_token') || null,
    user: readJson('educsn_user'),
    school: readJson('educsn_school'),
    selectedStudentId: null,        // director viewing a student profile
    selectedTeacherClassId: null,   // set from the school's real classes
    selectedParentStudentId: null,  // child of the parent / the logged-in student
    linkedStudents: [],
    isClassQrScanned: false,
    theme: 'light'
};

document.addEventListener('DOMContentLoaded', () => {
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

    const helpCard = {
        text: document.getElementById('help-text'),
        step: document.querySelector('.help-step-badge')
    };

    const HELP_TEXTS = {
        director: "Directeur : suivez les effectifs, l'assiduité, le recouvrement et les alertes de décrochage.",
        comptable: "Comptable : confirmez les paiements Mobile Money reçus, enregistrez les espèces et relancez les impayés.",
        teacher: "Enseignant : sélectionnez votre classe, faites l'appel et saisissez les notes.",
        parent: "Parent : suivez les notes et absences de votre enfant et réglez la scolarité.",
        student: "Élève : consultez votre emploi du temps, vos devoirs et vos résultats.",
        superadmin: "Super Admin : activez les établissements après vérification de leur paiement."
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

    async function setRole(role) {
        state.role = role;
        state.selectedStudentId = null;

        Object.keys(menus).forEach(key => {
            if (menus[key]) menus[key].style.display = key === role ? 'block' : 'none';
        });

        buildMobileNav(role);

        if (headerChildSelector) {
            headerChildSelector.style.display = role === 'parent' ? 'block' : 'none';
        }
        if (helpCard.text) helpCard.text.textContent = HELP_TEXTS[role] || '';
        if (helpCard.step) helpCard.step.textContent = ROLE_LABELS[role] || '';
        updateUserHeader();

        await loadLinkedStudents();

        state.view = VIEWS_BY_ROLE[role]?.[0] || 'landing';
        const activeNav = menus[role]?.querySelector('.nav-item');
        if (activeNav) setActiveNavItem(activeNav);

        render();
        updateGlobalBadges();
        refreshSubscriptionBanner();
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

    function setView(view, extraId = null) {
        if (!isViewAllowed(view)) {
            view = state.role ? VIEWS_BY_ROLE[state.role][0] : 'landing';
        }
        state.view = view;
        if (extraId && view === 'director-student-detail') {
            state.selectedStudentId = extraId;
        }

        const navItem = document.querySelector(`.nav-item[data-view="${view}"]`);
        if (navItem) setActiveNavItem(navItem);

        updateMobileActiveTab(view);
        render();
    }

    function setActiveNavItem(element) {
        navItems.forEach(item => item.classList.remove('active'));
        element.classList.add('active');
    }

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

        mainContainer.innerHTML = '';

        if ((state.role === 'parent' || state.role === 'student') && !isPublicView && !state.selectedParentStudentId) {
            renderMessage("Aucun élève rattaché", "Aucun élève n'est encore rattaché à votre compte. Contactez le secrétariat de l'établissement.");
            return;
        }

        try {
            switch (state.view) {
                case 'director-dashboard':
                    await renderDirectorDashboard(mainContainer, (id) => setView('director-student-detail', id));
                    break;
                case 'director-students':
                    await renderStudentsList(mainContainer, (id) => setView('director-student-detail', id));
                    break;
                case 'director-student-detail':
                    if (state.selectedStudentId) {
                        await renderStudentProfile(mainContainer, state.selectedStudentId, () => setView('director-students'));
                    } else {
                        setView('director-dashboard');
                    }
                    break;
                case 'director-team':
                    await renderTeamPortal(mainContainer);
                    break;
                case 'director-sms':
                    await renderSmsPortal(mainContainer);
                    break;
                case 'director-timetable':
                    await renderDirectorTimetable(mainContainer);
                    break;
                case 'teacher-schedule':
                    await renderTeacherSchedule(mainContainer);
                    break;
                case 'parent-schedule':
                    await renderStudentPortal(mainContainer);
                    break;
                case 'director-risk':
                    await renderRiskAlerts(mainContainer);
                    break;
                case 'director-pricing':
                    await renderSubscriptionPortal(mainContainer);
                    break;
                case 'comptable-portal':
                    await renderComptablePortal(mainContainer);
                    break;
                case 'teacher-qrcode':
                    await renderTeacherQrCode(mainContainer, () => setView('teacher-attendance'));
                    break;
                case 'teacher-attendance':
                    await renderTeacherAttendance(mainContainer);
                    break;
                case 'teacher-grades':
                    await renderTeacherGrades(mainContainer);
                    break;
                case 'parent-dashboard':
                    await renderParentDashboard(mainContainer);
                    break;
                case 'parent-payment':
                    await renderParentPayment(mainContainer, () => setView('parent-dashboard'));
                    break;
                case 'parent-notifications':
                    await renderParentNotifications(mainContainer);
                    break;
                case 'student-portal':
                    await renderStudentPortal(mainContainer);
                    break;
                case 'bulletin-generator':
                    await renderBulletinGenerator(mainContainer);
                    break;
                case 'super-admin-portal':
                    await renderSuperAdminPortal(mainContainer);
                    break;
                case 'landing':
                    renderLandingPortal(mainContainer,
                        () => setView('login'),
                        (plan) => { state.registerPlan = typeof plan === 'string' ? plan : null; setView('register'); },
                        () => setView('login')
                    );
                    break;
                case 'register':
                    renderOnboardingPortal(mainContainer, (authData) => handleAuthSuccess(authData), state.registerPlan);
                    break;
                case 'login':
                    renderLoginPortal(mainContainer, (authData) => handleAuthSuccess(authData));
                    break;
                case 'activate':
                    renderActivatePortal(mainContainer, (authData) => handleAuthSuccess(authData));
                    break;
                default:
                    setView('landing');
            }
        } catch (err) {
            console.error(err);
            if (!state.token) return; // session expired: the login page is being shown
            renderMessage("Impossible de charger cette page", "Le service est momentanément indisponible ou vous n'avez pas accès à ces données. Réessayez dans quelques instants.");
        }
    }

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

    navItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            setView(item.dataset.view);
        });
    });

    // ---- Mobile bottom bar (the sidebar is hidden below 992px) -------------------
    // Built from the current role's sidebar menu: first tabs directly, the rest plus
    // the account actions (password, logout) in a "Plus" sheet.
    const MOBILE_DIRECT_TABS = 4;

    function navEntries(role) {
        return [...(menus[role]?.querySelectorAll('.nav-item') || [])].map(a => ({
            view: a.dataset.view,
            label: a.textContent.trim().replace(/\s+/g, ' '),
            icon: a.querySelector('.nav-icon i')?.className || 'fa-solid fa-circle'
        }));
    }

    function mobileTab(entry, onClick = () => setView(entry.view)) {
        const a = document.createElement('a');
        a.href = '#';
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
        panel.append(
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
        document.querySelectorAll('.mobile-nav-item').forEach(item => item.classList.toggle('active', !!viewName && item.dataset.view === viewName));
    }

    if (childSelectDropdown) {
        childSelectDropdown.addEventListener('change', (e) => {
            state.selectedParentStudentId = parseInt(e.target.value, 10);
            render();
            updateParentSmsBadge();
        });
    }

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener('click', () => {
            const themeIcon = document.getElementById('theme-icon');
            const dark = state.theme === 'light';
            document.body.classList.toggle('dark-theme', dark);
            if (themeIcon) themeIcon.textContent = dark ? '🌙' : '☀️';
            state.theme = dark ? 'dark' : 'light';
            if (window.showToast) window.showToast(dark ? "Mode Sombre activé 🌙" : "Mode Clair activé ☀️");
        });
    }

    // Toast alerts: the message is inserted as text, never as HTML.
    window.showToast = function(message) {
        const toast = document.createElement('div');
        toast.className = 'toast-alert';
        const icon = document.createElement('span');
        icon.innerHTML = '<i class="fa-solid fa-bell"></i>';
        const body = document.createElement('div');
        body.textContent = String(message ?? '');
        toast.append(icon, ' ', body);
        document.body.appendChild(toast);

        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(20px)';
            setTimeout(() => toast.remove(), 400);
        }, 3000);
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
            if (logo && logo.startsWith('https://')) {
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
        state.token = authData.access_token;
        state.user = authData.user;
        state.school = authData.school;

        saveTokens(authData);
        localStorage.setItem('educsn_user', JSON.stringify(authData.user));
        localStorage.setItem('educsn_school', JSON.stringify(authData.school));

        updateHeaderSchoolInfo();
        setRole(ROLE_MAP[authData.user.role] || 'director');
    }

    function logout(message) {
        state.token = null;
        state.user = null;
        state.school = null;
        state.role = null;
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
    window.navigateToRegister = () => setView('register');
    window.navigateToActivate = () => setView('activate');

    document.getElementById('go-to-landing-btn')?.addEventListener('click', () => setView('landing'));

    const logoContainerEl = document.querySelector('.logo-container');
    if (logoContainerEl) {
        logoContainerEl.style.cursor = 'pointer';
        logoContainerEl.addEventListener('click', () => setView('landing'));
    }

    if (headerLogoutBtn) {
        headerLogoutBtn.addEventListener('click', () => logout("Vous avez été déconnecté."));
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
                    <h2 style="font-size:19px; font-weight:800; margin:0;"><i class="fa-solid fa-key" style="color:var(--accent-color);"></i> Changer mon mot de passe</h2>
                    <div><label class="phone-input-lbl" for="pwd-current">MOT DE PASSE ACTUEL</label>
                        <input id="pwd-current" type="password" class="phone-text-field" required autocomplete="current-password" style="width:100%; margin-top:6px;"></div>
                    <div><label class="phone-input-lbl" for="pwd-new">NOUVEAU MOT DE PASSE</label>
                        <input id="pwd-new" type="password" class="phone-text-field" required minlength="8" autocomplete="new-password" placeholder="8 caractères minimum, lettres et chiffres" style="width:100%; margin-top:6px;"></div>
                    <div><label class="phone-input-lbl" for="pwd-new2">CONFIRMER</label>
                        <input id="pwd-new2" type="password" class="phone-text-field" required minlength="8" autocomplete="new-password" style="width:100%; margin-top:6px;"></div>
                    <div style="display:flex; gap:10px; justify-content:flex-end;">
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
                    alert('Les deux mots de passe ne correspondent pas.');
                    return;
                }
                try {
                    // Other devices are logged out; this session continues with fresh tokens.
                    const data = await changePassword({ current_password: modal.querySelector('#pwd-current').value, new_password: newPassword });
                    saveTokens(data);
                    state.token = data.access_token;
                    modal.remove();
                    window.showToast?.('Mot de passe modifié. Vos autres appareils ont été déconnectés.');
                } catch (err) {
                    alert(err.message);
                }
            });
        });
    }

    // Back from the payment gateway: ask the server for the real status (never trust the URL)
    async function handlePaymentReturn() {
        const params = new URLSearchParams(window.location.search);
        const ref = params.get('payment_ref');
        if (!ref) return;
        window.history.replaceState({}, '', window.location.pathname);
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

    // Startup: resume an existing session, otherwise show the public landing page.
    updateHeaderSchoolInfo();
    if (state.token && state.user && ROLE_MAP[state.user.role]) {
        setRole(ROLE_MAP[state.user.role]).then(handlePaymentReturn);
    } else {
        state.view = 'landing';
        render();
    }

    // Refresh badges in the background (director only, see updateGlobalBadges)
    setInterval(updateGlobalBadges, 60000);
});
