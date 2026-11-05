import { API_BASE_URL, apiFetch, activateAccount } from '../api.js';
import { notifyError } from '../ui_states.js';

const CARD_STYLE = "max-width:440px; margin: 40px auto; background-color: var(--card-bg); border: 1px solid var(--border-color); border-radius: 20px; padding: 36px; box-shadow: var(--shadow-sm);";
const LABEL_STYLE = "display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;";
const ICON_STYLE = "position:absolute; left:14px; top:12px; color:var(--text-secondary); font-size:14px;";

function header(icon, title, subtitle) {
    return `
        <div class="u-text-center u-mb-28">
            <div style="display:inline-flex; align-items:center; justify-content:center; width:60px; height:60px; background-color:rgba(0,180,216,0.1); border-radius:50%; color:var(--accent-color); font-size:26px; margin-bottom:12px;">
                <i class="fa-solid ${icon}"></i>
            </div>
            <h1 style="font-size:24px; font-weight:700; color:var(--text-primary); margin-bottom:6px;">${title}</h1>
            <p class="u-muted u-fs-md">${subtitle}</p>
        </div>`;
}

function field(id, label, icon, type, placeholder, extra = '') {
    return `
        <div>
            <label for="${id}" style="${LABEL_STYLE}">${label}</label>
            <div style="position:relative;">
                <input type="${type}" id="${id}" class="phone-text-field" placeholder="${placeholder}" required ${extra} style="width:100%; padding-left:38px;">
                <i class="fa-solid ${icon}" style="${ICON_STYLE}" aria-hidden="true"></i>
            </div>
        </div>`;
}

function link(id, text) {
    return `<a href="#" id="${id}" class="u-accent u-fw-semibold u-no-underline">${text}</a>`;
}

export function renderLoginPortal(container, onLoginSuccess) {
    container.innerHTML = `
        <div style="${CARD_STYLE}">
            ${header('fa-right-to-bracket', 'Connexion Plateforme EducSN', "Accédez à l'espace dédié de votre établissement")}
            <form id="login-form" style="display:flex; flex-direction:column; gap:18px;">
                ${field('login-email', 'EMAIL OU TÉLÉPHONE', 'fa-user', 'text', 'ex : directeur@ecole.sn ou 77 123 45 67', 'autocomplete="username"')}
                ${field('login-password', 'MOT DE PASSE', 'fa-lock', 'password', '••••••••', 'autocomplete="current-password"')}
                <button type="submit" id="login-submit-btn" class="save-section-btn" style="width:100%; height:46px; font-size:15px; margin-top:8px;">
                    <i class="fa-solid fa-right-to-bracket"></i> Se Connecter
                </button>
            </form>

            <div style="margin-top:20px; padding:14px; border-radius:12px; background-color:rgba(0,180,216,0.06); font-size:13px; color:var(--text-secondary); text-align:center;">
                Votre établissement vous a remis un code ? ${link('goto-activate-btn', 'Activer mon compte')}<br>
                <span class="u-fs-sm">Mot de passe oublié : demandez un nouveau code à la direction.</span>
            </div>

            <div class="u-text-center u-mt-16 u-fs-md u-muted">
                Pas encore d'espace pour votre école ? ${link('goto-register-btn', 'Inscrire votre établissement')}
            </div>
            <div class="u-text-center u-mt-8 u-fs-sm"><a href="#/confidentialite" class="u-accent u-no-underline">Politique de confidentialité</a></div>
        </div>
    `;

    document.getElementById('goto-register-btn').addEventListener('click', (e) => {
        e.preventDefault();
        window.navigateToRegister?.();
    });
    document.getElementById('goto-activate-btn').addEventListener('click', (e) => {
        e.preventDefault();
        window.navigateToActivate?.();
    });

    const form = document.getElementById('login-form');
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const email = document.getElementById('login-email').value.trim();
        const password = document.getElementById('login-password').value;
        const submitBtn = document.getElementById('login-submit-btn');

        submitBtn.disabled = true;
        submitBtn.innerHTML = "<i class='fa-solid fa-spinner fa-spin'></i> Connexion...";

        try {
            const res = await apiFetch(`${API_BASE_URL}/v1/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email, password })
            });

            if (res.ok) {
                const data = await res.json();
                window.showToast?.(`Bienvenue ${data.user.full_name} (${data.school ? data.school.name : 'EducSN'}) !`);
                onLoginSuccess?.(data);
            } else {
                const err = await res.json();
                notifyError(typeof err.detail === 'string' ? err.detail : "Identifiant ou mot de passe incorrect.");
            }
        } catch (err) {
            console.error(err);
            notifyError(err, "Connexion impossible pour le moment.");
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = "<i class='fa-solid fa-right-to-bracket'></i> Se Connecter";
        }
    });
}

/** First activation (or forgotten password) with the one-time code given by the school. */
export function renderActivatePortal(container, onActivated) {
    container.innerHTML = `
        <div style="${CARD_STYLE}">
            ${header('fa-key', 'Activer mon compte', "Saisissez le code remis par votre établissement puis choisissez votre mot de passe")}
            <p class="u-fs-sm u-muted u-mb-16">En activant votre compte, vous accédez aux données de votre établissement. Voir la <a href="#/confidentialite" target="_blank" rel="noopener" class="u-accent">politique de confidentialité</a>.</p>
            <form id="activate-form" style="display:flex; flex-direction:column; gap:18px;">
                ${field('activate-identifier', 'EMAIL OU TÉLÉPHONE', 'fa-user', 'text', 'ex : 77 123 45 67', 'autocomplete="username"')}
                ${field('activate-code', "CODE D'ACTIVATION", 'fa-hashtag', 'text', 'ex : AB3D-7KQP', 'autocomplete="one-time-code" autocapitalize="characters"')}
                ${field('activate-password', 'NOUVEAU MOT DE PASSE', 'fa-lock', 'password', '8 caractères minimum, lettres et chiffres', 'minlength="8" autocomplete="new-password"')}
                ${field('activate-password2', 'CONFIRMER LE MOT DE PASSE', 'fa-lock', 'password', 'Retapez le mot de passe', 'minlength="8" autocomplete="new-password"')}
                <button type="submit" id="activate-submit-btn" class="save-section-btn" style="width:100%; height:46px; font-size:15px; margin-top:8px;">
                    <i class="fa-solid fa-check"></i> Activer et me connecter
                </button>
            </form>
            <div class="u-text-center u-mt-20 u-fs-md u-muted">
                Déjà activé ? ${link('goto-login-btn', 'Se connecter')}
            </div>
        </div>
    `;

    document.getElementById('goto-login-btn').addEventListener('click', (e) => {
        e.preventDefault();
        window.navigateToLogin?.();
    });

    document.getElementById('activate-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const password = document.getElementById('activate-password').value;
        if (password !== document.getElementById('activate-password2').value) {
            notifyError('Les deux mots de passe ne correspondent pas.');
            return;
        }
        const btn = document.getElementById('activate-submit-btn');
        btn.disabled = true;
        try {
            const data = await activateAccount({
                identifier: document.getElementById('activate-identifier').value.trim(),
                code: document.getElementById('activate-code').value.trim(),
                password
            });
            window.showToast?.(`Compte activé. Bienvenue ${data.user.full_name} !`);
            onActivated?.(data);
        } catch (err) {
            notifyError(err);
            btn.disabled = false;
        }
    });
}
