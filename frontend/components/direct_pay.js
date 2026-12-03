// Payment sent straight to a Wave / Orange Money number (no gateway): the recipient's number in
// large type with a copy button, the steps, and the field for the transaction ID of the SMS.
// Used by the parent (tuition, school's numbers) and by the director (subscription, EducSN's).

import { escapeHtml } from '../api.js';

const fcfa = (n) => `${Math.round(Number(n) || 0).toLocaleString('fr-FR')} FCFA`;

/** The block telling the payer where to send the money. */
export function directPayHtml(method, number, amount, payee) {
    if (!number) return '';
    const om = method === 'Orange Money';
    const name = om ? 'Orange Money' : 'Wave';
    return `
        <div class="direct-pay ${om ? 'direct-pay--om' : 'direct-pay--wave'}">
            <div class="direct-pay__head">
                <img src="assets/${om ? 'orange_money' : 'wave_logo'}.png" alt="" class="direct-pay__logo">
                <div>
                    <div class="direct-pay__label">Envoyez ${fcfa(amount)} par ${name} au</div>
                    <div class="direct-pay__number">${escapeHtml(number)}</div>
                    ${payee ? `<div class="direct-pay__payee">${escapeHtml(payee)}</div>` : ''}
                </div>
                <button type="button" class="table-action-btn direct-pay__copy" data-copy="${escapeHtml(number)}">
                    <i class="fa-regular fa-copy" aria-hidden="true"></i> Copier
                </button>
            </div>
            <ol class="direct-pay__steps">
                ${om
                    ? '<li>Composez <a href="tel:%23144%23" class="u-accent u-fw-bold">#144#</a> et choisissez « Transfert d\'argent ».</li>'
                    : '<li>Ouvrez l\'application Wave et touchez « Envoyer ».</li>'}
                <li>Envoyez <strong>${fcfa(amount)}</strong> au <strong>${escapeHtml(number)}</strong>.</li>
                <li>Recopiez ci-dessous l'<strong>ID de transaction</strong> du SMS de confirmation.</li>
            </ol>
        </div>`;
}

/** The transaction ID field (same id everywhere so that the two screens behave alike). */
export function operatorRefFieldHtml(id) {
    return `
        <label class="form-label u-mb-6" for="${id}">ID de transaction (dans le SMS de confirmation)</label>
        <input type="text" id="${id}" class="u-w-full phone-text-field direct-pay__ref" required minlength="6" maxlength="60"
               autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="ex : MP231203.1234.A12345">
        <p class="u-fs-xs u-muted u-mt-6">Chaque ID ne sert qu'une fois : le destinataire le compare au SMS qu'il a reçu avant de valider.</p>`;
}

/** Copy buttons of the blocks rendered inside `root` (bound once per root). */
export function bindCopyButtons(root) {
    if (root.dataset.copyBound) return;
    root.dataset.copyBound = '1';
    root.addEventListener('click', async (e) => {
        const btn = e.target.closest('.direct-pay__copy');
        if (!btn) return;
        try {
            await navigator.clipboard.writeText(btn.dataset.copy);
            window.showToast?.('Numéro copié.');
        } catch (_) {
            window.showToast?.(`Numéro : ${btn.dataset.copy}`);
        }
    });
}
