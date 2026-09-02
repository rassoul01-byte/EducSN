import { API_BASE_URL } from '../api.js';

export function renderLoginPortal(container, onLoginSuccess) {
    container.innerHTML = `
        <div style="max-width:440px; margin: 40px auto; background-color: var(--card-bg); border: 1px solid var(--border-color); border-radius: 20px; padding: 36px; box-shadow: var(--shadow-sm);">
            <div style="text-align:center; margin-bottom: 28px;">
                <div style="display:inline-flex; align-items:center; justify-content:center; width:60px; height:60px; background-color:rgba(0,180,216,0.1); border-radius:50%; color:var(--accent-color); font-size:26px; margin-bottom:12px;">
                    <i class="fa-solid fa-right-to-bracket"></i>
                </div>
                <h1 style="font-size:24px; font-weight:700; color:var(--text-primary); margin-bottom:6px;">Connexion Plateforme EducSN</h1>
                <p style="color:var(--text-secondary); font-size:13px;">Accédez à l'espace dédié de votre établissement</p>
            </div>

            <form id="login-form" style="display:flex; flex-direction:column; gap:18px;">
                <div>
                    <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">ADRESSE EMAIL</label>
                    <div style="position:relative;">
                        <input type="email" id="login-email" class="phone-text-field" placeholder="ex: directeur@educsn.sn" required style="width:100%; padding-left:38px;">
                        <i class="fa-solid fa-envelope" style="position:absolute; left:14px; top:12px; color:var(--text-secondary); font-size:14px;"></i>
                    </div>
                </div>

                <div>
                    <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">MOT DE PASSE</label>
                    <div style="position:relative;">
                        <input type="password" id="login-password" class="phone-text-field" placeholder="••••••••" required style="width:100%; padding-left:38px;">
                        <i class="fa-solid fa-lock" style="position:absolute; left:14px; top:12px; color:var(--text-secondary); font-size:14px;"></i>
                    </div>
                </div>

                <button type="submit" id="login-submit-btn" class="save-section-btn" style="width:100%; height:46px; font-size:15px; margin-top:8px;">
                    <i class="fa-solid fa-right-to-bracket"></i> Se Connecter
                </button>
            </form>

            <div style="margin-top:24px; padding-top:20px; border-top:1px solid var(--border-color); text-align:center;">
                <p style="font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:12px;">Raccourcis Démo (Mots de passe : <code>password123</code>) :</p>
                <div style="display:flex; flex-wrap:wrap; gap:6px; justify-content:center;">
                    <button class="demo-login-shortcut table-action-btn" data-email="director@educsn.sn" style="font-size:11px; padding:4px 8px;">👨‍💼 Directeur</button>
                    <button class="demo-login-shortcut table-action-btn" data-email="comptable@educsn.sn" style="font-size:11px; padding:4px 8px;">💵 Comptable</button>
                    <button class="demo-login-shortcut table-action-btn" data-email="enseignant@educsn.sn" style="font-size:11px; padding:4px 8px;">👩‍🏫 Enseignant</button>
                    <button class="demo-login-shortcut table-action-btn" data-email="parent@educsn.sn" style="font-size:11px; padding:4px 8px;">👨‍👩‍👧 Parent</button>
                    <button class="demo-login-shortcut table-action-btn" data-email="student@educsn.sn" style="font-size:11px; padding:4px 8px;">🎒 Élève</button>
                </div>
            </div>

            <div style="text-align:center; margin-top:20px; font-size:13px; color:var(--text-secondary);">
                Pas encore d'espace pour votre école ? <a href="#" id="goto-register-btn" style="color:var(--accent-color); font-weight:600; text-decoration:none;">Inscrire votre établissement</a>
            </div>
        </div>
    `;

    // Handle demo login shortcuts
    container.querySelectorAll('.demo-login-shortcut').forEach(btn => {
        btn.addEventListener('click', () => {
            document.getElementById('login-email').value = btn.dataset.email;
            document.getElementById('login-password').value = "password123";
        });
    });

    // Handle goto register
    const gotoRegister = document.getElementById('goto-register-btn');
    if (gotoRegister) {
        gotoRegister.addEventListener('click', (e) => {
            e.preventDefault();
            if (window.navigateToRegister) window.navigateToRegister();
        });
    }

    // Handle login submit
    const form = document.getElementById('login-form');
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const email = document.getElementById('login-email').value;
        const password = document.getElementById('login-password').value;
        const submitBtn = document.getElementById('login-submit-btn');

        submitBtn.disabled = true;
        submitBtn.innerHTML = "<i class='fa-solid fa-spinner fa-spin'></i> Connexion...";

        try {
            const res = await fetch(`${API_BASE_URL}/v1/auth/login`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ email, password })
            });

            if (res.ok) {
                const data = await res.json();
                if (window.showToast) window.showToast(`Bienvenue ${data.user.full_name} (${data.school ? data.school.name : 'EducSN'}) !`);
                if (onLoginSuccess) onLoginSuccess(data);
            } else {
                const err = await res.json();
                alert(err.detail || "Email ou mot de passe incorrect.");
            }
        } catch (err) {
            console.error(err);
            alert("Erreur de connexion au serveur.");
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = "<i class='fa-solid fa-right-to-bracket'></i> Se Connecter";
        }
    });
}
