import { API_BASE_URL, apiFetch, saveTokens, fetchPlans } from '../api.js';
import { PRIVACY_VERSION } from './privacy_portal.js';
import { readLogo } from '../logo.js';
import { notifyError } from '../ui_states.js';

export function renderOnboardingPortal(container, onComplete, initialPlan = null) {
    let currentStep = 1;
    let selectedPlan = initialPlan || 'basic';  // plan clicked on the landing page
    // Plans come from the server catalogue (GET /api/plans)
    let catalogue = null;
    fetchPlans().then(cat => { catalogue = cat; if (currentStep === 3) renderStep(); }).catch(() => {});

    // Temporary step data cache
    const formData = {
        school_name: '',
        phone: '',
        slug: '',
        address: '',
        logo_url: '',
        director_name: '',
        email: '',
        password: '',
        phone_director: ''
    };

    function getPlanPrice(plan) {
        return catalogue?.plans.find(p => p.code === plan)?.monthly_price || 0;
    }

    function planCard(p) {
        const active = selectedPlan === p.code;
        return `
            <div class="plan-card ${active ? 'active' : ''}" data-plan="${p.code}" role="button" tabindex="0" aria-pressed="${active}" style="border: 2px solid ${active ? 'var(--accent-color)' : 'var(--border-color)'}; background-color: var(--bg-primary); border-radius:14px; padding:16px; cursor:pointer; position:relative;">
                ${p.recommended ? '<div style="position:absolute; top:-10px; right:10px; background-color:var(--accent-color); color:var(--on-accent); font-size:9px; font-weight:700; padding:2px 8px; border-radius:10px;">RECOMMANDÉ</div>' : ''}
                <div class="u-fs-md u-fw-bold u-accent u-uppercase">${p.name}</div>
                <div style="font-size:20px; font-weight:800; color:var(--text-primary); margin:6px 0;">${Number(p.monthly_price).toLocaleString('fr-FR')} FCFA <span class="u-fs-xs u-fw-normal">/mois</span></div>
                <ul style="font-size:11px; color:var(--text-secondary); padding-left:14px; line-height:1.6;">${p.features.map(x => `<li>${x}</li>`).join('')}</ul>
            </div>`;
    }

    function renderStep() {
        const planPrice = getPlanPrice(selectedPlan);

        container.innerHTML = `
            <div style="max-width:840px; margin: 20px auto; background-color: var(--card-bg); border: 1px solid var(--border-color); border-radius: 20px; padding: 36px; box-shadow: var(--shadow-sm);">
                <!-- Wizard Stepper Header -->
                <div class="u-text-center u-mb-32">
                    <div style="display:inline-flex; align-items:center; justify-content:center; width:64px; height:64px; background-color:rgba(0,180,216,0.1); border-radius:50%; color:var(--accent-color); font-size:28px; margin-bottom:12px;">
                        <i class="fa-solid fa-school-flag"></i>
                    </div>
                    <h1 style="font-size:26px; font-weight:700; color:var(--text-primary); margin-bottom:8px;">Inscrire votre Établissement sur EducSN</h1>
                    <p style="color:var(--text-secondary); font-size:14px; max-width:540px; margin:0 auto;">
                        Créez votre espace en 3 étapes. Les forfaits payants commencent par un essai gratuit.
                    </p>
                </div>

                <!-- Step Indicators -->
                <div style="display:flex; justify-content:center; align-items:center; gap:12px; margin-bottom: 36px; flex-wrap:wrap;">
                    <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 1 ? '1' : '0.65'};">
                        <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 1 ? 'var(--accent-color)' : 'var(--border-color)'}; color:${currentStep >= 1 ? 'var(--on-accent)' : 'var(--text-secondary)'}; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">1</div>
                        <span class="u-fs-sm u-fw-semibold u-text">Établissement</span>
                    </div>
                    <div style="width:24px; height:2px; background-color:var(--border-color);"></div>
                    <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 2 ? '1' : '0.65'};">
                        <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 2 ? 'var(--accent-color)' : 'var(--border-color)'}; color:${currentStep >= 2 ? 'var(--on-accent)' : 'var(--text-secondary)'}; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">2</div>
                        <span class="u-fs-sm u-fw-semibold u-text">Directeur</span>
                    </div>
                    <div style="width:24px; height:2px; background-color:var(--border-color);"></div>
                    <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 3 ? '1' : '0.65'};">
                        <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 3 ? 'var(--accent-color)' : 'var(--border-color)'}; color:${currentStep >= 3 ? 'var(--on-accent)' : 'var(--text-secondary)'}; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">3</div>
                        <span class="u-fs-sm u-fw-semibold u-text">Forfait</span>
                    </div>
                </div>

                <!-- Form Wizard Content -->
                <form id="onboarding-form">
                    ${currentStep === 1 ? `
                        <!-- Step 1: School Info -->
                        <div class="u-flex u-col u-gap-16">
                            <h3 class="u-fs-lg u-fw-semibold u-accent u-mb-4"><i class="fa-solid fa-building-columns"></i> Informations sur l'Établissement</h3>
                            
                            <div>
                                <label class="form-label u-mb-6">NOM DE L'ÉCOLE *</label>
                                <input type="text" id="reg-school-name" class="u-w-full phone-text-field" value="${formData.school_name}" placeholder="Ex: Groupe Scolaire Excellence Dakar" required>
                            </div>

                            <div style="display:grid; grid-template-columns: 1fr 1fr; gap:16px;">
                                <div>
                                    <label class="form-label u-mb-6">TÉLÉPHONE FIXE / CONTACT *</label>
                                    <input type="text" id="reg-school-phone" class="u-w-full phone-text-field" value="${formData.phone}" placeholder="Ex: 338250000" required>
                                </div>
                                <div>
                                    <label class="form-label u-mb-6">IDENTIFIANT SLUG (OPTIONNEL)</label>
                                    <input type="text" id="reg-school-slug" class="u-w-full phone-text-field" value="${formData.slug}" placeholder="Ex: groupe-excellence">
                                </div>
                            </div>

                            <div>
                                <label class="form-label u-mb-6">ADRESSE PHYSIQUE *</label>
                                <input type="text" id="reg-school-address" class="u-w-full phone-text-field" value="${formData.address}" placeholder="Ex: Avenue Cheikh Anta Diop, Dakar" required>
                            </div>

                            <div>
                                <label class="form-label u-mb-6" for="reg-school-logo">LOGO DE L'ÉCOLE (OPTIONNEL, PNG, JPEG OU WEBP, 100 KO MAX)</label>
                                <input type="file" id="reg-school-logo" accept="image/png,image/jpeg,image/webp" class="u-w-full phone-text-field">
                                ${formData.logo_url ? '<p class="u-fs-sm u-muted u-mt-6">Logo choisi.</p>' : ''}
                            </div>
                        </div>
                    ` : ''}

                    ${currentStep === 2 ? `
                        <!-- Step 2: Director Info -->
                        <div class="u-flex u-col u-gap-16">
                            <h3 class="u-fs-lg u-fw-semibold u-accent u-mb-4"><i class="fa-solid fa-user-tie"></i> Compte du Directeur Administrateur</h3>
                            
                            <div>
                                <label class="form-label u-mb-6">NOM COMPLET DU DIRECTEUR *</label>
                                <input type="text" id="reg-director-name" class="u-w-full phone-text-field" value="${formData.director_name}" placeholder="Ex: M. Ousmane Ndiaye" required>
                            </div>

                            <div>
                                <label class="form-label u-mb-6">EMAIL PROFESSIONNEL (LOGIN) *</label>
                                <input type="email" id="reg-director-email" class="u-w-full phone-text-field" value="${formData.email}" placeholder="Ex: directeur@excellence.sn" required>
                            </div>

                            <div style="display:grid; grid-template-columns: 1fr 1fr; gap:16px;">
                                <div>
                                    <label class="form-label u-mb-6">MOT DE PASSE *</label>
                                    <input type="password" id="reg-director-pwd" class="u-w-full phone-text-field" value="${formData.password}" placeholder="••••••••" required>
                                </div>
                                <div>
                                    <label class="form-label u-mb-6">TÉLÉPHONE PERSONNEL *</label>
                                    <input type="tel" id="reg-director-phone" class="u-w-full phone-text-field" value="${formData.phone_director}" placeholder="77XXXXXXX" required>
                                </div>
                            </div>
                        </div>
                    ` : ''}

                    ${currentStep === 3 ? `
                        <!-- Step 3: Subscription Plans -->
                        <div class="u-flex u-col u-gap-16">
                            <h3 class="u-fs-lg u-fw-semibold u-accent u-mb-4"><i class="fa-solid fa-tags"></i> Sélectionner votre Formule SaaS</h3>
                            
                            <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:16px;">
                                ${catalogue ? catalogue.plans.filter(p => p.public).map(planCard).join('') : '<div class="loader"></div>'}
                            </div>
                            <p class="u-fs-sm u-muted u-m-0">
                                ${planPrice > 0
                                    ? `Le forfait ${catalogue?.plans.find(p => p.code === selectedPlan)?.name || ''} démarre par <strong>${catalogue?.trial_days || 30} jours d'essai gratuit</strong>. Vous le réglerez ensuite par Wave ou Orange Money depuis « Mon abonnement ».`
                                    : 'Le forfait Freemium est gratuit, sans limite de durée.'}
                            </p>

                            <div style="margin-top:16px; padding:12px; border-radius:10px; background-color:rgba(255,255,255,0.03); border:1px solid var(--border-color); display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;">
                                <span class="u-fs-sm u-muted u-fw-semibold">Moyens de paiement Sénégal acceptés :</span>
                                <div class="u-flex u-items-center u-gap-12">
                                    <div style="display:flex; align-items:center; gap:4px; font-size:12px; font-weight:bold; color:#00d2c4;">
                                        <img src="assets/wave_logo.png" alt="Wave" style="height:18px; border-radius:50%; object-fit:contain;">
                                        <span>Wave</span>
                                    </div>
                                    <div style="display:flex; align-items:center; gap:4px; font-size:12px; font-weight:bold; color:#ff7900;">
                                        <img src="assets/orange_money.png" alt="Orange Money" style="height:18px; border-radius:3px; object-fit:contain;">
                                        <span>Orange Money</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    ` : ''}

                    <!-- Navigation Buttons -->
                    ${currentStep === 3 ? `<label class="u-flex u-gap-8 u-items-center u-mt-16 u-fs-md u-pointer">
                        <input type="checkbox" id="reg-privacy">
                        <span>J'ai lu et j'accepte, pour mon établissement, la <a href="#/confidentialite" target="_blank" rel="noopener" class="u-accent">politique de confidentialité</a>.</span>
                    </label>` : ''}
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:32px; padding-top:20px; border-top:1px solid var(--border-color);">
                        ${currentStep > 1 ? `
                            <button type="button" id="wizard-prev-btn" class="table-action-btn" style="padding:10px 20px;">
                                <i class="fa-solid fa-arrow-left"></i> Précédent
                            </button>
                        ` : `<div></div>`}

                        ${currentStep < 3 ? `
                            <button type="button" id="wizard-next-btn" class="save-section-btn" style="padding:10px 24px;">
                                Suivant <i class="fa-solid fa-arrow-right"></i>
                            </button>
                        ` : `
                            <button type="submit" id="wizard-submit-btn" class="save-section-btn" style="padding:12px 28px; background-color:var(--success-color); font-size:15px; font-weight:bold;">
                                <i class="fa-solid fa-check"></i> ${planPrice > 0 ? "Inscrire l'école et démarrer l'essai" : "Inscrire l'école"}
                            </button>
                        `}
                    </div>
                </form>

                <div class="u-text-center u-mt-20 u-fs-md u-muted">
                    Déjà un compte établissement ? <a href="#" id="goto-login-btn" class="u-accent u-fw-semibold u-no-underline">Se connecter ici</a>
                </div>
            </div>
        `;

        attachEvents();
    }

    function attachEvents() {
        // Step 3 plan cards selection
        container.querySelectorAll('.plan-card').forEach(card => {
            card.addEventListener('click', () => {
                selectedPlan = card.dataset.plan;
                renderStep();
            });
        });

        // Next button
        const nextBtn = document.getElementById('wizard-next-btn');
        if (nextBtn) {
            nextBtn.addEventListener('click', () => {
                if (currentStep === 1) {
                    const schoolNameInput = document.getElementById('reg-school-name');
                    const phoneInput = document.getElementById('reg-school-phone');
                    const addressInput = document.getElementById('reg-school-address');
                    
                    formData.school_name = schoolNameInput ? schoolNameInput.value.trim() : '';
                    formData.phone = phoneInput ? phoneInput.value.trim() : '';
                    formData.slug = document.getElementById('reg-school-slug') ? document.getElementById('reg-school-slug').value.trim() : '';
                    formData.address = addressInput ? addressInput.value.trim() : '';

                    let valid = true;
                    [schoolNameInput, phoneInput, addressInput].forEach(inp => {
                        if (inp && !inp.value.trim()) {
                            inp.classList.add('input-error');
                            valid = false;
                        } else if (inp) {
                            inp.classList.remove('input-error');
                        }
                    });

                    if (!valid) {
                        if (window.showToast) window.showToast("Veuillez remplir tous les champs obligatoires (*)", "warning");
                        return;
                    }
                } else if (currentStep === 2) {
                    const nameInput = document.getElementById('reg-director-name');
                    const emailInput = document.getElementById('reg-director-email');
                    const pwdInput = document.getElementById('reg-director-pwd');
                    const phoneDirInput = document.getElementById('reg-director-phone');

                    formData.director_name = nameInput ? nameInput.value.trim() : '';
                    formData.email = emailInput ? emailInput.value.trim() : '';
                    formData.password = pwdInput ? pwdInput.value.trim() : '';
                    formData.phone_director = phoneDirInput ? phoneDirInput.value.trim() : '';

                    let valid = true;
                    [nameInput, emailInput, pwdInput, phoneDirInput].forEach(inp => {
                        if (inp && !inp.value.trim()) {
                            inp.classList.add('input-error');
                            valid = false;
                        } else if (inp) {
                            inp.classList.remove('input-error');
                        }
                    });

                    if (!valid) {
                        if (window.showToast) window.showToast("Veuillez remplir tous les champs obligatoires (*)", "warning");
                        return;
                    }
                }

                currentStep++;
                renderStep();
            });
        }

        // Prev button
        const prevBtn = document.getElementById('wizard-prev-btn');
        if (prevBtn) {
            prevBtn.addEventListener('click', () => {
                currentStep--;
                renderStep();
            });
        }

        document.getElementById('reg-school-logo')?.addEventListener('change', async (e) => {
            try {
                formData.logo_url = await readLogo(e.target.files[0]);
            } catch (err) {
                e.target.value = '';
                notifyError(err.message);
            }
        });

        // Form submit
        const form = document.getElementById('onboarding-form');
        if (form) {
            form.addEventListener('submit', async (e) => {
                e.preventDefault();
                const submitBtn = document.getElementById('wizard-submit-btn');
                if (!document.getElementById('reg-privacy')?.checked) {
                    notifyError("Veuillez lire et accepter la politique de confidentialité.");
                    return;
                }
                submitBtn.disabled = true;
                submitBtn.innerHTML = "<i class='fa-solid fa-spinner fa-spin'></i> Inscription en cours...";

                try {
                    const planPrice = getPlanPrice(selectedPlan);

                    // Register the school and its director (paid plans start with the free trial)
                    const payload = {
                        school_name: formData.school_name,
                        slug: formData.slug || undefined,
                        phone: formData.phone,
                        address: formData.address,
                        logo_url: formData.logo_url || undefined,
                        director_name: formData.director_name,
                        email: formData.email,
                        password: formData.password,
                        phone_director: formData.phone_director,
                        subscription_plan: selectedPlan,
                        privacy_version: PRIVACY_VERSION
                    };

                    const res = await apiFetch(`${API_BASE_URL}/v1/auth/register-school`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                    });

                    if (res.ok) {
                        const data = await res.json();
                        saveTokens(data);

                        if (window.showToast) {
                            window.showToast(planPrice > 0
                                ? `Établissement "${data.school.name}" créé : essai gratuit de ${catalogue?.trial_days || 30} jours.`
                                : `Établissement "${data.school.name}" créé et activé.`);
                        }
                        if (onComplete) onComplete(data);
                    } else {
                        const errData = await res.json();
                        const detail = Array.isArray(errData.detail) ? errData.detail.map(d => d.msg).join('\n') : errData.detail;
                        notifyError(detail || "L'inscription n'a pas abouti.");
                    }
                } catch (err) {
                    console.error(err);
                    notifyError(err, "L'inscription n'a pas abouti. Réessayez.");
                } finally {
                    submitBtn.disabled = false;
                    submitBtn.innerHTML = "<i class='fa-solid fa-check'></i> Inscrire l'école";
                }
            });
        }

        // Goto login
        const gotoLogin = document.getElementById('goto-login-btn');
        if (gotoLogin) {
            gotoLogin.addEventListener('click', (e) => {
                e.preventDefault();
                if (window.navigateToLogin) window.navigateToLogin();
            });
        }
    }

    renderStep();
}
