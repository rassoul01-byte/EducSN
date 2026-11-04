// SaaS super-admin console: schools, subscriptions, payments to verify, alerts.

import { API_BASE_URL, apiFetch, fetchSaasInvoices, decideSaasInvoice, updateSchoolStatus, formatDateFr } from '../api.js';
import { money } from './subscription_portal.js';

const STATUS_STYLE = {
    Active: ['#dcfce7', '#15803d'], Trial: ['#e0f2fe', '#0369a1'], Past_Due: ['#fef3c7', '#b45309'],
    Expired: ['#fee2e2', '#b91c1c'], Suspended: ['#fee2e2', '#b91c1c'],
};

function card(title, value, sub, color = 'inherit') {
    return `<div class="summary-card"><div class="card-title">${title}</div>
        <div class="card-value" style="color:${color};">${value}</div>
        <div class="card-trend neutral">${sub}</div></div>`;
}

export async function renderSuperAdminPortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;

    try {
        const [schoolsRes, notifRes, pending] = await Promise.all([
            apiFetch(`${API_BASE_URL}/saas/schools`),
            apiFetch(`${API_BASE_URL}/notifications/me`),
            fetchSaasInvoices('En attente'),
        ]);
        const schools = schoolsRes.ok ? await schoolsRes.json() : [];
        const notifications = notifRes.ok ? await notifRes.json() : [];

        const count = (st) => schools.filter(s => s.status === st).length;
        const mrr = schools.reduce((sum, s) => sum + (s.monthly_value || 0), 0);
        const paying = schools.filter(s => s.monthly_value > 0).length;
        const totalStudents = schools.reduce((sum, s) => sum + s.student_count, 0);

        container.innerHTML = `
            <div class="view-title-container">
                <div>
                    <h1 class="view-title"><i class="fa-solid fa-crown" style="color:#d97706;"></i> Console EducSN</h1>
                    <div class="view-subtitle">Établissements, abonnements et paiements à vérifier</div>
                </div>
            </div>

            <div class="summary-cards-grid" style="margin-bottom:24px;">
                ${card('Établissements', schools.length, `${paying} payants · ${count('Trial')} en essai`, 'var(--accent-color)')}
                ${card('Revenu mensuel récurrent', money(mrr), 'Écoles payantes à jour ou en délai de grâce', '#16a34a')}
                ${card('À surveiller', count('Past_Due') + count('Expired'), `${count('Past_Due')} en grâce · ${count('Expired')} en lecture seule`, 'var(--warning-color)')}
                ${card('Élèves hébergés', totalStudents, `${count('Suspended')} école(s) suspendue(s)`)}
            </div>

            <div class="profile-section-card" style="margin-bottom:24px;">
                <div class="section-card-title"><span><i class="fa-solid fa-money-check-dollar"></i> Paiements à vérifier</span>
                    <span class="badge" style="font-size:12px; font-weight:700;">${pending.length}</span></div>
                ${pending.length === 0 ? '<p style="font-size:13px; color:var(--text-secondary);">Aucun paiement en attente.</p>' : `
                <p style="font-size:12px; color:var(--text-secondary); margin:0 0 12px;">Vérifiez la réception sur le compte marchand (montant et référence) avant de confirmer : l'abonnement est alors prolongé automatiquement.</p>
                <div style="overflow-x:auto;"><table class="data-table" style="font-size:13px;">
                    <thead><tr><th>Date</th><th>Établissement</th><th>Forfait</th><th>Montant</th><th>Opérateur · payeur</th><th>Référence</th><th></th></tr></thead>
                    <tbody>${pending.map(i => `<tr>
                        <td style="white-space:nowrap;">${i.date}</td><td><strong>${i.school_name}</strong></td>
                        <td>${i.plan_name} · ${i.months} mois</td><td><strong>${money(i.amount)}</strong></td>
                        <td>${i.method} · <code>${i.payer_phone || ''}</code></td><td><code>${i.reference}</code></td>
                        <td style="white-space:nowrap; text-align:right;">
                            <button class="table-action-btn inv-decide" data-id="${i.id}" data-approved="1" style="background:#16a34a; color:white; border:none;">Confirmer</button>
                            <button class="table-action-btn inv-decide" data-id="${i.id}" data-approved="0">Rejeter</button>
                        </td></tr>`).join('')}</tbody>
                </table></div>`}
            </div>

            <div class="parent-dashboard-grid" style="align-items:flex-start;">
                <div class="profile-section-card" style="flex:2;">
                    <div class="section-card-title"><span><i class="fa-solid fa-list-check"></i> Établissements</span></div>
                    <div style="overflow-x:auto;">
                        <table class="data-table" style="font-size:13px;">
                            <thead><tr><th>Établissement</th><th>Directeur</th><th>Forfait</th><th>Statut</th><th>Échéance</th><th>Élèves</th><th></th></tr></thead>
                            <tbody>
                                ${schools.length === 0 ? '<tr><td colspan="7" style="text-align:center; padding:20px;">Aucun établissement inscrit.</td></tr>'
                                : schools.map(s => {
                                    const [bg, fg] = STATUS_STYLE[s.status] || ['#f1f5f9', '#334155'];
                                    return `<tr>
                                        <td><strong>${s.name}</strong><div style="font-size:11px; color:var(--text-secondary);">${s.address || ''}</div></td>
                                        <td>${s.director_name}<div style="font-size:11px; color:var(--text-secondary);">${s.director_phone}</div></td>
                                        <td>${s.plan_name}</td>
                                        <td><span class="badge" style="background:${bg}; color:${fg}; font-size:11px; font-weight:700; padding:3px 8px; border-radius:6px;">${s.status_label}</span></td>
                                        <td style="white-space:nowrap;">${s.expires_at ? formatDateFr(s.expires_at) : '—'}</td>
                                        <td><strong>${s.student_count}</strong> / ${s.student_limit}</td>
                                        <td style="text-align:right; white-space:nowrap;">
                                            ${s.status === 'Suspended'
                                                ? `<button class="table-action-btn school-status" data-id="${s.id}" data-status="Active">Réactiver</button>`
                                                : `<button class="table-action-btn school-status" data-id="${s.id}" data-status="Suspended" style="color:var(--danger-color);">Suspendre</button>`}
                                        </td></tr>`;
                                }).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>

                <div class="profile-section-card" style="flex:1;">
                    <div class="section-card-title"><span><i class="fa-solid fa-bell"></i> Alertes</span></div>
                    <div style="display:flex; flex-direction:column; gap:12px; max-height:450px; overflow-y:auto;">
                        ${notifications.length === 0 ? '<div style="text-align:center; color:var(--text-secondary); padding:20px; font-size:13px;">Aucune alerte.</div>'
                        : notifications.map(n => `
                            <div style="background:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:12px 14px; font-size:12px; line-height:1.5;">
                                <div style="color:var(--text-secondary); font-size:11px; margin-bottom:4px;">${n.date}</div>
                                <div style="white-space:pre-line;">${n.text}</div>
                            </div>`).join('')}
                    </div>
                </div>
            </div>
        `;

        const refresh = () => renderSuperAdminPortal(container);

        container.querySelectorAll('.inv-decide').forEach(btn => btn.addEventListener('click', async () => {
            const approved = btn.dataset.approved === '1';
            if (!confirm(approved ? 'Confirmer la réception de ce paiement ?' : 'Rejeter ce paiement ?')) return;
            btn.disabled = true;
            try {
                await decideSaasInvoice(btn.dataset.id, approved);
                window.showToast?.(approved ? 'Paiement confirmé, abonnement prolongé.' : 'Paiement rejeté.');
                refresh();
            } catch (err) { alert(err.message); btn.disabled = false; }
        }));

        container.querySelectorAll('.school-status').forEach(btn => btn.addEventListener('click', async () => {
            const suspend = btn.dataset.status === 'Suspended';
            if (suspend && !confirm("Suspendre cet établissement ? Plus personne ne pourra s'y connecter.")) return;
            btn.disabled = true;
            try {
                await updateSchoolStatus(btn.dataset.id, { status: btn.dataset.status });
                window.showToast?.(suspend ? 'Établissement suspendu.' : 'Établissement réactivé.');
                refresh();
            } catch (err) { alert(err.message); btn.disabled = false; }
        }));
    } catch (err) {
        console.error(err);
        container.innerHTML = `<div style="text-align:center; padding:40px; color:var(--danger-color);">Erreur de chargement de la console.</div>`;
    }
}
