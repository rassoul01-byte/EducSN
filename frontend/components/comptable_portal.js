// "Caisse & Frais": fee plans, Mobile Money confirmations, cash with receipts, balances/arrears, exports.
// Used by the accountant and the director (fee plans can only be edited by the director).

import {
    fetchSummary, fetchStudents, fetchPendingPayments, confirmPayment, triggerAlert,
    fetchFeePlans, saveFeePlan, resetFeePlan, fetchStudentAccount, payCash, openPdf, downloadFile, reconcilePayments,
    fetchPaymentAccounts, savePaymentAccounts, escapeHtml
} from '../api.js';
import { state } from '../app.js';
import { notifyError, refreshView, confirmDialog, loadingHtml } from '../ui_states.js';

const MONTHS = ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre'];
const fcfa = (n) => `${Math.round(n || 0).toLocaleString('fr-FR')} FCFA`;

function statCard(title, value, sub, color, icon) {
    return `
        <div class="summary-card">
            <div class="card-title">${title}</div>
            <div class="card-value" style="color:${color};">${value}</div>
            <div class="card-trend neutral">${sub}</div>
            <div class="card-icon-bg"><i class="fa-solid ${icon}"></i></div>
        </div>`;
}

function planForm(plan, classId, canEdit) {
    const p = plan || { registration_fee: 0, monthly_fee: 0, months: 9, first_month: 10, due_day: 5 };
    const dis = canEdit ? '' : 'disabled';
    const num = (name, label, value, min, max) => `
        <div style="flex:1 1 120px;">
            <label class="phone-input-lbl">${label}</label>
            <input type="number" class="u-w-full u-mt-6 phone-text-field plan-field" data-name="${name}" value="${value}" min="${min}" max="${max}" ${dis}>
        </div>`;
    return `
        <form class="u-flex u-wrap u-gap-12 u-items-end fee-plan-form" data-class="${classId ?? ''}">
            ${num('registration_fee', 'INSCRIPTION (FCFA)', p.registration_fee, 0, 5000000)}
            ${num('monthly_fee', 'MENSUALITÉ (FCFA)', p.monthly_fee, 0, 5000000)}
            ${num('months', 'NOMBRE DE MOIS', p.months, 1, 12)}
            <div style="flex:1 1 130px;">
                <label class="phone-input-lbl">PREMIER MOIS</label>
                <select class="phone-text-field plan-field" data-name="first_month" ${dis} style="width:100%; margin-top:6px; background:var(--bg-primary); color:var(--text-primary);">
                    ${MONTHS.slice(1).map((m, i) => `<option value="${i + 1}" ${i + 1 === p.first_month ? 'selected' : ''}>${m}</option>`).join('')}
                </select>
            </div>
            ${num('due_day', 'JOUR LIMITE', p.due_day, 1, 28)}
            ${canEdit ? '<button type="submit" class="save-section-btn" style="height:42px;">Enregistrer</button>' : ''}
        </form>`;
}

function accountModal(student, acc) {
    document.getElementById('account-modal')?.remove();
    const modal = document.createElement('div');
    modal.id = 'account-modal';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.style.cssText = 'position:fixed; inset:0; background:rgba(0,0,0,0.55); z-index:99999; display:flex; align-items:center; justify-content:center; padding:16px;';
    modal.innerHTML = `
        <div style="background:var(--card-bg); color:var(--text-primary); width:100%; max-width:760px; max-height:90vh; overflow-y:auto; border-radius:18px; border:1px solid var(--border-color); padding:24px;">
            <div class="u-flex u-justify-between u-items-center u-mb-12">
                <h2 style="font-size:19px; font-weight:800; margin:0;" id="account-title"></h2>
                <button class="table-action-btn" id="account-close">Fermer</button>
            </div>
            <p style="font-size:13px; color:var(--text-secondary); margin:0 0 12px;">
                ${acc.school_year} · Dû ${fcfa(acc.total_due)} · Payé ${fcfa(acc.paid)} · Reste ${fcfa(acc.balance)}
                ${acc.overdue_amount ? ` · <strong class="u-danger">${fcfa(acc.overdue_amount)} en retard</strong>` : ' · à jour'}
                ${acc.pending ? ` · ${fcfa(acc.pending)} en attente de confirmation` : ''}
            </p>
            <h3 style="font-size:14px; margin:14px 0 6px;">Échéancier</h3>
            <div class="u-scroll-x"><table class="data-table"><thead><tr><th>Échéance</th><th>Date limite</th><th>Montant</th><th>Payé</th><th>Statut</th></tr></thead>
                <tbody>${acc.schedule.map(i => `
                    <tr><td>${i.label}</td><td>${new Date(i.due_date).toLocaleDateString('fr-FR')}</td><td>${fcfa(i.amount)}</td><td>${fcfa(i.paid)}</td>
                        <td style="color:${i.status === 'Payé' ? 'var(--success-color)' : i.overdue ? 'var(--danger-color)' : 'var(--text-secondary)'};">${i.status === 'Payé' ? 'Payé' : i.overdue ? 'En retard' : i.status === 'Partiel' ? 'Partiel' : 'À venir'}</td></tr>`).join('')}
                </tbody></table></div>
            <h3 style="font-size:14px; margin:18px 0 6px;">Paiements</h3>
            <div class="u-scroll-x"><table class="data-table"><thead><tr><th>Date</th><th>Montant</th><th>Mode</th><th>Statut</th><th>Reçu</th></tr></thead>
                <tbody>${acc.transactions.length === 0 ? '<tr><td colspan="5" class="u-text-center u-muted">Aucun paiement</td></tr>' :
                    acc.transactions.map(t => `
                    <tr><td>${t.date || ''}</td><td>${fcfa(t.amount)}</td><td>${t.method === 'Cash' ? 'Espèces' : (t.method || '')}</td><td>${t.status}</td>
                        <td>${t.receipt_number ? `<button class="table-action-btn receipt-btn" data-id="${t.id}" data-receipt="${t.receipt_number}"><i class="fa-solid fa-file-pdf"></i> ${t.receipt_number}</button>` : '-'}</td></tr>`).join('')}
                </tbody></table></div>
        </div>`;
    // The name may come back decoded from a data- attribute: written as text, never as HTML
    modal.querySelector('#account-title').textContent = `Compte scolarité - ${student.name}`;
    modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
    document.body.append(modal);
    modal.querySelector('#account-close').addEventListener('click', () => modal.remove());
    modal.querySelectorAll('.receipt-btn').forEach(btn => btn.addEventListener('click', () => {
        openPdf(`/payments/${btn.dataset.id}/receipt.pdf`, `recu_${btn.dataset.receipt}.pdf`).catch(err => notifyError(err));
    }));
}

export async function renderComptablePortal(container) {
    container.innerHTML = loadingHtml();
    const canEditPlans = state.role === 'director';
    const [summary, students, pending, plans] = await Promise.all([fetchSummary(), fetchStudents(), fetchPendingPayments(), fetchFeePlans()]);
    const debtors = students.filter(s => s.balance > 0).sort((a, b) => b.overdue_amount - a.overdue_amount || b.balance - a.balance);

    const accounts = canEditPlans ? await fetchPaymentAccounts() : null;

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Caisse & Frais de scolarité</h1>
                <div class="view-subtitle">Année ${plans.school_year} · seuls les montants réellement encaissés sont comptés</div>
            </div>
            <div class="u-flex u-gap-10 u-wrap">
                <button id="export-balances" class="table-action-btn"><i class="fa-solid fa-file-csv"></i> Soldes par élève (Excel)</button>
                <button id="export-journal" class="table-action-btn"><i class="fa-solid fa-file-csv"></i> Journal des encaissements (Excel)</button>
            </div>
        </div>

        <div class="u-mb-28 summary-cards-grid">
            ${statCard('Encaissé', fcfa(summary.total_collected), `sur ${fcfa(summary.total_expected)} dus pour l'année`, 'var(--accent-color)', 'fa-sack-dollar')}
            ${statCard('Taux de recouvrement', summary.recovery_rate === null ? '—' : `${summary.recovery_rate}%`, `Exigible à date : ${fcfa(summary.due_to_date)}`, 'var(--success-color)', 'fa-chart-line')}
            ${statCard('En retard', fcfa(summary.total_overdue), `${summary.students_overdue} élève(s) concerné(s)`, 'var(--danger-color)', 'fa-triangle-exclamation')}
        </div>

        ${accounts ? `
        <form id="payment-accounts-form" class="u-mb-28 profile-section-card">
            <h3 class="u-fs-base-plus u-fw-bold u-mb-8"><i class="u-accent fa-solid fa-mobile-screen-button"></i> Numéros de réception des paiements</h3>
            <p class="u-fs-sm u-muted u-mb-12">Les parents voient ces numéros pour envoyer la scolarité. Vérifiez-les bien : l'argent part sur ces comptes. Sans paiement en ligne ni numéro, les parents sont invités à régler au secrétariat.</p>
            <div class="u-flex u-wrap u-gap-12 u-mb-12">
                <div class="u-flex-1"><label class="form-label u-mb-6" for="account-wave">Wave</label>
                    <input id="account-wave" type="tel" class="u-w-full phone-text-field" value="${escapeHtml(accounts.wave_phone || '')}" placeholder="77 000 00 00"></div>
                <div class="u-flex-1"><label class="form-label u-mb-6" for="account-om">Orange Money</label>
                    <input id="account-om" type="tel" class="u-w-full phone-text-field" value="${escapeHtml(accounts.orange_money_phone || '')}" placeholder="77 000 00 00"></div>
            </div>
            <button type="submit" class="save-section-btn">Enregistrer les numéros</button>
        </form>` : ''}

        <div class="u-mb-28 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-hourglass-half"></i> Paiements Mobile Money à confirmer (${pending.length})</span>
                <button id="reconcile-btn" class="table-action-btn" title="Interroge l'opérateur pour les paiements en ligne en attente"><i class="fa-solid fa-rotate"></i> Vérifier auprès de l'opérateur</button></div>
            <p style="font-size:13px; color:var(--text-secondary); margin:0 0 14px;">Comparez l'ID de transaction et le montant avec le SMS reçu sur le numéro Wave / Orange Money de l'établissement avant de confirmer. Un reçu est alors émis au parent.</p>
            <div class="u-scroll-x"><table class="data-table">
                <thead><tr><th>ID de transaction</th><th>Élève</th><th>Montant</th><th>Moyen · payeur</th><th>Date</th><th class="u-text-right">Actions</th></tr></thead>
                <tbody>${pending.length === 0 ? '<tr><td colspan="6" class="u-text-center u-p-16 u-muted">Aucune demande en attente.</td></tr>' :
                    pending.map(p => `
                    <tr><td><code class="u-fw-bold">${p.operator_ref || p.reference}</code></td><td><strong>${p.student_name}</strong></td><td>${fcfa(p.amount)}</td><td>${p.method}${p.payer_phone ? `<div class="u-fs-xs u-muted">${p.payer_phone}</div>` : ''}</td><td>${p.date || ''}</td>
                        <td class="u-text-right"><div class="u-flex u-gap-8 u-justify-end">
                            <button class="table-action-btn confirm-payment-btn" data-ref="${p.reference}" data-approved="true" style="color:var(--success-color); border-color:var(--success-color);"><i class="fa-solid fa-check"></i> Fonds reçus</button>
                            <button class="table-action-btn confirm-payment-btn" data-ref="${p.reference}" data-approved="false" style="color:var(--danger-color); border-color:var(--danger-color);"><i class="fa-solid fa-xmark"></i> Rejeter</button>
                        </div></td></tr>`).join('')}
                </tbody></table></div>
        </div>

        <div class="u-mb-28 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-money-bill-wave"></i> Encaissement en espèces</span></div>
            <form id="cash-form" class="form-row">
                <div style="flex:2 1 240px;">
                    <label class="phone-input-lbl" for="cash-student">ÉLÈVE</label>
                    <select id="cash-student" class="phone-text-field" required style="width:100%; margin-top:6px; background:var(--bg-primary); color:var(--text-primary);">
                        <option value="">-- Choisir un élève --</option>
                        ${students.map(s => `<option value="${s.id}">${s.name} (${s.class_name}) - reste ${fcfa(s.balance)}</option>`).join('')}
                    </select>
                </div>
                <div style="flex:1 1 140px;">
                    <label class="phone-input-lbl" for="cash-amount">MONTANT REÇU (FCFA)</label>
                    <input id="cash-amount" type="number" min="1" step="1" required class="u-w-full u-mt-6 phone-text-field" placeholder="Ex : 15000">
                </div>
                <div style="flex:2 1 200px;">
                    <label class="phone-input-lbl" for="cash-note">OBJET (FACULTATIF)</label>
                    <input id="cash-note" maxlength="200" class="u-w-full u-mt-6 phone-text-field" placeholder="Ex : Mensualité novembre">
                </div>
                <button type="submit" class="save-section-btn" style="height:44px;">Encaisser et émettre le reçu</button>
            </form>
        </div>

        <div class="u-mb-28 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-list-check"></i> Reste à recouvrer (${debtors.length} élève(s))</span></div>
            <div class="u-scroll-x"><table class="data-table">
                <thead><tr><th>Élève</th><th>Classe</th><th>Reste (année)</th><th>En retard</th><th class="u-text-right">Actions</th></tr></thead>
                <tbody>${debtors.length === 0 ? '<tr><td colspan="5" class="u-text-center u-p-16 u-success">Tous les élèves ont soldé leur scolarité.</td></tr>' :
                    debtors.map(s => `
                    <tr><td><strong>${s.name}</strong><div class="u-fs-xs u-muted">${s.student_number || ''}</div></td>
                        <td>${s.class_name}</td><td>${fcfa(s.balance)}</td>
                        <td>${s.overdue_amount ? `<span class="status-badge unpaid">${fcfa(s.overdue_amount)}</span>` : '<span class="status-badge paid">À jour</span>'}</td>
                        <td class="u-text-right"><div class="u-flex u-gap-8 u-justify-end u-wrap">
                            <button class="table-action-btn account-btn" data-id="${s.id}" data-name="${s.name}">Compte</button>
                            ${s.overdue_amount ? `<button class="table-action-btn relance-btn" data-id="${s.id}" data-name="${s.name}" data-amount="${s.overdue_amount}" style="color:var(--warning-color); border-color:var(--warning-color);"><i class="fa-solid fa-paper-plane"></i> Relancer</button>` : ''}
                        </div></td></tr>`).join('')}
                </tbody></table></div>
        </div>

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-sliders"></i> Grilles de frais ${plans.school_year}</span></div>
            <p style="font-size:13px; color:var(--text-secondary); margin:0 0 12px;">
                L'échéancier de chaque élève est calculé à partir de la grille de sa classe, ou de la grille par défaut de l'établissement.
                ${canEditPlans ? '' : '<br><strong>Seul le directeur peut modifier les grilles.</strong>'}
            </p>
            <h3 style="font-size:14px; margin:8px 0;">Grille par défaut ${plans.default_plan ? `(total ${fcfa(plans.default_plan.total)})` : '(non définie : scolarité annuelle par défaut)'}</h3>
            ${planForm(plans.default_plan, null, canEditPlans)}
            <h3 style="font-size:14px; margin:20px 0 8px;">Par classe</h3>
            <div class="u-scroll-x"><table class="data-table">
                <thead><tr><th>Classe</th><th>Grille appliquée</th><th>Total annuel</th>${canEditPlans ? '<th class="u-text-right">Actions</th>' : ''}</tr></thead>
                <tbody>${plans.classes.map(c => `
                    <tr><td><strong>${c.class_name}</strong></td>
                        <td>${c.uses_default ? 'Grille par défaut' : `Spécifique : ${fcfa(c.own_plan.registration_fee)} + ${c.own_plan.months} × ${fcfa(c.own_plan.monthly_fee)}`}</td>
                        <td>${fcfa(c.total)}</td>
                        ${canEditPlans ? `<td class="u-text-right"><div class="u-flex u-gap-8 u-justify-end">
                            <button class="table-action-btn edit-class-plan" data-class="${c.class_id}">Définir</button>
                            ${c.uses_default ? '' : `<button class="table-action-btn reset-class-plan" data-class="${c.class_id}">Revenir au défaut</button>`}
                        </div></td>` : ''}</tr>
                    ${canEditPlans ? `<tr class="class-plan-row" data-class="${c.class_id}" style="display:none;"><td colspan="4">${planForm(c.own_plan || plans.default_plan, c.class_id, true)}</td></tr>` : ''}`).join('')}
                </tbody></table></div>
        </div>
    `;

    const refresh = () => refreshView(container);

    container.querySelector('#payment-accounts-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = e.currentTarget.querySelector('button[type=submit]');
        btn.disabled = true;
        try {
            const saved = await savePaymentAccounts({
                wave_phone: container.querySelector('#account-wave').value,
                orange_money_phone: container.querySelector('#account-om').value,
            });
            container.querySelector('#account-wave').value = saved.wave_phone || '';
            container.querySelector('#account-om').value = saved.orange_money_phone || '';
            window.showToast?.('Numéros de paiement enregistrés.');
        } catch (err) {
            notifyError(err);
        } finally {
            btn.disabled = false;
        }
    });

    container.querySelector('#export-balances').addEventListener('click', () =>
        downloadFile('/finance/export/balances.csv', `soldes_scolarite_${plans.school_year.replace(/\s/g, '')}.csv`).catch(err => notifyError(err)));
    container.querySelector('#export-journal').addEventListener('click', () =>
        downloadFile('/finance/export/transactions.csv', 'journal_encaissements.csv').catch(err => notifyError(err)));

    container.querySelector('#reconcile-btn').addEventListener('click', async (e) => {
        const btn = e.currentTarget;
        btn.disabled = true;
        try {
            const r = await reconcilePayments();
            window.showToast?.(r.checked === 0 ? 'Aucun paiement en ligne en attente.'
                : `${r.checked} vérifié(s) : ${r.confirmed} confirmé(s), ${r.rejected} rejeté(s), ${r.still_pending} toujours en attente.`);
            refresh();
        } catch (err) { notifyError(err); btn.disabled = false; }
    });

    container.querySelectorAll('.confirm-payment-btn').forEach(btn => btn.addEventListener('click', async () => {
        const approved = btn.dataset.approved === 'true';
        if (!await confirmDialog(approved
            ? { title: 'Avez-vous reçu ces fonds ?', message: "Le SMS reçu doit porter le même ID de transaction et le même montant. Un reçu sera émis au parent.", confirmLabel: 'Confirmer la réception' }
            : { title: 'Rejeter cette demande ?', message: 'Le parent sera prévenu.', confirmLabel: 'Rejeter', danger: true })) return;
        btn.disabled = true;
        try {
            const res = await confirmPayment(btn.dataset.ref, approved);
            window.showToast?.(approved ? `Paiement confirmé - reçu ${res.receipt_number}.` : 'Demande rejetée.');
            refresh();
        } catch (e) { notifyError(e); btn.disabled = false; }
    }));

    container.querySelector('#cash-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const studentId = parseInt(container.querySelector('#cash-student').value, 10);
        const amount = parseInt(container.querySelector('#cash-amount').value, 10);
        const note = container.querySelector('#cash-note').value.trim() || null;
        if (!studentId || !(amount > 0)) { notifyError('Choisissez un élève et un montant valide.'); return; }
        const btn = e.submitter;
        if (btn) btn.disabled = true;
        try {
            const res = await payCash({ student_id: studentId, amount, note });
            window.showToast?.(res.message);
            await openPdf(`/payments/${res.payment_id}/receipt.pdf`, `recu_${res.receipt_number}.pdf`).catch(() => {});
            refresh();
        } catch (err) { notifyError(err); if (btn) btn.disabled = false; }
    });

    container.querySelectorAll('.account-btn').forEach(btn => btn.addEventListener('click', async () => {
        try { accountModal({ name: btn.dataset.name }, await fetchStudentAccount(btn.dataset.id)); } catch (e) { notifyError(e); }
    }));

    container.querySelectorAll('.relance-btn').forEach(btn => btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
            await triggerAlert({
                student_id: parseInt(btn.dataset.id, 10),
                message: `RAPPEL SCOLARITÉ : ${fcfa(btn.dataset.amount)} restent dus pour ${btn.dataset.name}. Merci de régulariser via Wave, Orange Money ou au secrétariat.`
            });
            btn.innerHTML = '✓ Relancé';
        } catch (e) { notifyError(e); btn.disabled = false; }
    }));

    container.querySelectorAll('.fee-plan-form').forEach(form => form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const payload = { class_id: form.dataset.class ? parseInt(form.dataset.class, 10) : null };
        form.querySelectorAll('.plan-field').forEach(f => { payload[f.dataset.name] = parseInt(f.value, 10) || 0; });
        try {
            await saveFeePlan(payload);
            window.showToast?.('Grille de frais enregistrée.');
            refresh();
        } catch (err) { notifyError(err); }
    }));

    container.querySelectorAll('.edit-class-plan').forEach(btn => btn.addEventListener('click', () => {
        const row = container.querySelector(`.class-plan-row[data-class="${btn.dataset.class}"]`);
        row.style.display = row.style.display === 'none' ? '' : 'none';
    }));

    container.querySelectorAll('.reset-class-plan').forEach(btn => btn.addEventListener('click', async () => {
        if (!await confirmDialog({ title: 'Revenir à la grille par défaut ?', message: 'Cette classe reprendra les frais de la grille par défaut.', confirmLabel: 'Revenir à la grille' })) return;
        try { await resetFeePlan(btn.dataset.class); refresh(); } catch (err) { notifyError(err); }
    }));
}
