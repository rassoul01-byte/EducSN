// SaaS Super Admin Portal: Multi-Tenancy Management & School Monitoring

import { API_BASE_URL, apiFetch } from '../api.js';

export async function renderSuperAdminPortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;

    try {
        const res = await apiFetch(`${API_BASE_URL}/saas/schools`);
        const schools = res.ok ? await res.json() : [];

        // Super-admin inbox (phone resolved server-side from the authenticated account)
        const notifRes = await apiFetch(`${API_BASE_URL}/notifications/me`);
        const notifications = notifRes.ok ? await notifRes.json() : [];

        // Calculate SaaS Metrics
        const totalSchools = schools.length;
        const activeSchools = schools.filter(s => s.status === 'Active').length;
        const pendingPaymentSchools = schools.filter(s => s.status === 'Pending_Payment').length;
        const totalStudents = schools.reduce((sum, s) => sum + s.student_count, 0);

        // MRR Calculation
        const mrr = schools.reduce((sum, s) => {
            if (s.status !== 'Active') return sum;
            if (s.plan === 'basic') return sum + 45000;
            if (s.plan === 'premium') return sum + 90000;
            return sum;
        }, 0);

        container.innerHTML = `
            <div class="view-title-container">
                <div>
                    <h1 class="view-title"><i class="fa-solid fa-crown" style="color:#d97706;"></i> Console Super Administrateur SaaS EducSN</h1>
                    <div class="view-subtitle">Supervision multi-établissements, gestion des abonnements et notifications en temps réel</div>
                </div>
            </div>

            <!-- SaaS Key Metrics Grid -->
            <div class="summary-cards-grid" style="margin-bottom:32px;">
                <div class="summary-card">
                    <div class="card-title">Établissements Inscrits</div>
                    <div class="card-value" style="color:var(--accent-color);">${totalSchools}</div>
                    <div class="card-trend up"><i class="fa-solid fa-school"></i> ${activeSchools} Actifs | ${pendingPaymentSchools} En attente</div>
                    <div class="card-icon-bg"><i class="fa-solid fa-building-columns"></i></div>
                </div>

                <div class="summary-card">
                    <div class="card-title">Revenu Mensuel Récurrent (MRR)</div>
                    <div class="card-value" style="color:#16a34a;">${mrr.toLocaleString()} FCFA</div>
                    <div class="card-trend up"><i class="fa-solid fa-arrow-up"></i> Compte marchand 78 237 39 42</div>
                    <div class="card-icon-bg"><i class="fa-solid fa-sack-dollar"></i></div>
                </div>

                <div class="summary-card">
                    <div class="card-title">Total Élèves Hébergés</div>
                    <div class="card-value">${totalStudents}</div>
                    <div class="card-trend neutral"><i class="fa-solid fa-user-graduate"></i> Multi-tenancy isolé</div>
                    <div class="card-icon-bg"><i class="fa-solid fa-users"></i></div>
                </div>

                <div class="summary-card">
                    <div class="card-title">Notifications Administrateur</div>
                    <div class="card-value" style="color:#25d366;">${notifications.length}</div>
                    <div class="card-trend up"><i class="fa-brands fa-whatsapp"></i> Alertes WhatsApp Directes</div>
                    <div class="card-icon-bg"><i class="fa-solid fa-bell"></i></div>
                </div>
            </div>

            <!-- Main Content: Schools Table + Admin Notifications Feed -->
            <div class="parent-dashboard-grid" style="align-items:flex-start;">
                
                <!-- Left: Registered Schools Table -->
                <div class="profile-section-card" style="flex:2;">
                    <div class="section-card-title" style="display:flex; justify-content:space-between; align-items:center;">
                        <span><i class="fa-solid fa-list-check"></i> Liste des Établissements Inscrits</span>
                        <span class="badge" style="background:var(--accent-light); color:var(--accent-color); font-size:12px; font-weight:700; padding:4px 10px; border-radius:12px;">${totalSchools} Écoles</span>
                    </div>

                    <div style="overflow-x:auto;">
                        <table class="data-table" style="font-size:13px;">
                            <thead>
                                <tr>
                                    <th>Établissement</th>
                                    <th>Directeur & Contact</th>
                                    <th>Forfait</th>
                                    <th>Statut</th>
                                    <th>Élèves</th>
                                    <th style="text-align:right;">Actions SaaS</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${schools.length === 0 ? `
                                    <tr><td colspan="6" style="text-align:center; padding:20px;">Aucun établissement inscrit pour le moment.</td></tr>
                                ` : schools.map(s => `
                                    <tr>
                                        <td>
                                            <strong>${s.name}</strong>
                                            <div style="font-size:11px; color:var(--text-secondary);"><i class="fa-solid fa-location-dot"></i> ${s.address || 'Dakar'}</div>
                                        </td>
                                        <td>
                                            <div style="font-weight:600;">${s.director_name}</div>
                                            <div style="font-size:11px; color:var(--text-secondary);"><i class="fa-solid fa-phone"></i> ${s.director_phone}</div>
                                        </td>
                                        <td>
                                            <span class="badge" style="background:#e0f2fe; color:#0369a1; font-weight:700; text-transform:uppercase; font-size:10px; padding:3px 8px; border-radius:6px;">
                                                ${s.plan}
                                            </span>
                                        </td>
                                        <td>
                                            <span class="badge" style="background:${s.status === 'Active' ? '#dcfce7' : (s.status === 'Pending_Payment' ? '#fef3c7' : '#fee2e2')}; color:${s.status === 'Active' ? '#15803d' : (s.status === 'Pending_Payment' ? '#b45309' : '#b91c1c')}; font-size:11px; font-weight:700; padding:3px 8px; border-radius:6px;">
                                                ${s.status === 'Active' ? '✓ Actif' : (s.status === 'Pending_Payment' ? '⏳ Attente Règlement' : '🚫 Suspendu')}
                                            </span>
                                        </td>
                                        <td><strong>${s.student_count}</strong> / ${s.student_limit}</td>
                                        <td style="text-align:right; white-space:nowrap;">
                                            ${s.status !== 'Active' ? `
                                                <button class="table-action-btn activate-school-btn" data-id="${s.id}" style="background:#16a34a; color:white; border:none; font-weight:700; padding:4px 10px; border-radius:6px; font-size:11px;">
                                                    <i class="fa-solid fa-check"></i> Activer
                                                </button>
                                            ` : `
                                                <button class="table-action-btn suspend-school-btn" data-id="${s.id}" style="background:#dc2626; color:white; border:none; font-weight:700; padding:4px 10px; border-radius:6px; font-size:11px;">
                                                    <i class="fa-solid fa-ban"></i> Suspendre
                                                </button>
                                            `}
                                        </td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>

                <!-- Right: Instant Notifications Center (Phone 782373942) -->
                <div class="profile-section-card" style="flex:1;">
                    <div class="section-card-title"><i class="fa-solid fa-bell" style="color:#25d366;"></i> Alertes Inscriptions (78 237 39 42)</div>
                    <p style="font-size:12px; color:var(--text-secondary); margin-bottom:16px;">
                        Notifications automatiques envoyées au numéro marchand lors de chaque nouvelle inscription d'école.
                    </p>

                    <div style="display:flex; flex-direction:column; gap:12px; max-height:450px; overflow-y:auto;">
                        ${notifications.length === 0 ? `
                            <div style="text-align:center; color:var(--text-secondary); padding:20px; font-size:13px;">Aucune nouvelle alerte.</div>
                        ` : notifications.map(n => `
                            <div style="background:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:12px 14px; font-size:12px; line-height:1.5;">
                                <div style="display:flex; justify-content:space-between; color:var(--accent-color); font-weight:700; font-size:11px; margin-bottom:4px;">
                                    <span><i class="fa-brands fa-whatsapp"></i> WhatsApp Notif</span>
                                    <span>${n.date}</span>
                                </div>
                                <div style="white-space:pre-line;">${n.text}</div>
                            </div>
                        `).join('')}
                    </div>
                </div>

            </div>
        `;

        // Event Handlers
        container.querySelectorAll('.activate-school-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                const schoolId = btn.dataset.id;
                const updateRes = await apiFetch(`${API_BASE_URL}/saas/schools/${schoolId}/update-status`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ status: 'Active' })
                });
                if (updateRes.ok) {
                    if (window.showToast) window.showToast("Abonnement activé avec succès !");
                    renderSuperAdminPortal(container);
                }
            });
        });

        container.querySelectorAll('.suspend-school-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                const schoolId = btn.dataset.id;
                const updateRes = await apiFetch(`${API_BASE_URL}/saas/schools/${schoolId}/update-status`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ status: 'Suspended' })
                });
                if (updateRes.ok) {
                    if (window.showToast) window.showToast("Établissement suspendu.", "warning");
                    renderSuperAdminPortal(container);
                }
            });
        });

    } catch (err) {
        console.error(err);
        container.innerHTML = `<div style="text-align:center; padding:40px; color:var(--danger-color);">Erreur de chargement du portail Super Admin.</div>`;
    }
}
