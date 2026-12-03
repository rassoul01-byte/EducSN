import { API_BASE_URL, apiFetch, activateAccount } from '../api.js';
import { notifyError } from '../ui_states.js';

function header(icon, title, subtitle) {
    return `
        <div class="auth-card__head">
            <span class="auth-card__icon" aria-hidden="true"><i class="fa-solid ${icon}"></i></span>
            <h1 class="auth-card__title">${title}</h1>
            <p class="auth-card__subtitle">${subtitle}</p>
        </div>`;
}

function field(id, label, icon, type, placeholder, extra = '') {
    return `
        <div class="auth-field">
            <label for="${id}" class="auth-field__label">${label}</label>
            <div class="auth-field__control">
                <input type="${type}" id="${id}" class="phone-text-field auth-field__input" placeholder="${placeholder}" required ${extra}>
                <i class="fa-solid ${icon} auth-field__icon" aria-hidden="true"></i>
            </div>
        </div>`;
}

function link(id, text) {
    return `<a href="#" id="${id}" class="u-accent u-fw-semibold u-no-underline">${text}</a>`;
}

export function renderLoginPortal(container, onLoginSuccess) {
    container.innerHTML = `
        <div class="auth-card">
            ${header('fa-right-to-bracket', 'Connexion à EducSN', "Accédez à l'espace de votre établissement")}
            <form id="login-form" class="auth-form">
                ${field('login-email', 'Email ou téléphone', 'fa-user', 'text', 'ex : directeur@ecole.sn ou 77 123 45 67', 'autocomplete="username"')}
                ${field('login-password', 'Mot de passe', 'fa-lock', 'password', '••••••••', 'autocomplete="current-password"')}
                <div id="login-otp-row" class="auth-otp" hidden>
                    <label for="login-otp" class="auth-field__label">Code de vérification</label>
                    <p class="auth-otp__help">Ouvrez votre application d'authentification et saisissez le code à 6 chiffres.</p>
                    <input type="text" id="login-otp" class="phone-text-field auth-otp__input" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code" placeholder="123456">
                </div>
                <button type="submit" id="login-submit-btn" class="save-section-btn auth-submit">
                    <i class="fa-solid fa-right-to-bracket"></i> Se connecter
                </button>
            </form>

            <div class="auth-note">
                Votre établissement vous a remis un code ? ${link('goto-activate-btn', 'Activer mon compte')}<br>
                <span class="u-fs-sm">Mot de passe oublié : demandez un nouveau code à la direction.</span>
            </div>

            <div class="auth-links">
                <span>Pas encore d'espace pour votre école ? ${link('goto-register-btn', 'Inscrire votre établissement')}</span>
                <a href="#/confidentialite" class="u-accent u-no-underline u-fs-sm">Politique de confidentialité</a>
            </div>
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
        const otpRow = document.getElementById('login-otp-row');
        const otpInput = document.getElementById('login-otp');
        const otp = otpRow.hidden ? undefined : otpInput.value.trim();
        const submitBtn = document.getElementById('login-submit-btn');

        submitBtn.disabled = true;
        submitBtn.innerHTML = "<i class='fa-solid fa-spinner fa-spin'></i> Connexion...";

        try {
            const res = await apiFetch(`${API_BASE_URL}/v1/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(otp ? { email, password, otp } : { email, password })
            });

            if (res.ok) {
                const data = await res.json();
                window.showToast?.(`Bienvenue ${data.user.full_name} (${data.school ? data.school.name : 'EducSN'}) !`);
                onLoginSuccess?.(data);
            } else {
                const err = await res.json();
                // Console account: the password was right, the authenticator code is asked next
                if (res.status === 401 && res.headers.get('X-Second-Factor') === 'required') {
                    const firstAsk = otpRow.hidden;
                    otpRow.hidden = false;
                    otpInput.required = true;
                    otpInput.value = '';
                    otpInput.focus();
                    if (firstAsk) return;
                }
                notifyError(typeof err.detail === 'string' ? err.detail : "Identifiant ou mot de passe incorrect.");
            }
        } catch (err) {
            console.error(err);
            notifyError(err, "Connexion impossible pour le moment.");
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = "<i class='fa-solid fa-right-to-bracket'></i> Se connecter";
        }
    });
}

/** First activation (or forgotten password) with the one-time code given by the school. */
export function renderActivatePortal(container, onActivated) {
    container.innerHTML = `
        <div class="auth-card">
            ${header('fa-key', 'Activer mon compte', "Saisissez le code remis par votre établissement puis choisissez votre mot de passe")}
            <p class="auth-card__legal">En activant votre compte, vous accédez aux données de votre établissement. Voir la <a href="#/confidentialite" target="_blank" rel="noopener" class="u-accent">politique de confidentialité</a>.</p>
            <form id="activate-form" class="auth-form">
                ${field('activate-identifier', 'Email ou téléphone', 'fa-user', 'text', 'ex : 77 123 45 67', 'autocomplete="username"')}
                ${field('activate-code', "Code d'activation", 'fa-hashtag', 'text', 'ex : AB3D-7KQP', 'autocomplete="one-time-code" autocapitalize="characters"')}
                ${field('activate-password', 'Nouveau mot de passe', 'fa-lock', 'password', '8 caractères minimum, lettres et chiffres', 'minlength="8" autocomplete="new-password"')}
                ${field('activate-password2', 'Confirmer le mot de passe', 'fa-lock', 'password', 'Retapez le mot de passe', 'minlength="8" autocomplete="new-password"')}
                <button type="submit" id="activate-submit-btn" class="save-section-btn auth-submit">
                    <i class="fa-solid fa-check"></i> Activer et me connecter
                </button>
            </form>
            <div class="auth-links">
                <span>Déjà activé ? ${link('goto-login-btn', 'Se connecter')}</span>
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
