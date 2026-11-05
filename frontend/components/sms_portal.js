// Director screen: SMS activation, sending follow-up (sent / pending / failed / refused) and retries.

import { fetchSmsOverview, saveSmsSettings, dispatchSms, retrySms } from '../api.js';

const KIND_LABELS = { absence: 'Absence', payment: 'Paiement', bulletin: 'Bulletin', alert: 'Alerte', grade: 'Note', info: 'Information' };
const STATUS = {
    queued: ['En attente', 'var(--warning-color)'],
    sent: ['Envoyé', 'var(--success-color)'],
    failed: ['Échec', 'var(--danger-color)'],
    opted_out: ['Refusé par le parent', 'var(--text-secondary)'],
};

export async function renderSmsPortal(container) {
    container.innerHTML = `<div class="u-text-center u-p-40 loader-container"><div class="loader"></div></div>`;
    const ov = await fetchSmsOverview();
    const st = ov.stats_30_days;

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">SMS & Notifications</h1>
                <div class="view-subtitle">Tous les messages restent visibles dans l'espace des parents. Les plus importants peuvent aussi partir par SMS (crédit Orange).</div>
            </div>
        </div>

        <div class="u-mb-24 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-toggle-on"></i> Envoi par SMS</span></div>
            ${ov.provider_configured ? '' : `<p style="font-size:13px; color:var(--warning-color); margin:0 0 12px;">
                Aucun fournisseur SMS n'est configuré sur le serveur (SMS_PROVIDER). Les messages restent dans l'application tant que ce n'est pas fait.</p>`}
            <label class="u-flex u-gap-10 u-items-center u-fs-base u-pointer">
                <input type="checkbox" id="sms-enabled" ${ov.sms_enabled ? 'checked' : ''}>
                Envoyer par SMS les messages : ${ov.sms_kinds.map(k => KIND_LABELS[k] || k).join(', ')}
            </label>
            <p style="font-size:12px; color:var(--text-secondary); margin:8px 0 0;">Les notes restent uniquement dans l'application. Chaque parent peut refuser les SMS depuis son espace.</p>
        </div>

        <div class="u-mb-24 summary-cards-grid">
            ${[['Envoyés (30 j)', st.sent, 'var(--success-color)'], ['En attente', st.queued, 'var(--warning-color)'],
               ['Échecs', st.failed, 'var(--danger-color)'], ['Refusés par les parents', st.opted_out, 'var(--text-secondary)']]
                .map(([t, v, c]) => `<div class="summary-card"><div class="card-title">${t}</div><div class="card-value" style="color:${c};">${v}</div></div>`).join('')}
        </div>

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-list"></i> Derniers SMS</span>
                <button id="sms-dispatch" class="table-action-btn" ${st.queued ? '' : 'disabled'}><i class="fa-solid fa-paper-plane"></i> Envoyer les SMS en attente</button></div>
            <div class="u-scroll-x"><table class="data-table">
                <thead><tr><th>Date</th><th>Destinataire</th><th>Type</th><th>Message</th><th>Statut</th><th></th></tr></thead>
                <tbody>${ov.recent.length === 0 ? '<tr><td colspan="6" class="u-text-center u-p-16 u-muted">Aucun SMS pour le moment.</td></tr>' :
                    ov.recent.map(n => {
                        const [label, color] = STATUS[n.status] || [n.status, 'inherit'];
                        return `<tr>
                            <td class="u-nowrap">${n.date}</td><td><code>${n.phone}</code></td><td>${KIND_LABELS[n.kind] || n.kind}</td>
                            <td style="font-size:12px; max-width:360px;">${n.text}</td>
                            <td style="color:${color}; font-weight:600;" title="${n.error || ''}">${label}${n.attempts > 1 ? ` (${n.attempts} essais)` : ''}</td>
                            <td>${n.status === 'failed' ? `<button class="table-action-btn sms-retry" data-id="${n.id}">Renvoyer</button>` : ''}</td>
                        </tr>`;
                    }).join('')}
                </tbody></table></div>
        </div>
    `;

    const refresh = () => renderSmsPortal(container);

    container.querySelector('#sms-enabled').addEventListener('change', async (e) => {
        try {
            await saveSmsSettings(e.target.checked);
            window.showToast?.(e.target.checked ? 'Envoi par SMS activé.' : 'Envoi par SMS désactivé.');
        } catch (err) { alert(err.message); e.target.checked = !e.target.checked; }
    });

    container.querySelector('#sms-dispatch').addEventListener('click', async (e) => {
        e.currentTarget.disabled = true;
        try {
            const r = await dispatchSms();
            window.showToast?.(`${r.sent} SMS envoyé(s), ${r.failed} échec(s), ${r.remaining} en attente.`);
            refresh();
        } catch (err) { alert(err.message); }
    });

    container.querySelectorAll('.sms-retry').forEach(btn => btn.addEventListener('click', async () => {
        btn.disabled = true;
        try { await retrySms(btn.dataset.id); refresh(); } catch (err) { alert(err.message); btn.disabled = false; }
    }));
}
