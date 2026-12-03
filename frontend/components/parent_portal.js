import { escapeHtml, fetchStudentDetail, processPayment, fetchNotifications, clearNotifications, API_BASE_URL, apiFetch, fetchStudentReportCards, openPdf, fetchSmsPreference, saveSmsPreference, downloadFile } from '../api.js';
import { directPayHtml, operatorRefFieldHtml, bindCopyButtons } from './direct_pay.js';
import { notifyError, refreshView, loadingHtml } from '../ui_states.js';
import { state } from '../app.js';

export async function renderParentDashboard(container) {
    container.innerHTML = loadingHtml();

    const s = await fetchStudentDetail(state.selectedParentStudentId);

    // null = could not be loaded (different from "none published yet")
    const bulletins = await fetchStudentReportCards(s.id).catch(() => null);
    const averageText = s.average !== null ? `${s.average}/20` : 'Pas de note';
    const riskColor = s.risk_score >= 70 ? 'var(--danger-color)' : s.risk_score >= 40 ? 'var(--warning-color)' : 'var(--success-color)';

    // Tuition account (fee plan schedule, confirmed payments only)
    const fcfa = (n) => `${Math.round(n || 0).toLocaleString('fr-FR')} FCFA`;
    const acc = s.payment;
    const paymentStatusText = acc.status === 'Payé' ? 'Soldé' : acc.up_to_date ? 'À jour' : 'En retard';
    const paymentClass = acc.up_to_date ? 'status-badge paid' : 'status-badge unpaid';
    const paymentInlineStyle = 'font-size: 20px; padding: 4px 14px;';
    const paymentTrend = acc.status === 'Payé' ? 'Année entièrement réglée'
        : acc.up_to_date ? `Reste ${fcfa(acc.balance)} sur l'année` : `${fcfa(acc.overdue_amount)} en retard`;

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Suivi de l'Enfant : ${s.name}</h1>
                <div class="view-subtitle">Espace parent d'accès direct au cahier de notes et de présences</div>
            </div>
            <button id="child-export-btn" class="table-action-btn"><i class="fa-solid fa-download"></i> Télécharger ses données</button>
        </div>

        <!-- Parent Stats Cards Grid -->
        <div class="summary-cards-grid">
            <div class="summary-card">
                <div class="card-title">Moyenne Générale</div>
                <div class="u-accent card-value">${averageText}</div>
                <div class="card-trend neutral">Trimestre 1</div>
                <div class="card-icon-bg"><i class="fa-solid fa-chart-simple"></i></div>
            </div>

            <div class="summary-card">
                <div class="card-title">Présence en classe</div>
                <div class="card-value" style="color:${s.absences_count > 0 && s.attendance_rate < 90 ? 'var(--danger-color)' : 'var(--text-primary)'};">
                    ${s.attendance_rate}%
                </div>
                <div class="card-trend neutral">${s.absences_count} absence(s)</div>
                <div class="card-icon-bg"><i class="fa-solid fa-calendar-days"></i></div>
            </div>

            <div class="summary-card">
                <div class="card-title">Scolarité</div>
                <div class="card-value">
                    <span class="${paymentClass}" style="${paymentInlineStyle}">
                        ${paymentStatusText}
                    </span>
                </div>
                <div class="u-mb-8 card-trend neutral">${paymentTrend}</div>
                <button id="open-pay-modal-btn" class="table-action-btn" style="width:100%; background:linear-gradient(135deg, #1e293b, #0f172a); border:1px solid var(--accent-color); color:var(--accent-color); font-weight:bold; font-size:12px;">
                    <i class="fa-solid fa-mobile-screen-button"></i> Payer par Mobile Money
                </button>
                <div class="card-icon-bg"><i class="fa-solid fa-credit-card"></i></div>
            </div>

            <div class="summary-card" style="border-color:${riskColor}">
                <div class="card-title">Indicateur de suivi</div>
                <div class="card-value" style="color:${riskColor};">${s.risk_score}/100</div>
                <div class="card-trend neutral">Niveau : ${s.risk_level}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-chart-line"></i></div>
            </div>
        </div>

        <div class="parent-dashboard-grid">
            <!-- Left: Grades list -->
            <div class="profile-section-card">
                <div class="section-card-title">Notes Récentes</div>
                <div class="u-scroll-x">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>Matière</th>
                                <th>Note</th>
                                <th>Coefficient</th>
                                <th>Commentaire Professeur</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${s.grades.length === 0 ? `
                                <tr><td colspan="4" class="empty-cell">Aucune note publiée</td></tr>
                            ` : s.grades.map(g => `
                                <tr>
                                    <td><strong>${g.subject}</strong></td>
                                    <td><span class="u-fs-base-plus u-fw-bold u-accent">${g.score}/20</span></td>
                                    <td>${g.coefficient}</td>
                                    <td style="font-size:13px; color:var(--text-secondary); font-style:italic;">${g.comment || '-'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- Right: School Bulletin Preview Button -->
            <div class="u-flex u-col u-items-center u-justify-center u-text-center profile-section-card">
                <div style="font-size:48px; margin-bottom:12px;">📜</div>
                <h3 class="u-fs-lg u-fw-bold u-mb-8">Bulletins officiels</h3>
                ${bulletins === null ? `
                    <p class="u-fs-sm u-muted u-lh-snug">Les bulletins n'ont pas pu être chargés. Réessayez plus tard.</p>
                ` : bulletins.length === 0 ? `
                    <p class="u-fs-sm u-muted u-lh-snug">
                        Aucun bulletin n'a encore été publié par l'établissement pour ${s.name}.
                    </p>
                ` : `
                    <div class="u-grid u-gap-8 u-w-full">
                        ${bulletins.map(b => `
                            <button class="u-flex u-justify-between u-items-center u-gap-10 u-w-full table-action-btn parent-bulletin-pdf" data-id="${b.id}" data-term="${b.term}">
                                <span><strong>${b.term}</strong> · ${b.school_year}</span>
                                <span>${b.average !== null ? b.average.toFixed(2) + '/20' : ''} <i class="fa-solid fa-file-pdf"></i></span>
                            </button>
                        `).join('')}
                    </div>
                `}
            </div>
        </div>

    `;

    document.getElementById('child-export-btn').addEventListener('click', () =>
        downloadFile(`/students/${s.id}/export`, `eleve_${s.id}.json`).catch(err => notifyError(err)));

    document.getElementById('open-pay-modal-btn').addEventListener('click', () => {
        window.location.hash = '#/scolarite';
    });

    // Published bulletins: official PDF rebuilt from the archived snapshot
    container.querySelectorAll('.parent-bulletin-pdf').forEach(btn => {
        btn.addEventListener('click', () => {
            openPdf(`/report-cards/${btn.dataset.id}/pdf`, `bulletin_${btn.dataset.term}.pdf`).catch(err => notifyError(err));
        });
    });

    // Justification modal controls under CCTF v2
    container.querySelectorAll('.open-justif-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const date = btn.dataset.date;
            document.getElementById('justif-modal-date-text').textContent = date;
            document.getElementById('parent-justif-modal').style.display = 'flex';
        });
    });

    const closeJustifBtn = document.getElementById('parent-close-justif-btn');
    if (closeJustifBtn) {
        closeJustifBtn.addEventListener('click', () => {
            document.getElementById('parent-justif-modal').style.display = 'none';
        });
    }

    const submitJustifBtn = document.getElementById('parent-submit-justif-btn');
    if (submitJustifBtn) {
        submitJustifBtn.addEventListener('click', async () => {
            const date = document.getElementById('justif-modal-date-text').textContent;
            const text = document.getElementById('justif-textarea-field').value;

            if (!text.trim()) {
                notifyError("Veuillez saisir un motif.");
                return;
            }

            submitJustifBtn.disabled = true;
            submitJustifBtn.innerHTML = "Envoi...";

            try {
                const res = await apiFetch(`${API_BASE_URL}/students/${s.id}/justification`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ date, text })
                });

                if (res.ok) {
                    if (window.showToast) window.showToast("Justificatif envoyé à la direction.");
                    document.getElementById('parent-justif-modal').style.display = 'none';
                    refreshView(container);
                }
            } catch (e) {
                console.error(e);
            } finally {
                submitJustifBtn.disabled = false;
                submitJustifBtn.innerHTML = "Soumettre Justification";
            }
        });
    }
}

export async function renderParentPayment(container, onPaymentSuccess) {
    container.innerHTML = loadingHtml();

    const s = await fetchStudentDetail(state.selectedParentStudentId);

    const fcfa = (n) => `${Math.round(n || 0).toLocaleString('fr-FR')} FCFA`;
    const acc = s.payment;
    const receiptsHtml = acc.transactions.filter(t => t.receipt_number).length === 0 ? '' : `
        <div style="margin-top:18px; text-align:left;">
            <div class="u-fs-md u-fw-bold u-mb-8"><i class="fa-solid fa-receipt"></i> Mes reçus</div>
            ${acc.transactions.filter(t => t.receipt_number).map(t => `
                <button class="u-flex u-justify-between u-w-full u-mb-6 table-action-btn receipt-pdf-btn" data-id="${t.id}" data-receipt="${t.receipt_number}">
                    <span>${t.receipt_number} · ${t.date || ''}</span><span>${fcfa(t.amount)} <i class="fa-solid fa-file-pdf"></i></span>
                </button>`).join('')}
        </div>`;

    const bindReceipts = () => container.querySelectorAll('.receipt-pdf-btn').forEach(btn => btn.addEventListener('click', () => {
        openPdf(`/payments/${btn.dataset.id}/receipt.pdf`, `recu_${btn.dataset.receipt}.pdf`).catch(err => notifyError(err));
    }));

    // 1. Nothing left to pay for the year
    if (acc.balance <= 0) {
        container.innerHTML = `
            <div class="view-title-container">
                <div>
                    <h1 class="view-title">Règlement Scolarité</h1>
                    <div class="view-subtitle">Scolarité ${acc.school_year} de <strong>${s.name}</strong></div>
                </div>
            </div>
            <div class="profile-section-card" style="max-width:600px; margin: 0 auto; text-align:center; padding:32px;">
                <div style="font-size:50px; color:var(--success-color); margin-bottom:12px;">✓</div>
                <h2 class="u-fs-3xl u-fw-heavy u-mb-8 u-success">Scolarité de l'année réglée</h2>
                <p class="u-fs-base u-muted">Total payé : ${fcfa(acc.paid)}</p>
                ${receiptsHtml}
                <button id="parent-receipt-done-btn" class="table-action-btn" style="margin-top:16px; background-color:var(--accent-color); color:var(--on-accent); border-color:var(--accent-color);">
                    Retour au Tableau de Bord
                </button>
            </div>
        `;
        bindReceipts();
        document.getElementById('parent-receipt-done-btn').addEventListener('click', onPaymentSuccess);
        return;
    }

    // 2. Amount to pay now: arrears if any, otherwise the next instalment of the schedule.
    // Without a gateway, money already announced to the school is not asked twice.
    const options = acc.payment_options || {};
    const online = !!options.online;
    const pendingTx = acc.transactions.filter(t => t.status === 'En attente');
    const instalment = Math.max(acc.overdue_amount, acc.next_due ? acc.next_due.amount : 0) || acc.balance;
    const payable = online ? acc.balance : Math.max(0, acc.balance - acc.pending);
    const remainingInstalment = online ? instalment : instalment - acc.pending;
    const trancheAmount = Math.min(remainingInstalment > 0 ? remainingInstalment : payable, payable);
    const numberOf = (method) => (method === 'Wave' ? options.wave_phone : options.orange_money_phone);
    const methods = ['Wave', 'Orange Money'].filter(m => online || numberOf(m));
    const row = (label, value, style = '') => `
        <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px; ${style}">
            <span class="u-muted">${label}</span><strong>${value}</strong>
        </div>`;
    const invoiceHtml = `
        ${row('Scolarité ' + acc.school_year + ' :', fcfa(acc.total_due))}
        ${row('Déjà payé :', fcfa(acc.paid), 'color:var(--success-color);')}
        ${acc.pending ? row('En attente de confirmation :', fcfa(acc.pending)) : ''}
        ${row('Reste à payer sur l\'année :', fcfa(acc.balance))}
        ${acc.overdue_amount ? row('Dont en retard :', fcfa(acc.overdue_amount), 'color:var(--danger-color);') : ''}
        <details style="margin:10px 0; font-size:13px;">
            <summary class="u-pointer u-accent">Voir l'échéancier</summary>
            <div class="u-scroll-x"><table class="u-mt-8 data-table">
                <thead><tr><th>Échéance</th><th>Date</th><th>Montant</th><th>Statut</th></tr></thead>
                <tbody>${acc.schedule.map(i => `
                    <tr>
                        <td>${i.label}</td>
                        <td>${new Date(i.due_date).toLocaleDateString('fr-FR')}</td>
                        <td>${fcfa(i.amount)}</td>
                        <td style="color:${i.status === 'Payé' ? 'var(--success-color)' : i.overdue ? 'var(--danger-color)' : 'var(--text-secondary)'};">
                            ${i.status === 'Payé' ? 'Payé' : i.overdue ? 'En retard' : i.status === 'Partiel' ? 'Partiel' : 'À venir'}</td>
                    </tr>`).join('')}
                </tbody>
            </table></div>
        </details>
        <hr style="border:none; border-top:1px solid var(--border-color); margin:12px 0;">
        <div class="u-flex u-justify-between u-fs-xl u-fw-heavy">
            <span class="u-accent">À payer maintenant :</span>
            <span class="u-accent" id="pay-now-amount">${fcfa(trancheAmount)}</span>
        </div>
        ${receiptsHtml}`;
    const pendingHtml = online || pendingTx.length === 0 ? '' : `
        <div class="subscription-banner warning u-mb-16" role="status">
            <strong>En attente de confirmation par l'établissement :</strong>
            ${pendingTx.map(t => `<div class="u-mt-6">${fcfa(t.amount)} via ${t.method} · ID de transaction : ${escapeHtml(t.operator_ref || t.reference)}</div>`).join('')}
        </div>`;
    const schoolName = state.school?.name;
    const noNumberHtml = `
        <h3 class="u-fs-lg u-fw-bold u-mb-8">Régler au secrétariat</h3>
        <p class="u-fs-sm u-muted">Votre établissement n'a pas encore indiqué de numéro Wave ou Orange Money. Réglez la scolarité directement auprès du secrétariat${options.school_phone ? ` (${options.school_phone})` : ''}.</p>`;
    const formHtml = `
        <div id="pay-form-stage">
            <h3 class="u-fs-lg u-fw-bold u-mb-8">Payer la scolarité de ${s.name}</h3>
            ${schoolName ? `<p class="u-fs-sm u-muted">Bénéficiaire : ${escapeHtml(schoolName)}</p>` : ''}

            <div class="payment-options-grid" role="radiogroup" aria-label="Moyen de paiement">
                ${methods.map((m, i) => `
                    <button type="button" role="radio" aria-checked="${i === 0}" class="payment-brand-btn ${m === 'Wave' ? 'wave' : 'om'} ${i === 0 ? 'active' : ''}" data-method="${m}">
                        <img class="payment-brand-logo" src="assets/${m === 'Wave' ? 'wave_logo' : 'orange_money'}.png" alt="">
                        <span class="payment-brand-name">${m}</span>
                    </button>`).join('')}
            </div>

            <label class="form-label u-mb-6" for="pay-amount">Montant (FCFA)</label>
            <input type="number" id="pay-amount" class="u-w-full u-mb-12 phone-text-field" min="1" max="${payable}" step="1" value="${trancheAmount}">

            <div id="pay-instructions" class="u-mb-12"></div>

            <label class="form-label u-mb-6" for="parent-phone-field">${online ? 'Votre numéro Mobile Money' : "Numéro qui a envoyé l'argent"}</label>
            <input type="tel" id="parent-phone-field" class="u-w-full u-mb-12 phone-text-field" value="${escapeHtml(s.parent.phone || '')}" placeholder="77 000 00 00">

            ${online ? '' : operatorRefFieldHtml('pay-operator-ref')}
            <button type="button" id="pay-submit-btn" class="save-section-btn u-w-full u-mt-12"></button>
        </div>

        <div id="pay-done-stage" class="u-text-center" hidden>
            <h3 class="u-fs-lg u-fw-bold u-mb-8">Paiement envoyé pour vérification</h3>
            <p class="u-fs-sm u-muted u-mb-16" id="pay-done-text"></p>
            <button type="button" id="pay-done-btn" class="save-section-btn u-w-full">Retour au suivi</button>
        </div>`;
    const rightHtml = !online && methods.length === 0 ? noNumberHtml
        : payable <= 0 ? `<h3 class="u-fs-lg u-fw-bold u-mb-8">Rien de plus à régler</h3>
            <p class="u-fs-sm u-muted">Vos demandes couvrent le reste de l'année. Votre reçu arrivera dès que l'établissement aura confirmé les fonds.</p>`
        : formHtml;

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Règlement Scolarité</h1>
                <div class="view-subtitle">Paiement par Mobile Money pour : <strong>${s.name}</strong></div>
            </div>
        </div>

        ${pendingHtml}

        <div class="parent-dashboard-grid">
            <div class="mobile-money-card">
                <h3 class="u-fs-lg u-fw-bold u-mb-12">Facture courante</h3>
                ${invoiceHtml}
            </div>

            <div class="mobile-money-card">${rightHtml}</div>
        </div>
    `;

    bindReceipts();
    const submitBtn = document.getElementById('pay-submit-btn');
    if (!submitBtn) return;
    const phoneField = document.getElementById('parent-phone-field');
    const amountField = document.getElementById('pay-amount');
    const instructions = document.getElementById('pay-instructions');
    const methodBtns = container.querySelectorAll('.payment-brand-btn');
    let activeMethod = methods[0];

    const updateTexts = () => {
        const amount = Math.round(Number(amountField.value)) || 0;
        document.getElementById('pay-now-amount').textContent = fcfa(amount);
        if (online) {
            instructions.textContent = 'Vous continuerez sur une page de paiement sécurisée.';
            submitBtn.textContent = `Payer ${fcfa(amount)}`;
        } else {
            instructions.innerHTML = directPayHtml(activeMethod, numberOf(activeMethod), amount, schoolName);
            submitBtn.textContent = "J'ai payé : envoyer pour vérification";
        }
    };
    updateTexts();
    amountField.addEventListener('input', updateTexts);

    bindCopyButtons(container);
    methodBtns.forEach(btn => btn.addEventListener('click', () => {
        methodBtns.forEach(b => { b.classList.toggle('active', b === btn); b.setAttribute('aria-checked', String(b === btn)); });
        activeMethod = btn.dataset.method;
        updateTexts();
    }));

    submitBtn.addEventListener('click', async () => {
        const phone = phoneField.value.trim();
        const amount = Math.round(Number(amountField.value));
        if (!(amount >= 1 && amount <= payable)) {
            notifyError(`Indiquez un montant entre 1 et ${fcfa(payable)}.`);
            amountField.focus();
            return;
        }
        if (!phone) {
            notifyError("Veuillez saisir votre numéro.");
            phoneField.focus();
            return;
        }
        const refField = document.getElementById('pay-operator-ref');
        const operatorRef = refField ? refField.value.trim() : undefined;
        if (refField && operatorRef.length < 6) {
            notifyError("Recopiez l'ID de transaction du SMS Wave ou Orange Money.");
            refField.focus();
            return;
        }

        const label = submitBtn.textContent;
        submitBtn.disabled = true;
        submitBtn.textContent = 'Envoi en cours…';
        try {
            const res = await processPayment(s.id, operatorRef ? { amount, method: activeMethod, phone, operator_ref: operatorRef }
                                                         : { amount, method: activeMethod, phone });
            // A payment gateway is configured: continue on its secure page (Wave, Orange Money, card...)
            if (res.checkout_url) {
                window.location.href = res.checkout_url;
                return;
            }
            document.getElementById('pay-form-stage').hidden = true;
            document.getElementById('pay-done-stage').hidden = false;
            document.getElementById('pay-done-text').textContent = res.message;
        } catch (e) {
            notifyError(e, "La demande de paiement n'a pas abouti.");
            submitBtn.disabled = false;
            submitBtn.textContent = label;
        }
    });

    document.getElementById('pay-done-btn').addEventListener('click', () => onPaymentSuccess());
}

export async function renderParentNotifications(container) {
    container.innerHTML = loadingHtml();

    const s = await fetchStudentDetail(state.selectedParentStudentId);
    const [notifications, smsPref] = await Promise.all([
        fetchNotifications(s.parent.phone),
        fetchSmsPreference().catch(() => ({ sms_opt_out: false }))
    ]);

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Messages de l'établissement</h1>
                <div class="view-subtitle">Messages pour le <strong>${s.parent.phone}</strong> (${s.parent.name}). Les plus importants (absences, paiements, bulletins, alertes) peuvent aussi être envoyés par SMS.</div>
                <label class="u-flex u-gap-8 u-items-center u-mt-10 u-fs-md u-pointer">
                    <input type="checkbox" id="sms-consent" ${smsPref.sms_opt_out ? '' : 'checked'}>
                    Recevoir aussi ces messages par SMS
                </label>
            </div>
            <button id="clear-sms-btn" class="table-action-btn" style="border-color:var(--danger-color); color:var(--danger-color)">
                🗑️ Effacer les messages
            </button>
        </div>

        <div class="sms-inbox-container">
            ${notifications.length === 0 ? `
                <div class="u-text-center u-p-40 u-muted">
                    <div style="font-size:40px; margin-bottom:16px;">📬</div>
                    <strong>Aucun message</strong>
                    <p class="u-fs-sm u-faint u-mt-8">
                        Les messages de l'établissement (absences, notes, paiements) s'afficheront ici.
                    </p>
                </div>
            ` : `
                <div class="sms-list">
                    ${notifications.map(n => `
                        <div class="sms-bubble ${!n.read ? 'unread' : ''}">
                            <div class="sms-sender">
                                <span>EDUCSN${n.sms_status === 'sent' ? ' · <i class="fa-solid fa-comment-sms" title="Envoyé aussi par SMS"></i> SMS' : ''}</span>
                                <span class="sms-time">${n.date}</span>
                            </div>
                            <div class="sms-text">${n.text}</div>
                        </div>
                    `).join('')}
                </div>
            `}
        </div>
    `;

    document.getElementById('sms-consent').addEventListener('change', async (e) => {
        try {
            await saveSmsPreference(!e.target.checked);
            window.showToast?.(e.target.checked ? 'Vous recevrez les messages importants par SMS.' : "Vous ne recevrez plus de SMS (les messages restent visibles ici).");
        } catch (err) {
            notifyError(err);
            e.target.checked = !e.target.checked;
        }
    });

    document.getElementById('clear-sms-btn').addEventListener('click', async () => {
        await clearNotifications(s.parent.phone);
        if (window.showToast) {
            window.showToast("Boîte de réception vidée.");
        }
        refreshView(container);
        updateParentSmsBadge();
    });
}

// Side helper to check parent notifications and update sidebar badge count
export async function updateParentSmsBadge() {
    const parentBadge = document.getElementById('parent-sms-badge');
    if (!parentBadge) return;

    if (state.role !== 'parent') {
        parentBadge.style.display = 'none';
        return;
    }

    try {
        const s = await fetchStudentDetail(state.selectedParentStudentId);
        const notifications = await fetchNotifications(s.parent.phone);
        const unreadCount = notifications.filter(n => !n.read).length;

        if (unreadCount > 0) {
            parentBadge.textContent = unreadCount;
            parentBadge.style.display = 'inline-block';
        } else {
            parentBadge.style.display = 'none';
        }
    } catch (e) {
        console.error(e);
    }
}
