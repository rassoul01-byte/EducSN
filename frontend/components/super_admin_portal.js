// SaaS super-admin console: schools, subscriptions, payments to verify, alerts.

import { API_BASE_URL, apiFetch, errorFromResponse, fetchSaasInvoices, decideSaasInvoice, updateSchoolStatus, formatDateFr, createDirectorCode, deleteSaasSchool } from '../api.js';
import { notifyError, refreshView, confirmDialog, loadingHtml, errorHtml } from '../ui_states.js';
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
    container.innerHTML = loadingHtml();

    try {
        const [schoolsRes, notifRes, pending] = await Promise.all([
            apiFetch(`${API_BASE_URL}/saas/schools`),
            apiFetch(`${API_BASE_URL}/notifications/me`),
            fetchSaasInvoices('En attente'),
        ]);
        if (!schoolsRes.ok) throw await errorFromResponse(schoolsRes, 'Impossible de charger les établissements.');
        const schools = await schoolsRes.json();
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

            <div class="u-mb-24 summary-cards-grid">
                ${card('Établissements', schools.length, `${paying} payants · ${count('Trial')} en essai`, 'var(--accent-color)')}
                ${card('Revenu mensuel récurrent', money(mrr), 'Écoles payantes à jour ou en délai de grâce', '#16a34a')}
                ${card('À surveiller', count('Past_Due') + count('Expired'), `${count('Past_Due')} en grâce · ${count('Expired')} en lecture seule`, 'var(--warning-color)')}
                ${card('Élèves hébergés', totalStudents, `${count('Suspended')} école(s) suspendue(s)`)}
            </div>

            <div class="u-mb-24 profile-section-card">
                <div class="section-card-title"><span><i class="fa-solid fa-money-check-dollar"></i> Paiements à vérifier</span>
                    <span class="u-fs-sm u-fw-bold badge">${pending.length}</span></div>
                ${pending.length === 0 ? '<p class="u-fs-md u-muted">Aucun paiement en attente.</p>' : `
                <p style="font-size:12px; color:var(--text-secondary); margin:0 0 12px;">Ouvrez le SMS reçu sur votre téléphone Wave / Orange Money : l'ID de transaction et le montant doivent être identiques. Confirmer prolonge l'abonnement et prévient le directeur.</p>
                <div class="u-scroll-x"><table class="u-fs-md data-table">
                    <thead><tr><th>Date</th><th>Établissement</th><th>Forfait</th><th>Montant</th><th>ID de transaction</th><th>Opérateur · payeur</th><th></th></tr></thead>
                    <tbody>${pending.map(i => `<tr>
                        <td class="u-nowrap">${i.date}</td><td><strong>${i.school_name}</strong></td>
                        <td>${i.plan_name} · ${i.months} mois</td><td><strong>${money(i.amount)}</strong></td>
                        <td><code class="u-fw-bold">${i.operator_ref || '—'}</code></td>
                        <td>${i.method}<div class="u-fs-xs u-muted">${i.payer_phone || ''}</div></td>
                        <td class="u-nowrap u-text-right">
                            <button class="table-action-btn inv-decide" data-id="${i.id}" data-approved="1" style="background:var(--accent-color); color:var(--on-accent); border:none;">Confirmer</button>
                            <button class="table-action-btn inv-decide" data-id="${i.id}" data-approved="0">Rejeter</button>
                        </td></tr>`).join('')}</tbody>
                </table></div>`}
            </div>

            <div class="u-items-start parent-dashboard-grid">
                <div class="u-flex-2 profile-section-card">
                    <div class="section-card-title"><span><i class="fa-solid fa-list-check"></i> Établissements</span></div>
                    <div class="u-scroll-x">
                        <table class="u-fs-md data-table">
                            <thead><tr><th>Établissement</th><th>Directeur</th><th>Forfait</th><th>Statut</th><th>Échéance</th><th>Élèves</th><th></th></tr></thead>
                            <tbody>
                                ${schools.length === 0 ? '<tr><td colspan="7" class="u-text-center u-p-20">Aucun établissement inscrit.</td></tr>'
                                : schools.map(s => {
                                    const [bg, fg] = STATUS_STYLE[s.status] || ['#f1f5f9', '#334155'];
                                    return `<tr>
                                        <td><strong>${s.name}</strong><div class="u-fs-xs u-muted">${s.address || ''}</div></td>
                                        <td>${s.director_name}<div class="u-fs-xs u-muted">${s.director_phone}</div></td>
                                        <td>${s.plan_name}</td>
                                        <td><span class="badge" style="background:${bg}; color:${fg}; font-size:11px; font-weight:700; padding:3px 8px; border-radius:6px;">${s.status_label}</span></td>
                                        <td class="u-nowrap">${s.expires_at ? formatDateFr(s.expires_at) : '—'}</td>
                                        <td><strong>${s.student_count}</strong> / ${s.student_limit}</td>
                                        <td class="u-text-right u-nowrap">
                                            <button class="table-action-btn director-code" data-id="${s.id}">Code directeur</button>
                                            ${s.status === 'Suspended'
                                                ? `<button class="table-action-btn school-status" data-id="${s.id}" data-status="Active">Réactiver</button>`
                                                : `<button class="u-danger table-action-btn school-status" data-id="${s.id}" data-status="Suspended">Suspendre</button>`}
                                            <button class="u-danger table-action-btn school-delete" data-id="${s.id}" data-name="${s.name}" title="Supprimer l'établissement et toutes ses données"><i class="fa-solid fa-trash" aria-hidden="true"></i><span class="sr-only">Supprimer ${s.name}</span></button>
                                        </td></tr>`;
                                }).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>

                <div class="u-flex-1 profile-section-card">
                    <div class="section-card-title"><span><i class="fa-solid fa-bell"></i> Alertes</span></div>
                    <div style="display:flex; flex-direction:column; gap:12px; max-height:450px; overflow-y:auto;">
                        ${notifications.length === 0 ? '<div class="empty-cell u-fs-md">Aucune alerte.</div>'
                        : notifications.map(n => `
                            <div style="background:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:12px 14px; font-size:12px; line-height:1.5;">
                                <div class="u-muted u-fs-xs u-mb-4">${n.date}</div>
                                <div class="u-pre-line">${n.text}</div>
                            </div>`).join('')}
                    </div>
                </div>
            </div>
        `;

        const refresh = () => refreshView(container);

        container.querySelectorAll('.inv-decide').forEach(btn => btn.addEventListener('click', async () => {
            const approved = btn.dataset.approved === '1';
            if (!await confirmDialog(approved
                ? { title: 'Confirmer la réception de ce paiement ?', confirmLabel: 'Confirmer la réception' }
                : { title: 'Rejeter ce paiement ?', confirmLabel: 'Rejeter', danger: true })) return;
            btn.disabled = true;
            try {
                await decideSaasInvoice(btn.dataset.id, approved);
                window.showToast?.(approved ? 'Paiement confirmé, abonnement prolongé.' : 'Paiement rejeté.');
                refresh();
            } catch (err) { notifyError(err); btn.disabled = false; }
        }));

        // A director who lost their password: a one-time code, read out to them (never sent by the page)
        container.querySelectorAll('.director-code').forEach(btn => btn.addEventListener('click', async () => {
            if (!await confirmDialog({ title: 'Nouveau code pour le directeur ?',
                message: "Son code précédent ne fonctionnera plus. Vérifiez son identité avant de lui transmettre le nouveau.",
                confirmLabel: 'Générer le code' })) return;
            btn.disabled = true;
            try {
                const r = await createDirectorCode(btn.dataset.id);
                await confirmDialog({
                    title: `Code d'activation : ${r.activation_code}`,
                    message: `Identifiant : ${r.identifier}. Valable ${r.expires_in_days} jours, une seule fois. `
                        + "Le directeur l'utilise dans « Activer mon compte » pour choisir un nouveau mot de passe.",
                    confirmLabel: "J'ai transmis le code", cancelLabel: 'Fermer',
                });
            } catch (err) { notifyError(err); } finally { btn.disabled = false; }
        }));

        container.querySelectorAll('.school-status').forEach(btn => btn.addEventListener('click', async () => {
            const suspend = btn.dataset.status === 'Suspended';
            if (suspend && !await confirmDialog({ title: 'Suspendre cet établissement ?', message: "Plus personne ne pourra s'y connecter.", confirmLabel: 'Suspendre', danger: true })) return;
            btn.disabled = true;
            try {
                await updateSchoolStatus(btn.dataset.id, { status: btn.dataset.status });
                window.showToast?.(suspend ? 'Établissement suspendu.' : 'Établissement réactivé.');
                refresh();
            } catch (err) { notifyError(err); btn.disabled = false; }
        }));
        // Demo or test school, school that left: everything goes, after typing its exact name
        container.querySelectorAll('.school-delete').forEach(btn => btn.addEventListener('click', async () => {
            const name = btn.dataset.name;
            if (!await confirmDialog({
                title: `Supprimer « ${name} » ?`,
                message: "Élèves, notes, paiements, comptes et historique de cet établissement seront effacés définitivement. Cette action est irréversible.",
                confirmLabel: 'Supprimer définitivement', danger: true,
                requireText: name, requireLabel: "Pour confirmer, tapez le nom exact de l'établissement",
            })) return;
            btn.disabled = true;
            try {
                const r = await deleteSaasSchool(btn.dataset.id, name);
                window.showToast?.(`« ${r.name} » a été supprimé.`);
                refresh();
            } catch (err) { notifyError(err); btn.disabled = false; }
        }));
    } catch (err) {
        if (err?.name !== 'ApiError') console.error(err);
        container.innerHTML = errorHtml(err);
        container.querySelector('#state-retry')?.addEventListener('click', () => refreshView(container));
    }
}
