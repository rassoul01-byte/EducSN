import { API_BASE_URL, initiateMobileMoneyPayment, apiFetch } from '../api.js';

export function renderOnboardingPortal(container, onComplete) {
    let currentStep = 1;
    let selectedPlan = 'basic';
    let selectedMethod = 'Wave';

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
        if (plan === 'basic') return 45000;
        if (plan === 'premium') return 90000;
        return 0;
    }

    function renderStep() {
        const planPrice = getPlanPrice(selectedPlan);

        container.innerHTML = `
            <div style="max-width:840px; margin: 20px auto; background-color: var(--card-bg); border: 1px solid var(--border-color); border-radius: 20px; padding: 36px; box-shadow: var(--shadow-sm);">
                <!-- Wizard Stepper Header -->
                <div style="text-align:center; margin-bottom: 32px;">
                    <div style="display:inline-flex; align-items:center; justify-content:center; width:64px; height:64px; background-color:rgba(0,180,216,0.1); border-radius:50%; color:var(--accent-color); font-size:28px; margin-bottom:12px;">
                        <i class="fa-solid fa-school-flag"></i>
                    </div>
                    <h1 style="font-size:26px; font-weight:700; color:var(--text-primary); margin-bottom:8px;">Inscrire votre Établissement sur EducSN</h1>
                    <p style="color:var(--text-secondary); font-size:14px; max-width:540px; margin:0 auto;">
                        Créez votre espace SaaS dédié et activez votre abonnement en toute sécurité.
                    </p>
                </div>

                <!-- Step Indicators -->
                <div style="display:flex; justify-content:center; align-items:center; gap:12px; margin-bottom: 36px; flex-wrap:wrap;">
                    <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 1 ? '1' : '0.4'};">
                        <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 1 ? 'var(--accent-color)' : 'var(--border-color)'}; color:white; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">1</div>
                        <span style="font-size:12px; font-weight:600; color:var(--text-primary);">Établissement</span>
                    </div>
                    <div style="width:24px; height:2px; background-color:var(--border-color);"></div>
                    <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 2 ? '1' : '0.4'};">
                        <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 2 ? 'var(--accent-color)' : 'var(--border-color)'}; color:white; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">2</div>
                        <span style="font-size:12px; font-weight:600; color:var(--text-primary);">Directeur</span>
                    </div>
                    <div style="width:24px; height:2px; background-color:var(--border-color);"></div>
                    <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 3 ? '1' : '0.4'};">
                        <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 3 ? 'var(--accent-color)' : 'var(--border-color)'}; color:white; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">3</div>
                        <span style="font-size:12px; font-weight:600; color:var(--text-primary);">Forfait</span>
                    </div>
                    ${planPrice > 0 ? `
                        <div style="width:24px; height:2px; background-color:var(--border-color);"></div>
                        <div style="display:flex; align-items:center; gap:6px; opacity: ${currentStep >= 4 ? '1' : '0.4'};">
                            <div style="width:28px; height:28px; border-radius:50%; background-color:${currentStep >= 4 ? 'var(--accent-color)' : 'var(--border-color)'}; color:white; font-weight:700; font-size:12px; display:flex; align-items:center; justify-content:center;">4</div>
                            <span style="font-size:12px; font-weight:600; color:var(--text-primary);">Paiement</span>
                        </div>
                    ` : ''}
                </div>

                <!-- Form Wizard Content -->
                <form id="onboarding-form">
                    ${currentStep === 1 ? `
                        <!-- Step 1: School Info -->
                        <div style="display:flex; flex-direction:column; gap:16px;">
                            <h3 style="font-size:16px; font-weight:600; color:var(--accent-color); margin-bottom:4px;"><i class="fa-solid fa-building-columns"></i> Informations sur l'Établissement</h3>
                            
                            <div>
                                <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">NOM DE L'ÉCOLE *</label>
                                <input type="text" id="reg-school-name" class="phone-text-field" value="${formData.school_name}" placeholder="Ex: Groupe Scolaire Excellence Dakar" required style="width:100%;">
                            </div>

                            <div style="display:grid; grid-template-columns: 1fr 1fr; gap:16px;">
                                <div>
                                    <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">TÉLÉPHONE FIXE / CONTACT *</label>
                                    <input type="text" id="reg-school-phone" class="phone-text-field" value="${formData.phone}" placeholder="Ex: 338250000" required style="width:100%;">
                                </div>
                                <div>
                                    <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">IDENTIFIANT SLUG (OPTIONNEL)</label>
                                    <input type="text" id="reg-school-slug" class="phone-text-field" value="${formData.slug}" placeholder="Ex: groupe-excellence" style="width:100%;">
                                </div>
                            </div>

                            <div>
                                <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">ADRESSE PHYSIQUE *</label>
                                <input type="text" id="reg-school-address" class="phone-text-field" value="${formData.address}" placeholder="Ex: Avenue Cheikh Anta Diop, Dakar" required style="width:100%;">
                            </div>

                            <div>
                                <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">URL LOGO ÉCOLE (OPTIONNEL)</label>
                                <input type="url" id="reg-school-logo" class="phone-text-field" value="${formData.logo_url}" placeholder="https://..." style="width:100%;">
                            </div>
                        </div>
                    ` : ''}

                    ${currentStep === 2 ? `
                        <!-- Step 2: Director Info -->
                        <div style="display:flex; flex-direction:column; gap:16px;">
                            <h3 style="font-size:16px; font-weight:600; color:var(--accent-color); margin-bottom:4px;"><i class="fa-solid fa-user-tie"></i> Compte du Directeur Administrateur</h3>
                            
                            <div>
                                <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">NOM COMPLET DU DIRECTEUR *</label>
                                <input type="text" id="reg-director-name" class="phone-text-field" value="${formData.director_name}" placeholder="Ex: M. Ousmane Ndiaye" required style="width:100%;">
                            </div>

                            <div>
                                <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">EMAIL PROFESSIONNEL (LOGIN) *</label>
                                <input type="email" id="reg-director-email" class="phone-text-field" value="${formData.email}" placeholder="Ex: directeur@excellence.sn" required style="width:100%;">
                            </div>

                            <div style="display:grid; grid-template-columns: 1fr 1fr; gap:16px;">
                                <div>
                                    <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">MOT DE PASSE *</label>
                                    <input type="password" id="reg-director-pwd" class="phone-text-field" value="${formData.password}" placeholder="••••••••" required style="width:100%;">
                                </div>
                                <div>
                                    <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">TÉLÉPHONE PERSONNEL *</label>
                                    <input type="tel" id="reg-director-phone" class="phone-text-field" value="${formData.phone_director}" placeholder="77XXXXXXX" required style="width:100%;">
                                </div>
                            </div>
                        </div>
                    ` : ''}

                    ${currentStep === 3 ? `
                        <!-- Step 3: Subscription Plans -->
                        <div style="display:flex; flex-direction:column; gap:16px;">
                            <h3 style="font-size:16px; font-weight:600; color:var(--accent-color); margin-bottom:4px;"><i class="fa-solid fa-tags"></i> Sélectionner votre Formule SaaS</h3>
                            
                            <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:16px;">
                                <!-- Freemium -->
                                <div class="plan-card ${selectedPlan === 'freemium' ? 'active' : ''}" data-plan="freemium" style="border: 2px solid ${selectedPlan === 'freemium' ? 'var(--accent-color)' : 'var(--border-color)'}; background-color: var(--bg-primary); border-radius:14px; padding:16px; cursor:pointer;">
                                    <div style="font-size:13px; font-weight:700; color:var(--text-secondary);">FREEMIUM</div>
                                    <div style="font-size:20px; font-weight:800; color:var(--text-primary); margin:6px 0;">0 FCFA <span style="font-size:11px; font-weight:400;">/mois</span></div>
                                    <ul style="font-size:11px; color:var(--text-secondary); padding-left:14px; line-height:1.6;">
                                        <li>Limite : <strong>50 élèves</strong></li>
                                        <li>Dashboard basique</li>
                                        <li>Support communautaire</li>
                                    </ul>
                                </div>

                                <!-- Basic -->
                                <div class="plan-card ${selectedPlan === 'basic' ? 'active' : ''}" data-plan="basic" style="border: 2px solid ${selectedPlan === 'basic' ? 'var(--accent-color)' : 'var(--border-color)'}; background-color: var(--bg-primary); border-radius:14px; padding:16px; cursor:pointer; position:relative;">
                                    <div style="position:absolute; top:-10px; right:10px; background-color:var(--accent-color); color:white; font-size:9px; font-weight:700; padding:2px 8px; border-radius:10px;">RECOMMANDÉ</div>
                                    <div style="font-size:13px; font-weight:700; color:var(--accent-color);">BASIC</div>
                                    <div style="font-size:20px; font-weight:800; color:var(--text-primary); margin:6px 0;">45 000 FCFA <span style="font-size:11px; font-weight:400;">/mois</span></div>
                                    <ul style="font-size:11px; color:var(--text-secondary); padding-left:14px; line-height:1.6;">
                                        <li>Jusqu'à <strong>200 élèves</strong></li>
                                        <li>Module Caisse & Reliquats</li>
                                        <li>IA Prévention Décrochage</li>
                                    </ul>
                                </div>

                                <!-- Premium -->
                                <div class="plan-card ${selectedPlan === 'premium' ? 'active' : ''}" data-plan="premium" style="border: 2px solid ${selectedPlan === 'premium' ? 'var(--accent-color)' : 'var(--border-color)'}; background-color: var(--bg-primary); border-radius:14px; padding:16px; cursor:pointer;">
                                    <div style="font-size:13px; font-weight:700; color:var(--warning-color);">PREMIUM</div>
                                    <div style="font-size:20px; font-weight:800; color:var(--text-primary); margin:6px 0;">90 000 FCFA <span style="font-size:11px; font-weight:400;">/mois</span></div>
                                    <ul style="font-size:11px; color:var(--text-secondary); padding-left:14px; line-height:1.6;">
                                        <li>Jusqu'à <strong>1 000 élèves</strong></li>
                                        <li>Relances SMS automatiques</li>
                                        <li>Toutes les fonctionnalités</li>
                                    </ul>
                                </div>
                            </div>

                            <div style="margin-top:16px; padding:12px; border-radius:10px; background-color:rgba(255,255,255,0.03); border:1px solid var(--border-color); display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;">
                                <span style="font-size:12px; color:var(--text-secondary); font-weight:600;">Moyens de paiement Sénégal acceptés :</span>
                                <div style="display:flex; align-items:center; gap:12px;">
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

                    ${currentStep === 4 ? `
                        <!-- Step 4: Mobile Money Checkout for SaaS Subscription -->
                        <div style="display:flex; flex-direction:column; gap:16px;">
                            <h3 style="font-size:16px; font-weight:600; color:var(--accent-color); margin-bottom:4px;">
                                <i class="fa-solid fa-credit-card"></i> Règlement de votre Abonnement SaaS (${selectedPlan.toUpperCase()})
                            </h3>

                            <div style="background:var(--bg-primary); border:1px solid var(--border-color); border-radius:14px; padding:18px; display:flex; justify-content:space-between; align-items:center;">
                                <div>
                                    <div style="font-size:12px; color:var(--text-secondary); font-weight:600;">FORFAIT CHOISI</div>
                                    <div style="font-size:18px; font-weight:800; color:var(--text-primary); text-transform:uppercase;">${selectedPlan}</div>
                                    <div style="font-size:12px; color:var(--accent-color); font-weight:600;">Établissement : ${formData.school_name}</div>
                                </div>
                                <div style="text-align:right;">
                                    <div style="font-size:12px; color:var(--text-secondary);">MONTANT MENSUEL</div>
                                    <div style="font-size:22px; font-weight:800; color:var(--success-color);">${planPrice.toLocaleString()} FCFA</div>
                                </div>
                            </div>

                            <div style="margin-top:10px;">
                                <label style="font-size:12px; color:var(--text-secondary); display:block; margin-bottom:8px; font-weight:600;">Choisissez votre opérateur Mobile Money :</label>
                                <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
                                    <button type="button" class="saas-pay-method ${selectedMethod === 'Wave' ? 'active' : ''}" data-method="Wave" style="padding:12px; border:${selectedMethod === 'Wave' ? '2px solid var(--accent-color)' : '1px solid var(--border-color)'}; border-radius:12px; background:${selectedMethod === 'Wave' ? 'rgba(0,210,196,0.15)' : 'var(--bg-primary)'}; color:var(--text-primary); font-weight:bold; font-size:14px; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:8px;">
                                        <img src="assets/wave_logo.png" alt="Wave" style="height:24px; border-radius:50%; object-fit:contain;">
                                        <span>Wave Sénégal</span>
                                    </button>
                                    <button type="button" class="saas-pay-method ${selectedMethod === 'Orange Money' ? 'active' : ''}" data-method="Orange Money" style="padding:12px; border:${selectedMethod === 'Orange Money' ? '2px solid var(--accent-color)' : '1px solid var(--border-color)'}; border-radius:12px; background:${selectedMethod === 'Orange Money' ? 'rgba(0,210,196,0.15)' : 'var(--bg-primary)'}; color:var(--text-primary); font-weight:bold; font-size:14px; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:8px;">
                                        <img src="assets/orange_money.png" alt="Orange Money" style="height:22px; border-radius:3px; object-fit:contain;">
                                        <span>Orange Money</span>
                                    </button>
                                </div>
                            </div>

                            <div style="margin-top:10px;">
                                <label style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:6px;">NUMÉRO DE TÉLÉPHONE DU PAYEUR (VOTRE COMPTE) *</label>
                                <input type="tel" id="reg-pay-phone" class="phone-text-field" value="${formData.phone_director || '771234567'}" placeholder="Ex: 771234567" required style="width:100%; font-size:15px; font-weight:bold;">
                            </div>

                            <div style="padding:12px 16px; background-color:rgba(0,210,196,0.08); border:1px solid var(--accent-color); border-radius:10px; font-size:12px; color:var(--text-primary); display:flex; align-items:center; gap:10px;">
                                <i class="fa-solid fa-building-circle-check" style="font-size:18px; color:var(--accent-color);"></i>
                                <div>
                                    <strong>Compte Récepteur SaaS EducSN :</strong> <code>78 237 39 42</code><br>
                                    <span style="color:var(--text-secondary); font-size:11px;">Le montant de votre abonnement sera directement crédité sur ce numéro officiel Wave / Orange Money.</span>
                                </div>
                            </div>
                        </div>
                    ` : ''}

                    <!-- Navigation Buttons -->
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
                        ` : currentStep === 3 && planPrice > 0 ? `
                            <button type="button" id="wizard-next-btn" class="save-section-btn" style="padding:10px 24px;">
                                Procéder au Paiement (${planPrice.toLocaleString()} FCFA) <i class="fa-solid fa-arrow-right"></i>
                            </button>
                        ` : `
                            <button type="submit" id="wizard-submit-btn" class="save-section-btn" style="padding:12px 28px; background-color:var(--success-color); font-size:15px; font-weight:bold;">
                                <i class="fa-solid fa-check"></i> ${planPrice > 0 ? `Valider & Payer ${planPrice.toLocaleString()} FCFA` : `Valider & Inscrire l'École`}
                            </button>
                        `}
                    </div>
                </form>

                <div style="text-align:center; margin-top:20px; font-size:13px; color:var(--text-secondary);">
                    Déjà un compte établissement ? <a href="#" id="goto-login-btn" style="color:var(--accent-color); font-weight:600; text-decoration:none;">Se connecter ici</a>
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

        // Step 4 Mobile Money operator selection
        container.querySelectorAll('.saas-pay-method').forEach(btn => {
            btn.addEventListener('click', () => {
                selectedMethod = btn.dataset.method;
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
                    formData.logo_url = document.getElementById('reg-school-logo') ? document.getElementById('reg-school-logo').value.trim() : '';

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

        // Form submit
        const form = document.getElementById('onboarding-form');
        if (form) {
            form.addEventListener('submit', async (e) => {
                e.preventDefault();
                const submitBtn = document.getElementById('wizard-submit-btn');
                submitBtn.disabled = true;
                submitBtn.innerHTML = "<i class='fa-solid fa-spinner fa-spin'></i> Traitement de l'inscription & paiement...";

                try {
                    const planPrice = getPlanPrice(selectedPlan);
                    const payPhoneInput = document.getElementById('reg-pay-phone');
                    const payPhone = payPhoneInput ? payPhoneInput.value : '';

                    // 1. Register School & Director FIRST (so a failed registration never costs a payment)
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
                        subscription_plan: selectedPlan
                    };

                    const res = await apiFetch(`${API_BASE_URL}/v1/auth/register-school`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                    });

                    if (res.ok) {
                        const data = await res.json();
                        localStorage.setItem('educsn_token', data.access_token);

                        // 2. Paid plan: create a PENDING payment request. The school is activated
                        //    by EducSN only once the money is verified on the merchant account.
                        if (planPrice > 0) {
                            try {
                                const payRes = await initiateMobileMoneyPayment({
                                    payment_type: 'saas_subscription',
                                    amount: planPrice,
                                    method: selectedMethod,
                                    phone_number: payPhone,
                                    plan_name: selectedPlan
                                });
                                alert(payRes.message);
                            } catch (payErr) {
                                alert("Établissement créé, mais la demande de paiement a échoué : " + payErr.message + ". Vous pourrez régler depuis votre espace.");
                            }
                        }
                        if (window.showToast) {
                            window.showToast(planPrice > 0
                                ? `Établissement "${data.school.name}" créé. Activation après vérification du paiement.`
                                : `Établissement "${data.school.name}" créé et activé.`);
                        }
                        if (onComplete) onComplete(data);
                    } else {
                        const errData = await res.json();
                        const detail = Array.isArray(errData.detail) ? errData.detail.map(d => d.msg).join('\n') : errData.detail;
                        alert(detail || "Erreur lors de l'inscription de l'école.");
                    }
                } catch (err) {
                    console.error(err);
                    alert("Impossible d'effectuer le règlement SaaS: " + err.message);
                } finally {
                    submitBtn.disabled = false;
                    submitBtn.innerHTML = "<i class='fa-solid fa-check'></i> Valider & Payer";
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
