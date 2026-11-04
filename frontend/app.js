import { renderDirectorDashboard, renderStudentsList, renderDetailedAiAlerts, renderPricingRoadmap, renderStudentProfile } from './components/director_dashboard.js';
import { renderTeacherQrCode, renderTeacherAttendance, renderTeacherGrades } from './components/teacher_portal.js';
import { renderParentDashboard, renderParentPayment, renderParentNotifications, updateParentSmsBadge } from './components/parent_portal.js';
import { renderComptablePortal } from './components/comptable_portal.js';
import { renderStudentPortal } from './components/student_portal.js';
import { renderBulletinGenerator } from './components/bulletin_generator.js';
import { renderSuperAdminPortal } from './components/super_admin_portal.js';
import { renderOnboardingPortal } from './components/onboarding_portal.js';
import { renderLoginPortal } from './components/login_portal.js';
import { renderLandingPortal } from './components/landing_portal.js';
import { triggerSync, fetchSummary, API_BASE_URL } from './api.js';

// Global App State
export const state = {
    role: 'director', // director, teacher, parent, comptable, student
    view: 'landing', // Default to public SunuEcole-inspired landing page
    token: localStorage.getItem('educsn_token') || null,
    user: JSON.parse(localStorage.getItem('educsn_user') || 'null'),
    school: (() => {
        const s = JSON.parse(localStorage.getItem('educsn_school') || 'null');
        if (s && s.name && (s.name.toLowerCase().includes("sacr") || s.name.toLowerCase().includes("coeur") || s.name.toLowerCase().includes("cœur"))) {
            localStorage.removeItem('educsn_school');
            localStorage.removeItem('educsn_user');
            localStorage.removeItem('educsn_token');
            return null;
        }
        return s;
    })(),
    selectedStudentId: null, // For director viewing student details
    selectedTeacherClassId: 4, // Default to class 3ème A (ID: 4) for teachers
    selectedParentStudentId: 1, // Default to Moussa Diop (ID: 1) for parent
    isClassQrScanned: false, // QR Scan simulation state for teachers
    theme: 'light'
};

document.addEventListener('DOMContentLoaded', () => {
    // Purge legacy demo school cache
    if (!localStorage.getItem('educsn_token')) {
        localStorage.removeItem('educsn_school');
        localStorage.removeItem('educsn_user');
        state.school = null;
        state.user = null;
    }

    const mainContainer = document.getElementById('main-viewport');
    const roleButtons = document.querySelectorAll('.role-btn');
    const navItems = document.querySelectorAll('.nav-item');
    const syncBtn = document.getElementById('api-sync-btn');
    const syncOverlay = document.getElementById('sync-overlay');
    const themeToggleBtn = document.getElementById('theme-toggle-btn');
    const childSelectDropdown = document.getElementById('child-select-dropdown');
    const headerChildSelector = document.getElementById('header-child-selector');

    // Sidebar navigation menus
    const menus = {
        director: document.getElementById('menu-director'),
        comptable: document.getElementById('menu-comptable'),
        teacher: document.getElementById('menu-teacher'),
        parent: document.getElementById('menu-parent'),
        student: document.getElementById('menu-student')
    };

    // User display details in header
    const userDisplay = {
        name: document.getElementById('user-name-display'),
        role: document.getElementById('user-role-display'),
        avatar: document.getElementById('user-avatar')
    };

    // Presentation instructions depending on role
    const helpCard = {
        text: document.getElementById('help-text'),
        step: document.querySelector('.help-step-badge')
    };

    function setRole(role) {
        state.role = role;
        state.selectedStudentId = null;
        
        // Update active class on role buttons
        roleButtons.forEach(btn => {
            btn.classList.toggle('active', btn.dataset.role === role);
        });

        // Hide all sidebar menus, show active one
        Object.keys(menus).forEach(key => {
            if (menus[key]) {
                menus[key].style.display = key === role ? 'block' : 'none';
            }
        });

        // Update header details and presentation aids
        if (role === 'director') {
            state.view = 'director-dashboard';
            userDisplay.name.textContent = 'M. Seydina Wade';
            userDisplay.role.textContent = 'Directeur Principal';
            userDisplay.avatar.textContent = 'SW';
            headerChildSelector.style.display = 'none';
            
            helpCard.text.textContent = 'Directeur : Suivez les données financières de l\'école (frais de scolarité Wave), le taux d\'assiduité et lancez des alertes grâce à l\'IA prédictive de décrochage.';
            helpCard.step.textContent = 'Étape 1 : Supervision';
        } else if (role === 'comptable') {
            state.view = 'comptable-portal';
            userDisplay.name.textContent = 'M. Ibrahima Diagne';
            userDisplay.role.textContent = 'Comptable / Caissier';
            userDisplay.avatar.textContent = 'ID';
            headerChildSelector.style.display = 'none';
            
            helpCard.text.textContent = 'Comptable : Enregistrez les encaissements en espèces au guichet, suivez les reliquats par élève et relancez les parents par SMS automatique.';
            helpCard.step.textContent = 'Comptabilité';
        } else if (role === 'teacher') {
            state.view = 'teacher-qrcode';
            userDisplay.name.textContent = 'Mme Aby Faye';
            userDisplay.role.textContent = 'Professeur de Français';
            userDisplay.avatar.textContent = 'AF';
            headerChildSelector.style.display = 'none';
            
            helpCard.text.textContent = 'Enseignant : Sélectionnez votre classe, simulez le scan du QR code, puis effectuez l\'appel (présences) ou saisissez les notes.';
            helpCard.step.textContent = 'Étape 2 : Saisie de terrain';
        } else if (role === 'parent') {
            state.view = 'parent-dashboard';
            // Sync parent name with selected child
            updateParentHeaderInfo();
            headerChildSelector.style.display = 'block';
            
            helpCard.text.textContent = 'Parent : Suivez en temps réel les notes et absences de votre enfant. Simulez un paiement mobile Wave / Orange Money et consultez la boîte de notifications.';
            helpCard.step.textContent = 'Étape 3 : Familles';
        } else if (role === 'student') {
            state.view = 'student-portal';
            userDisplay.name.textContent = 'Élève Démo';
            userDisplay.role.textContent = 'Élève (3ème A)';
            userDisplay.avatar.textContent = 'EL';
            headerChildSelector.style.display = 'none';
            
            helpCard.text.textContent = 'Élève : Consultez votre emploi du temps, faites vos devoirs dans votre carnet de textes et suivez vos résultats scolaires.';
            helpCard.step.textContent = 'Espace Élève';
        }

        // Highlight first item of the new role's menu
        if (menus[role]) {
            const activeNav = menus[role].querySelector('.nav-item');
            if (activeNav) {
                setActiveNavItem(activeNav);
                state.view = activeNav.dataset.view;
            }
        }

        render();
        updateGlobalBadges();
    }

    function updateParentHeaderInfo() {
        if (state.selectedParentStudentId == 1) {
            userDisplay.name.textContent = 'Parent d\'Élève';
            userDisplay.role.textContent = 'Parent d\'élève (3ème A)';
            userDisplay.avatar.textContent = 'PA';
        } else if (state.selectedParentStudentId == 2) {
            userDisplay.name.textContent = 'Parent d\'Élève';
            userDisplay.role.textContent = 'Parent d\'élève (4ème A)';
            userDisplay.avatar.textContent = 'PA';
        } else if (state.selectedParentStudentId == 3) {
            userDisplay.name.textContent = 'Parent d\'Élève';
            userDisplay.role.textContent = 'Parent d\'élève (6ème A)';
            userDisplay.avatar.textContent = 'PA';
        }
    }

    function setView(view, extraId = null) {
        state.view = view;
        if (extraId) {
            if (view === 'director-student-detail') {
                state.selectedStudentId = extraId;
            }
        }
        
        // Find and highlight matching nav item
        const navItem = document.querySelector(`.nav-item[data-view="${view}"]`);
        if (navItem) {
            setActiveNavItem(navItem);
        }

        updateMobileActiveTab(view);
        
        render();
    }

    function setActiveNavItem(element) {
        navItems.forEach(item => item.classList.remove('active'));
        element.classList.add('active');
    }

    // Main Renderer Router
    async function render() {
        // Toggle full-width layout for public landing page vs internal dashboards
        const sidebarEl = document.querySelector('.sidebar');
        const headerEl = document.querySelector('.app-header');
        const mainLayoutEl = document.querySelector('.main-layout');
        const mobileBottomNavEl = document.querySelector('.mobile-bottom-nav');
        const mainContentEl = document.querySelector('.main-content');
        
        const isPublicView = (state.view === 'landing' || state.view === 'login' || state.view === 'register');
        
        if (sidebarEl) sidebarEl.style.display = isPublicView ? 'none' : 'flex';
        if (headerEl) headerEl.style.display = isPublicView ? 'none' : 'flex';
        if (mobileBottomNavEl) mobileBottomNavEl.style.display = isPublicView ? 'none' : 'flex';
        
        if (mainLayoutEl) {
            mainLayoutEl.style.marginLeft = isPublicView ? '0' : 'var(--sidebar-width)';
        }

        if (mainContentEl) {
            mainContentEl.style.padding = isPublicView ? '0' : '24px';
        }

        mainContainer.innerHTML = '';
        
        // Update presentation help text depending on specific sub-view
        updateHelpTextForSubView();

        try {
            switch (state.view) {
                // Director Views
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
                case 'director-ai':
                    await renderDetailedAiAlerts(mainContainer);
                    break;
                case 'director-pricing':
                    await renderPricingRoadmap(mainContainer);
                    break;
                
                // Comptable Views
                case 'comptable-portal':
                    await renderComptablePortal(mainContainer);
                    break;
                
                // Teacher Views
                case 'teacher-qrcode':
                    await renderTeacherQrCode(mainContainer, () => setView('teacher-attendance'));
                    break;
                case 'teacher-attendance':
                    await renderTeacherAttendance(mainContainer);
                    break;
                case 'teacher-grades':
                    await renderTeacherGrades(mainContainer);
                    break;
                
                // Parent Views
                case 'parent-dashboard':
                    await renderParentDashboard(mainContainer);
                    break;
                case 'parent-payment':
                    await renderParentPayment(mainContainer, () => setView('parent-dashboard'));
                    break;
                case 'parent-notifications':
                    await renderParentNotifications(mainContainer);
                    break;
                    
                // Student Views
                case 'student-portal':
                    await renderStudentPortal(mainContainer);
                    break;
                case 'bulletin-generator':
                    await renderBulletinGenerator(mainContainer);
                    break;
                case 'super-admin-portal':
                    await renderSuperAdminPortal(mainContainer);
                    break;

                // Auth, Onboarding & Landing Views
                case 'landing':
                    renderLandingPortal(mainContainer, 
                        () => { localStorage.setItem('educsn_is_demo', 'false'); setView('login'); }, 
                        (plan) => { localStorage.setItem('educsn_is_demo', 'false'); setView('register'); },
                        () => {
                            localStorage.setItem('educsn_is_demo', 'true');
                            setRole('director');
                            setView('director-dashboard');
                        }
                    );
                    break;
                case 'register':
                    renderOnboardingPortal(mainContainer, (authData) => handleAuthSuccess(authData));
                    break;
                case 'login':
                    renderLoginPortal(mainContainer, (authData) => handleAuthSuccess(authData));
                    break;
                    
                default:
                    setView('landing');
            }
        } catch (err) {
            console.error(err);
            mainContainer.innerHTML = `<div class="card-bg" style="padding:40px; border-radius:18px; border:1px solid var(--border-color); text-align:center;">
                <h3 style="color:var(--danger-color); margin-bottom:12px;">Erreur de connexion</h3>
                <p style="color:var(--text-secondary);">Le serveur API FastAPI n'est pas accessible. Lancez ./start.sh ou vérifiez que l'API tourne sur http://localhost:8000</p>
                <button class="table-action-btn" style="margin-top:20px;" onclick="window.location.reload()">Réessayer</button>
            </div>`;
        }
    }

    function updateHelpTextForSubView() {
        if (state.role === 'director') {
            if (state.view === 'director-dashboard') {
                helpCard.text.textContent = 'Directeur : Suivez en temps réel les statistiques globales de votre établissement (effectifs, moyenne générale, assiduité et recouvrement financier).';
            } else if (state.view === 'director-students') {
                helpCard.text.textContent = 'Directeur : Liste complète des classes et élèves. Cliquez sur "Profil" pour voir le bulletin scolaire numérique détaillé de l\'enfant.';
            } else if (state.view === 'director-ai') {
                helpCard.text.textContent = 'Directeur (IA) : Algorithme prédictif qui combine notes faibles et absences répétées. Cliquez sur "Alerter le parent" pour simuler l\'envoi immédiat d\'un SMS urgent.';
            }
        } else if (state.role === 'comptable') {
            helpCard.text.textContent = 'Comptable (Caisse) : Enregistrez manuellement les encaissements en espèces (Cash) et suivez en direct le montant restant à recouvrer.';
        } else if (state.role === 'teacher') {
            if (state.view === 'teacher-qrcode') {
                helpCard.text.textContent = 'Enseignant : Simulez le scan du QR Code de la classe (3ème A) pour déverrouiller la feuille d\'appel numérique.';
            } else if (state.view === 'teacher-attendance') {
                helpCard.text.textContent = 'Enseignant (Présences) : Faites l\'appel. Marquez un élève absent (ex: Moussa Diop) pour lui créer une absence et déclencher une alerte parent.';
            } else if (state.view === 'teacher-grades') {
                helpCard.text.textContent = 'Enseignant (Notes) : Saisissez les notes sur 20. Valider une mauvaise note actualise automatiquement le score de risque de décrochage de l\'élève.';
            }
        } else if (state.role === 'parent') {
            if (state.view === 'parent-dashboard') {
                helpCard.text.textContent = 'Parent : Suivez le parcours scolaire. Vous pouvez consulter les notes de votre enfant et imprimer son bulletin de notes officiel.';
            } else if (state.view === 'parent-payment') {
                helpCard.text.textContent = 'Parent (Paiement) : Réglez les frais de scolarité mensuels (45 000 FCFA). Sélectionnez Wave ou Orange Money, entrez votre numéro et simulez la transaction.';
            } else if (state.view === 'parent-notifications') {
                helpCard.text.textContent = 'Parent (Inbox) : Examinez les SMS simulés reçus lors des absences de votre enfant, des notes obtenues ou des rappels de paiement.';
            }
        } else if (state.role === 'student') {
            helpCard.text.textContent = 'Élève : Accédez en direct à votre emploi du temps et aux devoirs à réaliser pour vos prochains cours.';
        }
    }

    // Helper to update alerts badges in the sidebar
    async function updateGlobalBadges() {
        try {
            // 1. Update AI Alert Count Badge for Director
            const summary = await fetchSummary();
            const aiBadge = document.getElementById('ai-alert-badge');
            
            // Calculate how many students are high risk (risk_score >= 70)
            const res = await fetch(`${API_BASE_URL}/ai/dropout-risk`);
            if (res.ok) {
                const risks = await res.json();
                const highRisks = risks.filter(r => r.risk_score >= 70).length;
                if (highRisks > 0 && state.role === 'director') {
                    aiBadge.textContent = highRisks;
                    aiBadge.style.display = 'inline-block';
                } else {
                    aiBadge.style.display = 'none';
                }
            }
        } catch (e) {
            console.error("Badge update error:", e);
        }
        
        // 2. Update SMS Notifications count for Parent
        if (state.role === 'parent') {
            await updateParentSmsBadge();
        }
    }

    // Event Listeners for Role Selector
    roleButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const role = btn.dataset.role;
            setRole(role);
        });
    });

    // Event Listeners for Sidebar Nav Items
    navItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            const targetView = item.dataset.view;
            setView(targetView);
        });
    });

    // Mobile Bottom Nav Items
    const mobileNavItems = document.querySelectorAll('.mobile-nav-item');

    function updateMobileActiveTab(viewName) {
        mobileNavItems.forEach(item => {
            if (item.dataset.view === viewName) {
                item.classList.add('active');
            } else {
                item.classList.remove('active');
            }
        });
    }

    mobileNavItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            const targetView = item.dataset.view;
            if (targetView) {
                setView(targetView);
                updateMobileActiveTab(targetView);
            }
        });
    });

    // Event Listener for Parent Child Selector Dropdown
    if (childSelectDropdown) {
        childSelectDropdown.addEventListener('change', (e) => {
            state.selectedParentStudentId = parseInt(e.target.value);
            updateParentHeaderInfo();
            render();
            updateParentSmsBadge();
        });
    }

    // Theme Toggle Logic (Light Mode vs Midnight Dark Mode)
    if (themeToggleBtn) {
        themeToggleBtn.addEventListener('click', () => {
            const body = document.body;
            const themeIcon = document.getElementById('theme-icon');
            
            if (state.theme === 'light') {
                body.classList.add('dark-theme');
                if (themeIcon) themeIcon.textContent = '🌙';
                state.theme = 'dark';
                if (window.showToast) window.showToast("Mode Sombre activé 🌙");
            } else {
                body.classList.remove('dark-theme');
                if (themeIcon) themeIcon.textContent = '☀️';
                state.theme = 'light';
                if (window.showToast) window.showToast("Mode Clair activé ☀️");
            }
        });
    }

    // Demo Seeding / Reset Database
    if (syncBtn) {
        syncBtn.addEventListener('click', async () => {
            syncOverlay.style.display = 'flex';
            try {
                const res = await triggerSync();
                showToast(res.message || "Base de données EDUCSN réinitialisée !");
                state.isClassQrScanned = false; // Reset scan state
                
                // Keep same role but reload current view
                setRole(state.role);
            } catch (err) {
                console.error(err);
                alert("Erreur lors de la réinitialisation de la base.");
            } finally {
                syncOverlay.style.display = 'none';
            }
        });
    }

    // Helper for beautiful toast alerts
    window.showToast = function(message) {
        const toast = document.createElement('div');
        toast.className = 'toast-alert';
        toast.innerHTML = `<span><i class="fa-solid fa-bell"></i></span> <div>${message}</div>`;
        document.body.appendChild(toast);
        
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translateY(20px)';
            setTimeout(() => toast.remove(), 400);
        }, 3000);
    };

    const headerRegisterBtn = document.getElementById('header-register-btn');
    const headerLoginBtn = document.getElementById('header-login-btn');
    const headerLogoutBtn = document.getElementById('header-logout-btn');
    const schoolLogoImg = document.getElementById('school-logo-img');
    const schoolNameEl = document.getElementById('school-name-text');

    function updateHeaderSchoolInfo() {
        if (state.school && state.school.name && !state.school.name.toLowerCase().includes("sacr") && !state.school.name.toLowerCase().includes("coeur")) {
            if (schoolNameEl) schoolNameEl.textContent = state.school.name;
            if (schoolLogoImg && state.school.logo_url) {
                schoolLogoImg.src = state.school.logo_url;
                schoolLogoImg.style.display = 'inline-block';
            } else if (schoolLogoImg) {
                schoolLogoImg.src = "";
                schoolLogoImg.style.display = 'none';
            }
        } else {
            state.school = null;
            localStorage.removeItem('educsn_school');
            if (schoolNameEl) schoolNameEl.textContent = "Mon Établissement";
            if (schoolLogoImg) {
                schoolLogoImg.src = "";
                schoolLogoImg.style.display = 'none';
            }
        }

        if (state.user) {
            if (userDisplay.name) userDisplay.name.textContent = state.user.full_name;
            if (userDisplay.role) userDisplay.role.textContent = state.user.role.toUpperCase();
            if (userDisplay.avatar) userDisplay.avatar.textContent = state.user.full_name.charAt(0).toUpperCase();
            if (headerLogoutBtn) headerLogoutBtn.style.display = 'inline-block';
            if (headerLoginBtn) headerLoginBtn.style.display = 'none';
        } else {
            if (headerLogoutBtn) headerLogoutBtn.style.display = 'none';
            if (headerLoginBtn) headerLoginBtn.style.display = 'inline-block';
        }
    }

    function handleAuthSuccess(authData) {
        state.token = authData.access_token;
        state.user = authData.user;
        state.school = authData.school;

        localStorage.setItem('educsn_token', authData.access_token);
        localStorage.setItem('educsn_user', JSON.stringify(authData.user));
        localStorage.setItem('educsn_school', JSON.stringify(authData.school));

        updateHeaderSchoolInfo();
        setRole(authData.user.role || 'director');
    }

    window.navigateToLogin = () => {
        state.view = 'login';
        render();
    };

    window.navigateToRegister = () => {
        state.view = 'register';
        render();
    };

    const goToLandingBtn = document.getElementById('go-to-landing-btn');
    const logoContainerEl = document.querySelector('.logo-container');

    if (goToLandingBtn) {
        goToLandingBtn.addEventListener('click', () => {
            state.view = 'landing';
            render();
        });
    }

    if (logoContainerEl) {
        logoContainerEl.style.cursor = 'pointer';
        logoContainerEl.addEventListener('click', () => {
            state.view = 'landing';
            render();
        });
    }

    if (headerRegisterBtn) {
        headerRegisterBtn.addEventListener('click', () => {
            window.navigateToRegister();
        });
    }

    if (headerLoginBtn) {
        headerLoginBtn.addEventListener('click', () => {
            window.navigateToLogin();
        });
    }

    if (headerLogoutBtn) {
        headerLogoutBtn.addEventListener('click', () => {
            state.token = null;
            state.user = null;
            state.school = null;
            localStorage.removeItem('educsn_token');
            localStorage.removeItem('educsn_user');
            localStorage.removeItem('educsn_school');
            showToast("Vous avez été déconnecté.");
            updateHeaderSchoolInfo();
            window.navigateToLogin();
        });
    }

    // Initialize application: Start on Public Landing Page by default
    updateHeaderSchoolInfo();
    state.view = 'landing';
    render();
    
    // Periodically update badges in the background
    setInterval(updateGlobalBadges, 8000);
});

