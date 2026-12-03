import { fetchPlans } from '../api.js';

const landingPrice = (n) => `${Number(n).toLocaleString('fr-FR')} FCFA`;

function landingPlanCard(p) {
    const featured = !!p.recommended;
    return `
        <article class="lp-plan${featured ? ' lp-plan--featured' : ''}">
            ${featured ? '<span class="lp-plan__badge">Recommandé</span>' : ''}
            <div>
                <h3 class="lp-plan__name">${p.name}</h3>
                <p class="lp-plan__price">${landingPrice(p.monthly_price)} <span>/mois</span></p>
                <ul class="lp-plan__features">${p.features.map(f => `<li>${f}</li>`).join('')}</ul>
            </div>
            <button class="pricing-plan-btn lp-btn ${featured ? 'lp-btn--primary' : 'lp-btn--outline'}" data-plan="${p.code}">
                ${p.monthly_price ? `Essayer ${p.name} gratuitement` : 'Démarrer gratuitement'}
            </button>
        </article>`;
}

const FEATURES = [
    { icon: 'fa-user-graduate', title: 'Élèves & inscriptions', text: 'Dossiers des élèves, import depuis Excel, matricule unique et fiche complète par élève.' },
    { id: 'senegal-bulletin', tag: 'Modèle sénégalais', icon: 'fa-scroll', title: 'Bulletin scolaire sénégalais', text: 'Bulletins IA/IEF, coefficients, devoirs et compositions, rang et appréciation du conseil, prêts à imprimer en A4.' },
    { id: 'suivi-decrochage', tag: 'Suivi des élèves', icon: 'fa-chart-line', title: 'Risque de décrochage', text: 'Un score sur 100 (absences, résultats, frais échus, discipline) signale les élèves à suivre ; la direction prévient la famille en un clic.' },
    { icon: 'fa-whatsapp', brand: true, title: 'Messages aux familles', text: "Absences, paiements et bulletins partent par SMS ; un message WhatsApp pour le parent se prépare en un clic." },
    { icon: 'fa-mobile-screen-button', title: 'Wave & Orange Money', text: "Les parents règlent la scolarité depuis leur téléphone, et l'école suit chaque paiement et chaque reçu." },
    { icon: 'fa-wifi', title: "L'appel même sans réseau", text: "L'enseignant fait l'appel hors connexion ; la feuille part toute seule dès que le réseau revient." },
];

const ROLES = [
    { icon: 'fa-landmark', title: 'Direction', text: 'Tableaux de bord, finances, suivi du décrochage et publication des bulletins.' },
    { icon: 'fa-cash-register', title: 'Comptabilité', text: 'Caisse, reçus numérotés en PDF et suivi des impayés.' },
    { icon: 'fa-chalkboard-user', title: 'Enseignants', text: 'Appel, saisie des devoirs et compositions, cahier de textes.' },
    { icon: 'fa-people-roof', title: 'Parents', text: 'Notes, absences, bulletins et paiement de la scolarité.' },
];

const featureCard = (f) => `
    <article class="lp-feature${f.tag ? ' lp-feature--highlight' : ''}"${f.id ? ` id="${f.id}"` : ''}>
        ${f.tag ? `<span class="lp-feature__tag">${f.tag}</span>` : ''}
        <span class="lp-feature__icon" aria-hidden="true"><i class="${f.brand ? 'fa-brands' : 'fa-solid'} ${f.icon}"></i></span>
        <h3>${f.title}</h3>
        <p>${f.text}</p>
    </article>`;

const roleCard = (r) => `
    <article class="lp-role">
        <span class="lp-role__icon" aria-hidden="true"><i class="fa-solid ${r.icon}"></i></span>
        <h3>${r.title}</h3>
        <p>${r.text}</p>
    </article>`;

export function renderLandingPortal(container, onNavigateLogin, onNavigateRegister) {
    container.innerHTML = `
        <div class="landing-page-wrapper lp">
            <header class="lp-nav">
                <div class="lp-nav__inner">
                    <button type="button" class="lp-brand" id="brand-logo-btn" aria-label="EducSN, accueil">
                        <span class="brand-mark" aria-hidden="true"><i class="fa-solid fa-graduation-cap"></i></span>
                        <span class="brand-word">Educ<span>SN</span></span>
                    </button>
                    <nav class="lp-nav__links" aria-label="Sections de la page">
                        <a href="#fonctionnalites">Fonctionnalités</a>
                        <a href="#suivi-decrochage">Suivi des élèves</a>
                        <a href="#senegal-bulletin">Bulletin</a>
                        <a href="#tarifs">Tarifs</a>
                    </nav>
                    <div class="lp-nav__actions">
                        <button id="landing-login-btn" class="lp-btn lp-btn--ghost">Se connecter</button>
                        <button id="landing-register-btn" class="lp-btn lp-btn--primary">Inscrire mon école</button>
                    </div>
                </div>
            </header>

            <section class="lp-hero">
                <picture>
                    <source srcset="assets/illustrations/ecole-senegal.webp" type="image/webp">
                    <img class="lp-hero__img" src="assets/illustrations/ecole-senegal.jpg" width="1280" height="715"
                         alt="Devant le portail d'une école primaire publique au Sénégal, deux élèves, cartable au dos, marchent vers l'école" fetchpriority="high">
                </picture>
                <div class="lp-hero__veil" aria-hidden="true"></div>
                <div class="lp-hero__content">
                    <p class="lp-eyebrow"><span class="flag-dots" aria-hidden="true"></span> Gestion scolaire pour le Sénégal</p>
                    <h1 class="lp-hero__title"><span class="lp-hero__brand">EDUCSN</span> Toute la vie de l'école, <em>un clic à la fois</em></h1>
                    <p class="lp-hero__lead">Élèves, appel, notes, bulletins officiels, scolarité par Wave et Orange Money, messages aux familles : une seule plateforme, simple et sécurisée, qui marche sur ordinateur comme sur téléphone.</p>
                    <div class="lp-hero__actions">
                        <button id="hero-register-btn" class="lp-btn lp-btn--primary lp-btn--lg">
                            <i class="fa-solid fa-school" aria-hidden="true"></i> Inscrire mon école — essai gratuit
                        </button>
                        <button id="hero-login-btn" class="lp-btn lp-btn--light lp-btn--lg">J'ai déjà un compte</button>
                    </div>
                    <ul class="lp-trust" aria-label="Moyens de paiement et de contact">
                        <li><img src="assets/wave_logo.png" alt="" width="18" height="18"> Wave</li>
                        <li><img src="assets/orange_money.png" alt="" width="18" height="16"> Orange Money</li>
                        <li><i class="fa-brands fa-whatsapp" aria-hidden="true"></i> WhatsApp &amp; SMS</li>
                    </ul>
                </div>
            </section>

            <div class="tricolor-band" aria-hidden="true"></div>

            <section class="lp-promises" aria-label="Nos engagements">
                <div class="lp-promise"><i class="fa-solid fa-flag" aria-hidden="true"></i><div><strong>Pensé pour le Sénégal</strong><span>Bulletins IA/IEF, FCFA, Mobile Money, français.</span></div></div>
                <div class="lp-promise"><i class="fa-solid fa-mobile-screen" aria-hidden="true"></i><div><strong>Fait pour le téléphone</strong><span>Installable, utilisable même avec un réseau faible.</span></div></div>
                <div class="lp-promise"><i class="fa-solid fa-shield-halved" aria-hidden="true"></i><div><strong>Données protégées</strong><span>Chaque école ne voit que ses propres données.</span></div></div>
            </section>

            <section id="fonctionnalites" class="lp-section">
                <div class="lp-section__head">
                    <p class="lp-kicker">Une solution complète</p>
                    <h2>Tout gérer depuis un seul espace</h2>
                    <p>Pensé pour les réalités des écoles sénégalaises, du portail jusqu'au conseil de classe.</p>
                </div>
                <div class="lp-grid lp-grid--features">${FEATURES.map(featureCard).join('')}</div>
            </section>

            <section class="lp-section lp-section--tinted">
                <div class="lp-section__head">
                    <p class="lp-kicker">Chacun son espace</p>
                    <h2>Une plateforme pour chaque acteur de l'école</h2>
                    <p>Un accès sécurisé et adapté au rôle de chacun.</p>
                </div>
                <div class="lp-grid lp-grid--roles">${ROLES.map(roleCard).join('')}</div>
            </section>

            <section id="tarifs" class="lp-section">
                <div class="lp-section__head">
                    <p class="lp-kicker">Forfaits transparents</p>
                    <h2>Des tarifs adaptés à chaque établissement</h2>
                </div>
                <!-- Filled from GET /api/plans (single source of truth for prices) -->
                <div id="landing-plans" class="lp-grid lp-grid--plans"></div>
                <p id="landing-trial-note" class="lp-note"></p>
            </section>

            <section class="lp-cta">
                <div class="lp-cta__inner">
                    <h2>Prêt à faire entrer votre école dans le numérique ?</h2>
                    <p>Inscrivez votre établissement en 3 étapes et invitez votre équipe dès aujourd'hui.</p>
                    <button id="cta-bottom-register-btn" class="lp-btn lp-btn--sun lp-btn--lg">
                        <i class="fa-solid fa-school" aria-hidden="true"></i> Inscrire mon école maintenant
                    </button>
                </div>
            </section>

            <footer class="lp-footer">
                <div class="lp-footer__inner">
                    <div><strong>EducSN</strong> — Toute la vie de l'école, un clic à la fois.</div>
                    <div>© ${new Date().getFullYear()} EducSN Sénégal · <a href="#/confidentialite" class="landing-footer-link">Confidentialité</a></div>
                </div>
            </footer>
        </div>
    `;

    document.getElementById('landing-login-btn')?.addEventListener('click', onNavigateLogin);
    document.getElementById('hero-login-btn')?.addEventListener('click', onNavigateLogin);
    document.getElementById('landing-register-btn')?.addEventListener('click', onNavigateRegister);
    document.getElementById('hero-register-btn')?.addEventListener('click', onNavigateRegister);
    document.getElementById('cta-bottom-register-btn')?.addEventListener('click', onNavigateRegister);
    document.getElementById('brand-logo-btn')?.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));

    fetchPlans().then(cat => {
        const grid = container.querySelector('#landing-plans');
        if (!grid) return;
        grid.innerHTML = cat.plans.filter(p => p.public).map(landingPlanCard).join('');
        const note = container.querySelector('#landing-trial-note');
        if (note) note.textContent = `Forfaits payants : ${cat.trial_days} jours d'essai gratuit, sans engagement. Plus de 1 000 élèves : forfait Entreprise sur devis.`;
        grid.querySelectorAll('.pricing-plan-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                if (onNavigateRegister) onNavigateRegister(btn.dataset.plan);
            });
        });
    }).catch(() => { /* pricing unavailable: the rest of the page still works */ });
}
