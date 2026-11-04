// "Mon abonnement" (director) and the expiry banner shown to the school staff.
// Prices, limits and durations come from GET /api/plans: never hard-code them here.

import { fetchPlans, fetchSubscription, subscriptionCheckout, formatDateFr } from '../api.js';

export const money = (n) => (n === null || n === undefined) ? 'Sur devis' : `${Number(n).toLocaleString('fr-FR')} FCFA`;

const STATUS_COLORS = {
    Trial: 'var(--accent-color)', Active: 'var(--success-color)', Past_Due: 'var(--warning-color)',
    Expired: 'var(--danger-color)', Suspended: 'var(--danger-color)',
};
const LABEL = 'display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:4px;';
const INPUT = 'padding:8px 12px; font-size:13px;';

/** Banner text for the staff, or '' when nothing needs attention. */
export function subscriptionBannerHtml(sub, role) {
    if (!sub) return '';
    const renew = role === 'director'
        ? ' <a href="#" data-goto="director-pricing" style="color:inherit; font-weight:700; text-decoration:underline;">Renouveler maintenant</a>'
        : ' Prévenez la direction.';
    const until = sub.expires_at ? formatDateFr(sub.expires_at) : '';
    if (sub.status === 'Expired') {
        return { tone: 'danger', html: `<strong>Abonnement expiré :</strong> l'établissement est en lecture seule (consultation possible, plus aucune saisie).${renew}` };
    }
    if (sub.status === 'Past_Due') {
        return { tone: 'warning', html: `<strong>Abonnement expiré le ${until}.</strong> Passage en lecture seule le ${formatDateFr(nextDay(sub.grace_ends_at))}.${renew}` };
    }
    if ((sub.status === 'Trial' || sub.status === 'Active') && sub.days_left !== null && sub.days_left <= 7) {
        const what = sub.status === 'Trial' ? 'Votre essai gratuit' : 'Votre abonnement';
        return { tone: 'warning', html: `<strong>${what} se termine le ${until}</strong> (dans ${sub.days_left} jour${sub.days_left > 1 ? 's' : ''}).${renew}` };
    }
    return '';
}

function nextDay(iso) {
    if (!iso) return iso;
    const d = new Date(`${iso}T12:00:00`);
    d.setDate(d.getDate() + 1);
    return d.toISOString().slice(0, 10);
}

export async function renderSubscriptionPortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    const [cat, sub] = await Promise.all([fetchPlans(), fetchSubscription()]);
    const plans = cat.plans.filter(p => p.public);
    const payable = plans.filter(p => p.monthly_price);
    const current = cat.plans.find(p => p.code === sub.plan);
    const usage = sub.student_limit ? Math.min(100, Math.round((sub.student_count / sub.student_limit) * 100)) : 0;
    const defaultPlan = payable.some(p => p.code === sub.plan) ? sub.plan : (payable[0]?.code || '');

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Mon abonnement</h1>
                <div class="view-subtitle">Forfait, échéance et paiement de votre abonnement EducSN.</div>
            </div>
        </div>

        <div class="summary-cards-grid" style="margin-bottom:24px;">
            <div class="summary-card">
                <div class="card-title">Forfait</div>
                <div class="card-value" style="font-size:26px;">${sub.plan_name}</div>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:6px;">${current?.monthly_price ? money(current.monthly_price) + ' / mois' : (current?.monthly_price === 0 ? 'Gratuit' : 'Tarif sur devis')}</div>
            </div>
            <div class="summary-card">
                <div class="card-title">Statut</div>
                <div class="card-value" style="font-size:22px; color:${STATUS_COLORS[sub.status] || 'inherit'};">${sub.status_label}</div>
                <div style="font-size:12px; color:var(--text-secondary); margin-top:6px;">
                    ${sub.expires_at ? `${sub.days_left >= 0 ? "Jusqu'au" : 'Depuis le'} ${formatDateFr(sub.expires_at)}${sub.days_left >= 0 ? ` (${sub.days_left} j)` : ''}` : 'Sans échéance'}
                </div>
            </div>
            <div class="summary-card">
                <div class="card-title">Élèves inscrits</div>
                <div class="card-value" style="font-size:26px;">${sub.student_count} <span style="font-size:14px; color:var(--text-secondary);">/ ${sub.student_limit}</span></div>
                <div style="height:6px; background:var(--border-color); border-radius:3px; margin-top:10px;" role="progressbar" aria-valuenow="${usage}" aria-valuemin="0" aria-valuemax="100" aria-label="Utilisation du forfait">
                    <div style="height:6px; width:${usage}%; background:${usage >= 90 ? 'var(--danger-color)' : 'var(--accent-color)'}; border-radius:3px;"></div>
                </div>
            </div>
        </div>

        ${sub.read_only ? `<div class="profile-section-card" style="margin-bottom:24px; border-color:var(--danger-color);">
            <strong style="color:var(--danger-color);">Établissement en lecture seule.</strong>
            Toutes les données restent consultables ; les saisies reprennent dès que le paiement est vérifié par EducSN.</div>` : ''}

        <div class="profile-section-card" style="margin-bottom:24px;">
            <div class="section-card-title"><span><i class="fa-solid fa-tags"></i> Les forfaits</span></div>
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:16px;">
                ${plans.map(p => `
                    <div style="border:2px solid ${p.code === sub.plan ? 'var(--accent-color)' : 'var(--border-color)'}; border-radius:14px; padding:16px; background:var(--bg-primary);">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <strong>${p.name}</strong>
                            ${p.code === sub.plan ? '<span class="status-badge" style="font-size:10px; padding:2px 8px;">Actuel</span>' : ''}
                        </div>
                        <div style="font-size:20px; font-weight:800; margin:6px 0;">${p.monthly_price ? money(p.monthly_price) : 'Gratuit'} ${p.monthly_price ? '<span style="font-size:11px; font-weight:400;">/ mois</span>' : ''}</div>
                        <ul style="font-size:12px; color:var(--text-secondary); padding-left:16px; line-height:1.6; margin:0;">
                            ${p.features.map(f => `<li>${f}</li>`).join('')}
                        </ul>
                    </div>`).join('')}
            </div>
            <p style="font-size:12px; color:var(--text-secondary); margin:12px 0 0;">Plus de 1 000 élèves ? Le forfait Entreprise est établi sur devis : contactez EducSN.</p>
        </div>

        <div class="profile-section-card" style="margin-bottom:24px;">
            <div class="section-card-title"><span><i class="fa-solid fa-mobile-screen-button"></i> Payer ou renouveler</span></div>
            <form id="sub-form" style="display:flex; flex-wrap:wrap; gap:12px; align-items:flex-end;">
                <div><label for="sub-plan" style="${LABEL}">FORFAIT</label>
                    <select id="sub-plan" class="filter-dropdown" style="${INPUT}">
                        ${payable.map(p => `<option value="${p.code}" ${p.code === defaultPlan ? 'selected' : ''}>${p.name}</option>`).join('')}</select></div>
                <div><label for="sub-months" style="${LABEL}">DURÉE</label>
                    <select id="sub-months" class="filter-dropdown" style="${INPUT}">
                        ${cat.durations.map(m => `<option value="${m}">${m} mois</option>`).join('')}</select></div>
                <div><label for="sub-method" style="${LABEL}">OPÉRATEUR</label>
                    <select id="sub-method" class="filter-dropdown" style="${INPUT}">
                        <option value="Wave">Wave</option><option value="Orange Money">Orange Money</option></select></div>
                <div><label for="sub-phone" style="${LABEL}">NUMÉRO DU PAYEUR</label>
                    <input id="sub-phone" type="tel" class="filter-dropdown" style="${INPUT} width:150px;" required minlength="6" maxlength="20" placeholder="77 123 45 67"></div>
                <div style="font-size:13px;">Total : <strong id="sub-total" style="font-size:18px; color:var(--accent-color);"></strong></div>
                <button type="submit" class="save-section-btn">Payer</button>
            </form>
            <div id="sub-instructions" style="margin-top:14px;"></div>
            <p style="font-size:12px; color:var(--text-secondary); margin:12px 0 0;">
                Les mois payés s'ajoutent à la fin de la période en cours (essai compris). L'abonnement est prolongé dès que EducSN a vérifié le paiement sur son compte marchand.</p>
        </div>

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-file-invoice"></i> Historique des paiements</span></div>
            ${sub.invoices.length === 0 ? '<p style="font-size:13px; color:var(--text-secondary);">Aucun paiement pour le moment.</p>' : `
            <div style="overflow-x:auto;"><table class="data-table">
                <thead><tr><th>Date</th><th>Référence</th><th>Forfait</th><th>Montant</th><th>Période</th><th>Statut</th></tr></thead>
                <tbody>${sub.invoices.map(i => `<tr>
                    <td style="white-space:nowrap;">${i.date}</td><td><code>${i.reference}</code></td>
                    <td>${i.plan_name} · ${i.months} mois</td><td>${money(i.amount)}</td>
                    <td style="font-size:12px;">${i.period_start ? `${i.period_start} → ${i.period_end}` : '—'}</td>
                    <td style="font-weight:600; color:${i.status === 'Confirmé' ? 'var(--success-color)' : i.status === 'Rejeté' ? 'var(--danger-color)' : 'var(--warning-color)'};">${i.status}</td>
                </tr>`).join('')}</tbody></table></div>`}
        </div>
    `;

    const planSel = container.querySelector('#sub-plan');
    const monthsSel = container.querySelector('#sub-months');
    const total = container.querySelector('#sub-total');
    const updateTotal = () => {
        const p = cat.plans.find(x => x.code === planSel.value);
        total.textContent = p ? money(p.monthly_price * parseInt(monthsSel.value, 10)) : '';
    };
    planSel.addEventListener('change', updateTotal);
    monthsSel.addEventListener('change', updateTotal);
    updateTotal();

    container.querySelector('#sub-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = e.target.querySelector('button[type=submit]');
        btn.disabled = true;
        try {
            const r = await subscriptionCheckout({
                plan: planSel.value, months: parseInt(monthsSel.value, 10),
                method: container.querySelector('#sub-method').value,
                phone_number: container.querySelector('#sub-phone').value.trim(),
            });
            const box = container.querySelector('#sub-instructions');
            box.innerHTML = `<div style="padding:14px; border:1px solid var(--accent-color); border-radius:12px; font-size:13px; line-height:1.6;">
                ${r.message}<br>
                ${r.checkout_url ? `<a href="${r.checkout_url}" target="_blank" rel="noopener" class="save-section-btn" style="display:inline-block; margin-top:8px; text-decoration:none;">Payer avec Wave</a>` : ''}
                ${r.ussd_code ? `Composez <code style="font-size:15px;">${r.ussd_code}</code> sur votre téléphone Orange Money.` : ''}
            </div>`;
            window.showToast?.('Demande de paiement enregistrée : elle apparaît dans l\'historique.');
        } catch (err) {
            alert(err.message);
        } finally {
            btn.disabled = false;
        }
    });
}
