// "Mon abonnement" (director) and the expiry banner shown to the school staff.
// Prices, limits and durations come from GET /api/plans: never hard-code them here.

import { fetchPlans, fetchSubscription, subscriptionCheckout, formatDateFr } from '../api.js';
import { notifyError, loadingHtml } from '../ui_states.js';
import { directPayHtml, operatorRefFieldHtml, bindCopyButtons } from './direct_pay.js';

export const money = (n) => (n === null || n === undefined) ? 'Sur devis' : `${Number(n).toLocaleString('fr-FR')} FCFA`;

const STATUS_COLORS = {
    Trial: 'var(--accent-color)', Active: 'var(--success-color)', Past_Due: 'var(--warning-color)',
    Expired: 'var(--danger-color)', Suspended: 'var(--danger-color)',
};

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
    container.innerHTML = loadingHtml();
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

        <div class="u-mb-24 summary-cards-grid">
            <div class="summary-card">
                <div class="card-title">Forfait</div>
                <div class="card-value" style="font-size:26px;">${sub.plan_name}</div>
                <div class="u-fs-sm u-muted u-mt-6">${current?.monthly_price ? money(current.monthly_price) + ' / mois' : (current?.monthly_price === 0 ? 'Gratuit' : 'Tarif sur devis')}</div>
            </div>
            <div class="summary-card">
                <div class="card-title">Statut</div>
                <div class="card-value" style="font-size:22px; color:${STATUS_COLORS[sub.status] || 'inherit'};">${sub.status_label}</div>
                <div class="u-fs-sm u-muted u-mt-6">
                    ${sub.expires_at ? `${sub.days_left >= 0 ? "Jusqu'au" : 'Depuis le'} ${formatDateFr(sub.expires_at)}${sub.days_left >= 0 ? ` (${sub.days_left} j)` : ''}` : 'Sans échéance'}
                </div>
            </div>
            <div class="summary-card">
                <div class="card-title">Élèves inscrits</div>
                <div class="card-value" style="font-size:26px;">${sub.student_count} <span class="u-fs-base u-muted">/ ${sub.student_limit}</span></div>
                <div style="height:6px; background:var(--border-color); border-radius:3px; margin-top:10px;" role="progressbar" aria-valuenow="${usage}" aria-valuemin="0" aria-valuemax="100" aria-label="Utilisation du forfait">
                    <div style="height:6px; width:${usage}%; background:${usage >= 90 ? 'var(--danger-color)' : 'var(--accent-color)'}; border-radius:3px;"></div>
                </div>
            </div>
        </div>

        ${sub.read_only ? `<div class="profile-section-card" style="margin-bottom:24px; border-color:var(--danger-color);">
            <strong class="u-danger">Établissement en lecture seule.</strong>
            Toutes les données restent consultables ; les saisies reprennent dès que le paiement est vérifié par EducSN.</div>` : ''}

        <div class="u-mb-24 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-tags"></i> Les forfaits</span></div>
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:16px;">
                ${plans.map(p => `
                    <div style="border:2px solid ${p.code === sub.plan ? 'var(--accent-color)' : 'var(--border-color)'}; border-radius:14px; padding:16px; background:var(--bg-primary);">
                        <div class="u-flex u-justify-between u-items-center">
                            <strong>${p.name}</strong>
                            ${p.code === sub.plan ? '<span class="status-badge" style="font-size:10px; padding:2px 8px;">Actuel</span>' : ''}
                        </div>
                        <div style="font-size:20px; font-weight:800; margin:6px 0;">${p.monthly_price ? money(p.monthly_price) : 'Gratuit'} ${p.monthly_price ? '<span class="u-fs-xs u-fw-normal">/ mois</span>' : ''}</div>
                        <ul style="font-size:12px; color:var(--text-secondary); padding-left:16px; line-height:1.6; margin:0;">
                            ${p.features.map(f => `<li>${f}</li>`).join('')}
                        </ul>
                    </div>`).join('')}
            </div>
            <p style="font-size:12px; color:var(--text-secondary); margin:12px 0 0;">Plus de 1 000 élèves ? Le forfait Entreprise est établi sur devis : contactez EducSN.</p>
        </div>

        <div class="u-mb-24 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-mobile-screen-button"></i> Payer ou renouveler</span></div>
            <form id="sub-form">
                <div class="pay-grid u-mb-16">
                    <div><label for="sub-plan">Forfait</label>
                        <select id="sub-plan" class="filter-dropdown">
                            ${payable.map(p => `<option value="${p.code}" ${p.code === defaultPlan ? 'selected' : ''}>${p.name}</option>`).join('')}</select></div>
                    <div><label for="sub-months">Durée</label>
                        <select id="sub-months" class="filter-dropdown">
                            ${cat.durations.map(m => `<option value="${m}">${m} mois</option>`).join('')}</select></div>
                    <div><label for="sub-method">Opérateur</label>
                        <select id="sub-method" class="filter-dropdown">
                            <option value="Wave">Wave</option><option value="Orange Money">Orange Money</option></select></div>
                    <div class="u-fs-md">Total : <strong id="sub-total" class="u-fs-xl u-accent"></strong></div>
                </div>
                <div id="sub-pay-to" class="u-mb-16"></div>
                <div class="pay-grid u-mb-16">
                    <div><label for="sub-phone">Numéro qui a envoyé l'argent</label>
                        <input id="sub-phone" type="tel" class="phone-text-field" required minlength="6" maxlength="20" placeholder="77 123 45 67"></div>
                    <div>${operatorRefFieldHtml('sub-operator-ref')}</div>
                </div>
                <button type="submit" class="save-section-btn">J'ai payé : envoyer pour vérification</button>
            </form>
            <p style="font-size:12px; color:var(--text-secondary); margin:12px 0 0;">
                Les mois payés s'ajoutent à la fin de la période en cours (essai compris). EducSN compare l'ID de transaction au SMS reçu, puis prolonge votre abonnement : vous êtes prévenu par message.</p>
        </div>

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-file-invoice"></i> Historique des paiements</span></div>
            ${sub.invoices.length === 0 ? '<p class="u-fs-md u-muted">Aucun paiement pour le moment.</p>' : `
            <div class="u-scroll-x"><table class="data-table">
                <thead><tr><th>Date</th><th>ID de transaction</th><th>Forfait</th><th>Montant</th><th>Période</th><th>Statut</th></tr></thead>
                <tbody>${sub.invoices.map(i => `<tr>
                    <td class="u-nowrap">${i.date}</td><td><code>${i.operator_ref || i.reference}</code></td>
                    <td>${i.plan_name} · ${i.months} mois</td><td>${money(i.amount)}</td>
                    <td class="u-fs-sm">${i.period_start ? `${i.period_start} → ${i.period_end}` : '—'}</td>
                    <td style="font-weight:600; color:${i.status === 'Confirmé' ? 'var(--success-color)' : i.status === 'Rejeté' ? 'var(--danger-color)' : 'var(--warning-color)'};">${i.status}</td>
                </tr>`).join('')}</tbody></table></div>`}
        </div>
    `;

    const planSel = container.querySelector('#sub-plan');
    const monthsSel = container.querySelector('#sub-months');
    const total = container.querySelector('#sub-total');
    const methodSel = container.querySelector('#sub-method');
    const payTo = container.querySelector('#sub-pay-to');
    const updateTotal = () => {
        const p = cat.plans.find(x => x.code === planSel.value);
        const amount = p ? p.monthly_price * parseInt(monthsSel.value, 10) : 0;
        total.textContent = p ? money(amount) : '';
        const method = methodSel.value === 'Orange Money' ? 'Orange Money' : 'Wave'; // one of the two options
        payTo.innerHTML = directPayHtml(method, sub.pay_to?.[method], amount, 'EducSN');
    };
    planSel.addEventListener('change', updateTotal);
    monthsSel.addEventListener('change', updateTotal);
    methodSel.addEventListener('change', updateTotal);
    bindCopyButtons(container);
    updateTotal();

    container.querySelector('#sub-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = e.target.querySelector('button[type=submit]');
        btn.disabled = true;
        try {
            const r = await subscriptionCheckout({
                plan: planSel.value, months: parseInt(monthsSel.value, 10),
                method: methodSel.value,
                phone_number: container.querySelector('#sub-phone').value.trim(),
                operator_ref: container.querySelector('#sub-operator-ref').value.trim(),
            });
            await renderSubscriptionPortal(container); // the payment now shows in the history
            window.showToast?.(r.message);
        } catch (err) {
            notifyError(err);
            btn.disabled = false;
        }
    });
}
