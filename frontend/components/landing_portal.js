export function renderLandingPortal(container, onNavigateLogin, onNavigateRegister, onNavigateDemo) {
    container.innerHTML = `
        <div class="landing-page-wrapper" style="background-color:var(--bg-primary); color:var(--text-primary); font-family:'Outfit', sans-serif;">
            
            <!-- Sticky Navbar -->
            <header style="position:sticky; top:0; z-index:1000; background:rgba(255,255,255,0.92); backdrop-filter:blur(12px); border-bottom:1px solid var(--border-color); padding:14px 24px;">
                <div style="max-width:1200px; margin:0 auto; display:flex; justify-content:space-between; align-items:center;">
                    <div style="display:flex; align-items:center; gap:10px; cursor:pointer;" id="brand-logo-btn">
                        <div style="width:40px; height:40px; border-radius:10px; background:linear-gradient(135deg, #15803d, #166534); color:white; display:flex; align-items:center; justify-content:center; font-size:20px; font-weight:800; shadow:0 4px 12px rgba(21,128,61,0.2);">
                            <i class="fa-solid fa-graduation-cap"></i>
                        </div>
                        <div>
                            <span style="font-size:22px; font-weight:800; color:#15803d; letter-spacing:-0.5px;">EducSN</span>
                            <span style="font-size:10px; font-weight:700; background:#dcfce7; color:#15803d; padding:2px 6px; border-radius:6px; margin-left:4px;">SaaS v2.0</span>
                        </div>
                    </div>

                    <nav style="display:none; align-items:center; gap:24px;" class="desktop-nav-links">
                        <a href="#fonctionnalites" style="font-size:14px; font-weight:600; color:var(--text-secondary); text-decoration:none; transition:color 0.2s;">Fonctionnalités</a>
                        <a href="#ia-decrochage" style="font-size:14px; font-weight:600; color:var(--accent-color); text-decoration:none; transition:color 0.2s;"><i class="fa-solid fa-brain" style="color:var(--accent-color);"></i> Moteur IA</a>
                        <a href="#senegal-bulletin" style="font-size:14px; font-weight:600; color:var(--text-secondary); text-decoration:none; transition:color 0.2s;"><i class="fa-solid fa-scroll" style="color:#15803d;"></i> Bulletin Sénégal</a>
                        <a href="#tarifs" style="font-size:14px; font-weight:600; color:var(--text-secondary); text-decoration:none; transition:color 0.2s;">Tarifs SaaS</a>
                    </nav>

                    <div style="display:flex; align-items:center; gap:10px;">
                        <button id="landing-login-btn" class="table-action-btn" style="border:1.5px solid #15803d; color:#15803d; background:transparent; font-weight:700; padding:10px 18px; border-radius:10px;">
                            Se connecter
                        </button>
                        <button id="landing-register-btn" class="save-section-btn" style="background-color:#15803d; color:white; font-weight:700; padding:10px 20px; border-radius:10px; border:none; box-shadow:0 4px 14px rgba(21,128,61,0.25);">
                            Inscrire mon école
                        </button>
                    </div>
                </div>
            </header>

            <!-- Hero Banner Section -->
            <section style="position:relative; overflow:hidden; padding:70px 20px; background:radial-gradient(circle at 50% 0%, #f0fdf4 0%, #f8fafc 80%); border-bottom:1px solid var(--border-color);">
                <div style="max-width:1100px; margin:0 auto; text-align:center;">
                    <span style="display:inline-flex; align-items:center; gap:8px; padding:6px 16px; border-radius:20px; background-color:#dcfce7; color:#15803d; font-size:13px; font-weight:700; margin-bottom:20px; border:1px solid #bbf7d0;">
                        <i class="fa-solid fa-shield-halved" style="color:#15803d;"></i> Plateforme Scolaire Multi-Établissements & IA Prédictive
                    </span>
                    
                    <h1 style="font-size: clamp(32px, 5vw, 56px); font-weight:900; color:#0f172a; line-height:1.15; letter-spacing:-1px; margin-bottom:18px;">
                        EDUCSN — Toute la gestion scolaire, <span style="color:#15803d;">un clic à la fois</span>
                    </h1>
                    
                    <p style="font-size: clamp(16px, 2vw, 19px); color:#475569; max-width:780px; margin:0 auto 32px auto; line-height:1.6;">
                        Centralisez la gestion administrative, pédagogique et financière de votre établissement dans une plateforme simple, sécurisée et accessible partout au Sénégal.
                    </p>

                    <div style="display:flex; justify-content:center; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:40px;">
                        <button id="hero-register-btn" style="background-color:#15803d; color:white; font-size:16px; font-weight:800; padding:16px 32px; border-radius:14px; border:none; cursor:pointer; box-shadow:0 10px 25px rgba(21,128,61,0.3); transition:all 0.2s;">
                            <i class="fa-solid fa-rocket"></i> Inscrire mon école (Essai Gratuit)
                        </button>
                        <button id="hero-demo-btn" style="background-color:#ffffff; color:#15803d; border:2px solid #15803d; font-size:16px; font-weight:800; padding:16px 28px; border-radius:14px; cursor:pointer; box-shadow:0 4px 12px rgba(0,0,0,0.05);">
                            <i class="fa-solid fa-key"></i> Tester avec les Comptes Démo
                        </button>
                    </div>

                    <!-- Trust Badge -->
                    <div style="display:inline-flex; align-items:center; gap:16px; padding:12px 24px; background:white; border-radius:50px; border:1px solid #e2e8f0; box-shadow:0 4px 20px rgba(0,0,0,0.04); font-size:13px; color:#64748b;">
                        <div style="display:flex; align-items:center; gap:6px;">
                            <img src="assets/wave_logo.png" alt="Wave" style="height:18px; border-radius:50%;">
                            <span style="font-weight:700; color:#0f172a;">Wave Direct</span>
                        </div>
                        <span>•</span>
                        <div style="display:flex; align-items:center; gap:6px;">
                            <img src="assets/orange_money.png" alt="Orange Money" style="height:16px; border-radius:3px;">
                            <span style="font-weight:700; color:#0f172a;">Orange Money</span>
                        </div>
                        <span>•</span>
                        <span style="font-weight:700; color:#15803d;"><i class="fa-brands fa-whatsapp"></i> Notifications WhatsApp</span>
                    </div>
                </div>
            </section>

            <!-- Features Section -->
            <section id="fonctionnalites" style="padding:80px 20px; max-width:1200px; margin:0 auto;">
                <div style="text-align:center; margin-bottom:50px;">
                    <span style="font-size:13px; font-weight:800; color:#15803d; text-transform:uppercase; letter-spacing:1px;">SOLUTION COMPLETE</span>
                    <h2 style="font-size:32px; font-weight:800; color:#0f172a; margin-top:6px;">Tout gérer depuis un seul espace</h2>
                    <p style="color:#64748b; font-size:15px; margin-top:8px;">Pensé spécifiquement pour les exigences et réalités des écoles sénégalaises.</p>
                </div>

                <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap:24px;">
                    <!-- Feature 1 -->
                    <div style="background:white; border:1px solid #e2e8f0; border-radius:18px; padding:28px; box-shadow:0 4px 20px rgba(0,0,0,0.03); transition:transform 0.2s;">
                        <div style="font-size:32px; color:#15803d; margin-bottom:14px;"><i class="fa-solid fa-user-graduate"></i></div>
                        <h3 style="font-size:18px; font-weight:800; color:#0f172a; margin-bottom:8px;">Élèves & Inscriptions</h3>
                        <p style="font-size:13px; color:#64748b; line-height:1.5;">Gestion complète des dossiers élèves, réinscriptions et suivi par matricule unique.</p>
                    </div>

                    <!-- Feature 2: Official Bulletin -->
                    <div style="background:white; border:2px solid #15803d; border-radius:18px; padding:28px; box-shadow:0 4px 20px rgba(21,128,61,0.08); position:relative;">
                        <span style="position:absolute; top:-12px; right:16px; background:#15803d; color:white; font-size:10px; font-weight:800; padding:3px 10px; border-radius:10px;">CONFORME MINISTÈRE</span>
                        <div style="font-size:32px; color:#15803d; margin-bottom:14px;"><i class="fa-solid fa-scroll"></i></div>
                        <h3 style="font-size:18px; font-weight:800; color:#15803d; margin-bottom:8px;">Bulletin Officiel du Sénégal</h3>
                        <p style="font-size:13px; color:#64748b; line-height:1.5;">Bulletins trimestriels IA/IEF, coefficients, devoirs 1 & 2, compositions, rang et appréciation du conseil.</p>
                    </div>

                    <!-- Feature 3: AI Dropout Engine -->
                    <div style="background:white; border:2px solid #3b82f6; border-radius:18px; padding:28px; box-shadow:0 4px 20px rgba(59,130,246,0.08); position:relative;">
                        <span style="position:absolute; top:-12px; right:16px; background:#3b82f6; color:white; font-size:10px; font-weight:800; padding:3px 10px; border-radius:10px;">INNOVATION EXCLUSIVE</span>
                        <div style="font-size:32px; color:#3b82f6; margin-bottom:14px;"><i class="fa-solid fa-brain"></i></div>
                        <h3 style="font-size:18px; font-weight:800; color:#1e40af; margin-bottom:8px;">Moteur IA Anti-Décrochage</h3>
                        <p style="font-size:13px; color:#64748b; line-height:1.5;">Calcul du score de risque en temps réel (81% primaire ➔ 30% lycée) et alertes d'urgence aux familles.</p>
                    </div>

                    <!-- Feature 4: WhatsApp Notifications -->
                    <div style="background:white; border:1px solid #e2e8f0; border-radius:18px; padding:28px; box-shadow:0 4px 20px rgba(0,0,0,0.03);">
                        <div style="font-size:32px; color:#25d366; margin-bottom:14px;"><i class="fa-brands fa-whatsapp"></i></div>
                        <h3 style="font-size:18px; font-weight:800; color:#0f172a; margin-bottom:8px;">Notifications WhatsApp 1-Clic</h3>
                        <p style="font-size:13px; color:#64748b; line-height:1.5;">Alertes d'absences, bulletins et relances de scolarité envoyées directement sur le WhatsApp du parent.</p>
                    </div>

                    <!-- Feature 5: Wave & OM Payment -->
                    <div style="background:white; border:1px solid #e2e8f0; border-radius:18px; padding:28px; box-shadow:0 4px 20px rgba(0,0,0,0.03);">
                        <div style="font-size:32px; color:#00d2c4; margin-bottom:14px;"><i class="fa-solid fa-credit-card"></i></div>
                        <h3 style="font-size:18px; font-weight:800; color:#0f172a; margin-bottom:8px;">Mobile Money Wave & Orange</h3>
                        <p style="font-size:13px; color:#64748b; line-height:1.5;">Virement direct des frais de scolarité et des abonnements SaaS sur le compte marchand 78 237 39 42.</p>
                    </div>

                    <!-- Feature 6: Accountant Cash Register -->
                    <div style="background:white; border:1px solid #e2e8f0; border-radius:18px; padding:28px; box-shadow:0 4px 20px rgba(0,0,0,0.03);">
                        <div style="font-size:32px; color:#15803d; margin-bottom:14px;"><i class="fa-solid fa-vault"></i></div>
                        <h3 style="font-size:18px; font-weight:800; color:#0f172a; margin-bottom:8px;">Module Caisse & Reliquats</h3>
                        <p style="font-size:13px; color:#64748b; line-height:1.5;">Suivi des encaissements en espèces, gestion des paiements partiels et reçus sécurisés avec QR Code.</p>
                    </div>
                </div>
            </section>

            <!-- Profiles Section -->
            <section style="background:#f1f5f9; padding:80px 20px;">
                <div style="max-width:1200px; margin:0 auto;">
                    <div style="text-align:center; margin-bottom:50px;">
                        <h2 style="font-size:32px; font-weight:800; color:#0f172a;">Une plateforme pour chaque acteur de l'école</h2>
                        <p style="color:#64748b; font-size:15px; margin-top:8px;">Accès sécurisé et dédié selon le rôle de l'utilisateur.</p>
                    </div>

                    <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:20px;">
                        <div style="background:white; border-radius:16px; padding:24px; border:1px solid #e2e8f0; text-align:center;">
                            <div style="font-size:36px; color:#15803d; margin-bottom:10px;"><i class="fa-solid fa-landmark"></i></div>
                            <h3 style="font-size:16px; font-weight:800; color:#15803d;">Direction</h3>
                            <p style="font-size:12px; color:#64748b; margin-top:6px;">Tableaux de bord, pilotage financier, IA anti-décrochage et validation des bulletins.</p>
                        </div>

                        <div style="background:white; border-radius:16px; padding:24px; border:1px solid #e2e8f0; text-align:center;">
                            <div style="font-size:36px; color:#15803d; margin-bottom:10px;"><i class="fa-solid fa-cash-register"></i></div>
                            <h3 style="font-size:16px; font-weight:800; color:#15803d;">Comptabilité</h3>
                            <p style="font-size:12px; color:#64748b; margin-top:6px;">Gestion de caisse, reçu QR code et suivi du taux de recouvrement des scolarités.</p>
                        </div>

                        <div style="background:white; border-radius:16px; padding:24px; border:1px solid #e2e8f0; text-align:center;">
                            <div style="font-size:36px; color:#15803d; margin-bottom:10px;"><i class="fa-solid fa-chalkboard-user"></i></div>
                            <h3 style="font-size:16px; font-weight:800; color:#15803d;">Enseignants</h3>
                            <p style="font-size:12px; color:#64748b; margin-top:6px;">Saisie des devoirs, enregistrement des compositions et appel des absences.</p>
                        </div>

                        <div style="background:white; border-radius:16px; padding:24px; border:1px solid #e2e8f0; text-align:center;">
                            <div style="font-size:36px; color:#15803d; margin-bottom:10px;"><i class="fa-solid fa-people-roof"></i></div>
                            <h3 style="font-size:16px; font-weight:800; color:#15803d;">Parents</h3>
                            <p style="font-size:12px; color:#64748b; margin-top:6px;">Consultation du bulletin trimestriel et paiement des mensualités via Wave ou Orange Money.</p>
                        </div>
                    </div>
                </div>
            </section>

            <!-- Pricing Section -->
            <section id="tarifs" style="padding:80px 20px; max-width:1100px; margin:0 auto;">
                <div style="text-align:center; margin-bottom:50px;">
                    <span style="font-size:13px; font-weight:800; color:#15803d; text-transform:uppercase;">FORFAITS SAAS TRANSPARENTS</span>
                    <h2 style="font-size:32px; font-weight:800; color:#0f172a; margin-top:6px;">Des tarifs adaptés à chaque établissement</h2>
                </div>

                <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:24px;">
                    <!-- Freemium -->
                    <div style="background:white; border:1px solid #e2e8f0; border-radius:20px; padding:32px; display:flex; flex-direction:column; justify-content:space-between;">
                        <div>
                            <div style="font-size:14px; font-weight:800; color:#64748b;">FREEMIUM</div>
                            <div style="font-size:32px; font-weight:900; color:#0f172a; margin:12px 0;">0 FCFA <span style="font-size:13px; font-weight:500; color:#64748b;">/mois</span></div>
                            <ul style="font-size:13px; color:#475569; padding-left:18px; line-height:1.8;">
                                <li>Jusqu'à <strong>50 élèves</strong></li>
                                <li>Gestion de notes & absences</li>
                                <li>Support communautaire</li>
                            </ul>
                        </div>
                        <button class="pricing-plan-btn" data-plan="freemium" style="margin-top:24px; width:100%; padding:14px; border:1.5px solid #15803d; color:#15803d; background:transparent; font-weight:800; border-radius:12px; cursor:pointer;">
                            Démarrer Gratuitement
                        </button>
                    </div>

                    <!-- Basic -->
                    <div style="background:white; border:2.5px solid #15803d; border-radius:20px; padding:32px; display:flex; flex-direction:column; justify-content:space-between; position:relative; box-shadow:0 10px 30px rgba(21,128,61,0.12);">
                        <span style="position:absolute; top:-12px; right:20px; background:#15803d; color:white; font-size:10px; font-weight:800; padding:4px 12px; border-radius:12px;">RECOMMANDÉ</span>
                        <div>
                            <div style="font-size:14px; font-weight:800; color:#15803d;">BASIC</div>
                            <div style="font-size:32px; font-weight:900; color:#0f172a; margin:12px 0;">45 000 FCFA <span style="font-size:13px; font-weight:500; color:#64748b;">/mois</span></div>
                            <ul style="font-size:13px; color:#475569; padding-left:18px; line-height:1.8;">
                                <li>Jusqu'à <strong>200 élèves</strong></li>
                                <li>Module Caisse & Reliquats</li>
                                <li>IA Prévention Décrochage</li>
                                <li>Notifications WhatsApp</li>
                            </ul>
                        </div>
                        <button class="pricing-plan-btn" data-plan="basic" style="margin-top:24px; width:100%; padding:14px; background:#15803d; color:white; font-weight:800; border-radius:12px; border:none; cursor:pointer; box-shadow:0 4px 14px rgba(21,128,61,0.3);">
                            Choisir le Forfait Basic
                        </button>
                    </div>

                    <!-- Premium -->
                    <div style="background:white; border:1px solid #e2e8f0; border-radius:20px; padding:32px; display:flex; flex-direction:column; justify-content:space-between;">
                        <div>
                            <div style="font-size:14px; font-weight:800; color:#d97706;">PREMIUM</div>
                            <div style="font-size:32px; font-weight:900; color:#0f172a; margin:12px 0;">90 000 FCFA <span style="font-size:13px; font-weight:500; color:#64748b;">/mois</span></div>
                            <ul style="font-size:13px; color:#475569; padding-left:18px; line-height:1.8;">
                                <li>Jusqu'à <strong>1 000 élèves</strong></li>
                                <li>Multi-Établissements</li>
                                <li>Support prioritaire 24h/7d</li>
                                <li>Toutes les fonctionnalités</li>
                            </ul>
                        </div>
                        <button class="pricing-plan-btn" data-plan="premium" style="margin-top:24px; width:100%; padding:14px; border:1.5px solid #15803d; color:#15803d; background:transparent; font-weight:800; border-radius:12px; cursor:pointer;">
                            Choisir le Forfait Premium
                        </button>
                    </div>
                </div>
            </section>

            <!-- CTA Final Banner -->
            <section style="background:linear-gradient(135deg, #15803d, #166534); padding:70px 20px; text-align:center; color:white;">
                <div style="max-width:800px; margin:0 auto;">
                    <h2 style="font-size:32px; font-weight:900; margin-bottom:12px;">Prêt à moderniser la gestion de votre école ?</h2>
                    <p style="font-size:16px; opacity:0.9; margin-bottom:30px;">Inscrivez votre établissement en 4 étapes simples et commencez l'aventure EducSN dès aujourd'hui.</p>
                    <button id="cta-bottom-register-btn" style="background:white; color:#15803d; font-size:16px; font-weight:800; padding:16px 36px; border-radius:14px; border:none; cursor:pointer; box-shadow:0 10px 30px rgba(0,0,0,0.2);">
                        <i class="fa-solid fa-rocket"></i> Inscrire mon école maintenant
                    </button>
                </div>
            </section>

            <!-- Footer -->
            <footer style="background:#0f172a; color:#94a3b8; padding:40px 20px; text-align:center; font-size:13px;">
                <div style="max-width:1100px; margin:0 auto; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:16px;">
                    <div>
                        <strong style="color:white; font-size:16px;">EducSN SaaS</strong> — Toute la gestion scolaire, un clic à la fois.
                    </div>
                    <div>
                        © 2026 EducSN Sénégal — Tous droits réservés.
                    </div>
                </div>
            </footer>
        </div>
    `;

    // Attach event listeners
    document.getElementById('landing-login-btn')?.addEventListener('click', onNavigateLogin);
    document.getElementById('landing-register-btn')?.addEventListener('click', onNavigateRegister);
    document.getElementById('hero-register-btn')?.addEventListener('click', onNavigateRegister);
    document.getElementById('cta-bottom-register-btn')?.addEventListener('click', onNavigateRegister);
    document.getElementById('hero-demo-btn')?.addEventListener('click', onNavigateDemo);

    container.querySelectorAll('.pricing-plan-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            if (onNavigateRegister) onNavigateRegister(btn.dataset.plan);
        });
    });
}
