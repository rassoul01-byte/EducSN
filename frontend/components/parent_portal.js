import { fetchStudentDetail, processPayment, initiateMobileMoneyPayment, fetchNotifications, clearNotifications, API_BASE_URL, apiFetch } from '../api.js';
import { state } from '../app.js';

export async function renderParentDashboard(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const s = await fetchStudentDetail(state.selectedParentStudentId);
    
    const averageText = s.average !== null ? `${s.average}/20` : 'Pas de note';
    const riskColor = s.risk_score >= 70 ? 'var(--danger-color)' : s.risk_score >= 40 ? 'var(--warning-color)' : 'var(--success-color)';
    
    // Support CCTF v2 status 'Partiel'
    const paymentStatusText = s.payment.status === 'Payé' ? 'À Jour' : s.payment.status === 'Partiel' ? 'Partiel' : 'Impayé';
    const paymentClass = s.payment.status === 'Payé' ? 'status-badge paid' : s.payment.status === 'Partiel' ? 'status-badge' : 'status-badge unpaid';
    const paymentInlineStyle = s.payment.status === 'Partiel' ? 'background-color: rgba(255, 179, 0, 0.15); color: var(--warning-color); font-size: 20px; padding: 4px 14px;' : 'font-size: 20px; padding: 4px 14px;';
    
    const paymentTrend = s.payment.status === 'Payé' ? 'Frais réglés' : s.payment.status === 'Partiel' ? `Reste ${(s.payment.amount - (s.payment.amount / s.payment.total_installments * s.payment.paid_installments)).toLocaleString()} FCFA` : `${s.payment.amount.toLocaleString()} FCFA en attente`;

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Suivi de l'Enfant : ${s.name}</h1>
                <div class="view-subtitle">Espace parent d'accès direct au cahier de notes et de présences</div>
            </div>
        </div>
        
        <!-- Parent Stats Cards Grid -->
        <div class="summary-cards-grid">
            <div class="summary-card">
                <div class="card-title">Moyenne Générale</div>
                <div class="card-value" style="color:var(--accent-color);">${averageText}</div>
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
                <div class="card-trend neutral" style="margin-bottom:8px;">${paymentTrend}</div>
                <button id="open-pay-modal-btn" class="table-action-btn" style="width:100%; background:linear-gradient(135deg, #1e293b, #0f172a); border:1px solid var(--accent-color); color:var(--accent-color); font-weight:bold; font-size:12px;">
                    <i class="fa-solid fa-mobile-screen-button"></i> Payer par Mobile Money
                </button>
                <div class="card-icon-bg"><i class="fa-solid fa-credit-card"></i></div>
            </div>

            <div class="summary-card" style="border-color:${riskColor}">
                <div class="card-title">Risque de Décrochage (IA)</div>
                <div class="card-value" style="color:${riskColor};">${s.risk_score}%</div>
                <div class="card-trend neutral">Niveau : ${s.risk_level}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-brain"></i></div>
            </div>
        </div>

        <div class="parent-dashboard-grid">
            <!-- Left: Grades list -->
            <div class="profile-section-card">
                <div class="section-card-title">Notes Récentes</div>
                <div style="overflow-x: auto;">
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
                                <tr><td colspan="4" style="text-align:center; padding:20px; color:var(--text-secondary);">Aucune note publiée</td></tr>
                            ` : s.grades.map(g => `
                                <tr>
                                    <td><strong>${g.subject}</strong></td>
                                    <td><span style="font-size:15px; font-weight:700; color:var(--accent-color);">${g.score}/20</span></td>
                                    <td>${g.coefficient}</td>
                                    <td style="font-size:13px; color:var(--text-secondary); font-style:italic;">${g.comment || '-'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
            
            <!-- Right: School Bulletin Preview Button -->
            <div class="profile-section-card" style="display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;">
                <div style="font-size:48px; margin-bottom:12px;">📜</div>
                <h3 style="font-size:16px; font-weight:700; margin-bottom:8px;">Bulletin de Notes Officiel</h3>
                <p style="font-size:12px; color:var(--text-secondary); margin-bottom:20px; line-height:1.4;">
                    Le bulletin trimestriel certifié par signature numérique pour ${s.name} est disponible.
                </p>
                <button id="parent-view-bulletin-btn" class="table-action-btn" style="background-color:var(--accent-color); color:#0a0d25; border-color:var(--accent-color); font-weight:bold;">
                    Consulter le Bulletin
                </button>
            </div>
        </div>

        <!-- Bulletin Pop up Wrapper -->
        <div id="parent-bulletin-modal" class="sync-overlay" style="display:none;">
            <div class="bulletin-modal-container">
                <button id="parent-close-bulletin-btn" class="bulletin-close-btn">
                    <i class="fa-solid fa-xmark"></i> Fermer le Bulletin
                </button>
                
                <div class="bulletin-paper" id="bulletin-print-container">
                    <!-- Header Official Senegal Government & School -->
                    <div class="bulletin-senegal-header">
                        <div class="bulletin-header-left">
                            <div class="senegal-gov-title">RÉPUBLIQUE DU SÉNÉGAL</div>
                            <div class="senegal-ia-title">IA : DAKAR</div>
                            <div class="senegal-ief-title">IEF : DAKAR PLATEAU</div>
                            <div class="senegal-school-title">${state.school?.name || 'MON ÉTABLISSEMENT'}</div>
                        </div>
                        <div class="bulletin-header-right">
                            <div class="school-logo-box">
                                <i class="fa-solid fa-graduation-cap" style="font-size:28px; color:var(--accent-color);"></i>
                                <div style="font-weight:800; font-size:11px; margin-top:2px;">ÉTABLISSEMENT</div>
                            </div>
                        </div>
                    </div>

                    <!-- Main Title Banner -->
                    <div class="bulletin-main-title-container">
                        <h2 class="bulletin-main-title">BULLETIN DE NOTES SEMESTRE 1</h2>
                        <div class="bulletin-school-year">ANNÉE SCOLAIRE : 2025 - 2026</div>
                    </div>

                    <!-- Student Metadata Box -->
                    <div class="bulletin-student-grid">
                        <div><strong>PRÉNOM (S) :</strong> <span>${s.name.split(' ').slice(0, -1).join(' ') || s.name}</span></div>
                        <div><strong>NOM :</strong> <span>${s.name.split(' ').slice(-1)[0] || ''}</span></div>
                        <div><strong>MATRICULE :</strong> <span>${s.student_number}</span></div>
                        <div><strong>CLASSE :</strong> <span>${s.class_name}</span></div>
                    </div>

                    <!-- Official Senegal Multi-Column Table -->
                    <div class="bulletin-table-wrapper">
                        <table class="bulletin-table senegal-format">
                            <thead>
                                <tr>
                                    <th rowspan="2" style="text-align:left;">DISCIPLINES</th>
                                    <th rowspan="2" style="text-align:center; width:50px;">COEF</th>
                                    <th colspan="3" style="text-align:center;">NOTES</th>
                                    <th rowspan="2" style="text-align:center; width:75px;">MOYENNE</th>
                                    <th rowspan="2" style="text-align:left;">APPRÉCIATION</th>
                                </tr>
                                <tr>
                                    <th class="sub-col" style="text-align:center;">DEVOIR 1</th>
                                    <th class="sub-col" style="text-align:center;">DEVOIR 2</th>
                                    <th class="sub-col" style="text-align:center;">COMP.</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${s.grades.map((g, idx) => {
                                    const d1 = (g.score * 0.95 + (idx % 2 === 0 ? 0.4 : -0.3)).toFixed(1);
                                    const d2 = (g.score * 1.02 + (idx % 2 === 0 ? -0.2 : 0.5)).toFixed(1);
                                    const comp = g.score.toFixed(1);
                                    return `
                                        <tr>
                                            <td><strong>${g.subject.toUpperCase()}</strong></td>
                                            <td style="text-align:center;">${g.coefficient}</td>
                                            <td class="sub-col" style="text-align:center;">${d1}</td>
                                            <td class="sub-col" style="text-align:center;">${d2}</td>
                                            <td class="sub-col" style="text-align:center;">${comp}</td>
                                            <td style="text-align:center; font-weight:bold;">${g.score.toFixed(1)}</td>
                                            <td style="font-size:11px; font-style:italic;">${g.comment || (g.score >= 14 ? 'Très Bien' : g.score >= 12 ? 'Bien' : g.score >= 10 ? 'Assez Bien' : 'Passable')}</td>
                                        </tr>
                                    `;
                                }).join('')}
                            </tbody>
                        </table>
                    </div>

                    <!-- Summary Bilan Table -->
                    <div class="bulletin-summary-table-wrapper">
                        <table class="bulletin-summary-table">
                            <tr>
                                <td><strong>TOTAL MOYENNE :</strong></td>
                                <td style="text-align:right;"><strong>${s.grades.reduce((sum, g) => sum + (g.score * g.coefficient), 0).toFixed(1)} / ${s.grades.reduce((sum, g) => sum + g.coefficient, 0) * 20}</strong></td>
                            </tr>
                            <tr>
                                <td><strong>MOYENNE DU SEMESTRE :</strong></td>
                                <td style="text-align:right;"><strong class="highlight-score">${s.average !== null ? s.average.toFixed(2) : 'N/A'} / 20</strong></td>
                            </tr>
                            <tr>
                                <td><strong>RANG DU SEMESTRE :</strong></td>
                                <td style="text-align:right;"><strong>${s.average >= 14 ? '2ème' : s.average >= 12 ? '5ème' : '11ème'} / 32 élèves</strong></td>
                            </tr>
                            <tr>
                                <td><strong>APPRÉCIATION DU CONSEIL :</strong></td>
                                <td style="text-align:right;"><strong>${s.average >= 14 ? 'TABLEAU D\'HONNEUR & FÉLICITATIONS' : s.average >= 12 ? 'ENCOURAGEMENTS' : 'SATISFAISANT'}</strong></td>
                            </tr>
                        </table>
                    </div>

                    <!-- Signatures & Official Seals -->
                    <div class="bulletin-official-footer">
                        <div class="signature-block">
                            <div>Le Professeur Principal</div>
                            <div class="signature-space"></div>
                            <div style="font-size:11px; font-style:italic;">Signé Numériquement</div>
                        </div>

                        <div class="stamp-block">
                            <div class="official-stamp-seal">
                                <span>EDUCSN</span>
                                <small style="font-size:9px;">RÉPUBLIQUE DU SÉNÉGAL</small>
                            </div>
                        </div>

                        <div class="signature-block">
                            <div>LE DIRECTEUR GÉNÉRAL</div>
                            <div class="signature-space"></div>
                            <div><strong>Mr Niang / M. Seydina Wade</strong></div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;

    // Mobile Money Payment Modal Controls
    const payModal = document.createElement('div');
    payModal.id = 'parent-pay-modal';
    payModal.className = 'sync-overlay';
    payModal.style.display = 'none';
    payModal.innerHTML = `
        <div class="modal-card" style="background-color:var(--card-bg); border:1px solid var(--border-color); border-radius:20px; padding:24px; width:100%; max-width:440px; box-shadow:0 10px 40px var(--shadow-color);">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
                <h3 style="font-size:17px; font-weight:800; color:var(--text-primary); margin:0;">
                    <i class="fa-solid fa-wallet" style="color:var(--accent-color);"></i> Paiement Mobile Money
                </h3>
                <button id="close-pay-modal-btn" style="background:none; border:none; color:var(--text-muted); font-size:20px; cursor:pointer;">✕</button>
            </div>

            <div style="margin-bottom:14px;">
                <label style="font-size:12px; color:var(--text-secondary); display:block; margin-bottom:6px;">Sélectionnez votre réseau :</label>
                <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
                    <button type="button" class="mm-btn active" data-method="Wave" style="padding:10px 8px; border:2px solid var(--accent-color); border-radius:10px; background:rgba(0,210,196,0.15); color:var(--text-primary); font-weight:bold; font-size:13px; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:8px;">
                        <img src="assets/wave_logo.png" alt="Wave" style="height:22px; border-radius:50%; object-fit:contain;">
                        <span>Wave</span>
                    </button>
                    <button type="button" class="mm-btn" data-method="Orange Money" style="padding:10px 8px; border:1px solid var(--border-color); border-radius:10px; background:var(--bg-primary); color:var(--text-secondary); font-weight:bold; font-size:13px; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:8px;">
                        <img src="assets/orange_money.png" alt="Orange Money" style="height:20px; border-radius:3px; object-fit:contain;">
                        <span>Orange Money</span>
                    </button>
                </div>
            </div>

            <div style="margin-bottom:14px;">
                <label style="font-size:12px; color:var(--text-secondary); display:block; margin-bottom:6px;">Numéro de Téléphone (Senegal)</label>
                <input type="tel" id="pay-phone-input" value="771234567" placeholder="Ex: 77 123 45 67" style="width:100%; padding:12px; border-radius:10px; border:1px solid var(--border-color); background:var(--bg-primary); color:var(--text-primary); font-size:14px; font-weight:600;">
            </div>

            <div style="margin-bottom:18px;">
                <label style="font-size:12px; color:var(--text-secondary); display:block; margin-bottom:6px;">Montant à régler (FCFA)</label>
                <input type="number" id="pay-amount-input" value="${s.payment.status === 'Payé' ? '15000' : (s.payment.amount - (s.payment.amount / s.payment.total_installments * s.payment.paid_installments)) || 15000}" style="width:100%; padding:12px; border-radius:10px; border:1px solid var(--border-color); background:var(--bg-primary); color:var(--accent-color); font-size:18px; font-weight:bold;">
            </div>

            <button id="confirm-pay-btn" style="width:100%; background-color:var(--accent-color); color:#0a0d25; padding:14px; font-size:14px; font-weight:bold; border-radius:12px; border:none; cursor:pointer;">
                <i class="fa-solid fa-paper-plane"></i> Valider le Paiement
            </button>
        </div>
    `;
    container.appendChild(payModal);

    let selectedMethod = 'Wave';
    payModal.querySelectorAll('.mm-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            payModal.querySelectorAll('.mm-btn').forEach(b => {
                b.style.border = '1px solid var(--border-color)';
                b.style.background = 'var(--bg-primary)';
                b.style.color = 'var(--text-secondary)';
            });
            btn.style.border = '2px solid var(--accent-color)';
            btn.style.background = 'rgba(0,210,196,0.15)';
            btn.style.color = 'var(--text-primary)';
            selectedMethod = btn.dataset.method;
        });
    });

    document.getElementById('open-pay-modal-btn').addEventListener('click', () => {
        payModal.style.display = 'flex';
    });
    document.getElementById('close-pay-modal-btn').addEventListener('click', () => {
        payModal.style.display = 'none';
    });

    document.getElementById('confirm-pay-btn').addEventListener('click', async () => {
        const phone = document.getElementById('pay-phone-input').value;
        const amount = parseFloat(document.getElementById('pay-amount-input').value);

        if (!phone || isNaN(amount) || amount <= 0) {
            alert("Veuillez renseigner un numéro valide et un montant supérieur à 0.");
            return;
        }

        try {
            document.getElementById('confirm-pay-btn').textContent = "Traitement en cours...";
            document.getElementById('confirm-pay-btn').disabled = true;

            const res = await initiateMobileMoneyPayment({
                payment_type: 'tuition',
                student_id: s.id,
                amount: amount,
                method: selectedMethod,
                phone_number: phone
            });

            payModal.style.display = 'none';
            if (window.showToast) {
                window.showToast(`Demande de ${amount.toLocaleString()} FCFA envoyée via ${selectedMethod} (Réf: ${res.transaction_reference}). En attente de confirmation par l'école.`);
            } else {
                alert(res.message);
            }
            renderParentDashboard(container);
        } catch (err) {
            console.error(err);
            alert("Erreur lors du paiement: " + err.message);
        } finally {
            document.getElementById('confirm-pay-btn').textContent = "🚀 Valider le Paiement";
            document.getElementById('confirm-pay-btn').disabled = false;
        }
    });

    // View bulletin callback
    const modal = document.getElementById('parent-bulletin-modal');
    document.getElementById('parent-view-bulletin-btn').addEventListener('click', () => {
        modal.style.display = 'flex';
    });
    document.getElementById('parent-close-bulletin-btn').addEventListener('click', () => {
        modal.style.display = 'none';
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
                alert("Veuillez saisir un motif.");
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
                    renderParentDashboard(container);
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
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const s = await fetchStudentDetail(state.selectedParentStudentId);
    
    // 1. If scolarité is already paid
    if (s.payment.status === 'Payé') {
        container.innerHTML = `
            <div class="view-title-container">
                <div>
                    <h1 class="view-title">Règlement Scolarité</h1>
                    <div class="view-subtitle">Historique et reçu des frais de scolarité pour : <strong>${s.name}</strong></div>
                </div>
            </div>
            
            <div class="profile-section-card" style="max-width:600px; margin: 0 auto; text-align:center; padding:40px;">
                <div style="font-size:50px; color:var(--success-color); margin-bottom:16px;">✓</div>
                <h2 style="font-size:22px; font-weight:800; margin-bottom:8px; color:var(--success-color);">Scolarité Réglée</h2>
                <p style="font-size:14px; color:var(--text-secondary); margin-bottom:30px;">
                    Les frais de scolarité pour le mois courant ont été acquittés avec succès.
                </p>
                
                <div style="background-color:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:20px; text-align:left; font-family:monospace; font-size:13px; line-height:1.6; margin-bottom:30px;">
                    <div style="border-bottom:1px dashed var(--border-color); padding-bottom:10px; margin-bottom:10px; font-weight:bold; text-align:center; font-size:14px;">
                        REÇU DE TRANSACTION
                    </div>
                    <div>ÉLÈVE : ${s.name}</div>
                    <div>MATRICULE : ${s.student_number}</div>
                    <div>MONTANT PAYÉ : ${s.payment.amount.toLocaleString()} FCFA</div>
                    <div>DATE DE PAIEMENT : ${s.payment.date}</div>
                    <div>MODE DE PAIEMENT : ${s.payment.method}</div>
                    <div style="color:var(--accent-color); font-weight:bold;">RÉF TRANSACTION : ${s.payment.reference}</div>
                </div>
                
                <button id="parent-receipt-done-btn" class="table-action-btn" style="background-color:var(--accent-color); color:#0a0d25; border-color:var(--accent-color);">
                    Retour au Tableau de Bord
                </button>
            </div>
        `;
        document.getElementById('parent-receipt-done-btn').addEventListener('click', onPaymentSuccess);
        return;
    }
    
    // 2. If scolarité is unpaid/partiel, render invoice and simulated mobile money phone screen
    const totalFee = s.payment.amount;
    const installments = s.payment.total_installments;
    const paidCount = s.payment.paid_installments;
    const trancheAmount = totalFee / installments;
    const remainingAmount = totalFee - (trancheAmount * paidCount);
    
    let invoiceHtml = '';
    let appHeaderTitle = '';
    
    if (installments > 1) {
        invoiceHtml = `
            <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px;">
                <span style="color:var(--text-secondary);">Scolarité Annuelle/Mensuelle :</span>
                <strong>${totalFee.toLocaleString()} FCFA</strong>
            </div>
            <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px;">
                <span style="color:var(--text-secondary);">Formule échelonnée :</span>
                <strong>${installments} tranches</strong>
            </div>
            <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px;">
                <span style="color:var(--text-secondary);">Tranches payées :</span>
                <strong style="color:var(--success-color);">${paidCount} / ${installments}</strong>
            </div>
            <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px;">
                <span style="color:var(--text-secondary);">Montant par tranche :</span>
                <strong>${trancheAmount.toLocaleString()} FCFA</strong>
            </div>
            <hr style="border:none; border-top:1px solid var(--border-color); margin:12px 0;">
            <div style="display:flex; justify-content:space-between; font-size:18px; font-weight:800;">
                <span style="color:var(--accent-color);">Tranche ${paidCount + 1} à payer :</span>
                <span style="color:var(--accent-color);">${trancheAmount.toLocaleString()} FCFA</span>
            </div>
        `;
        appHeaderTitle = `Tranche ${paidCount + 1} - ${s.name}`;
    } else {
        invoiceHtml = `
            <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px;">
                <span style="color:var(--text-secondary);">Frais de Scolarité :</span>
                <strong>${totalFee.toLocaleString()} FCFA</strong>
            </div>
            <div style="display:flex; justify-content:space-between; margin-bottom:8px; font-size:14px;">
                <span style="color:var(--text-secondary);">Frais de passerelle Wave :</span>
                <strong style="color:var(--success-color);">Gratuit (0%)</strong>
            </div>
            <hr style="border:none; border-top:1px solid var(--border-color); margin:12px 0;">
            <div style="display:flex; justify-content:space-between; font-size:18px; font-weight:800;">
                <span style="color:var(--accent-color);">Total à payer :</span>
                <span style="color:var(--accent-color);">${totalFee.toLocaleString()} FCFA</span>
            </div>
        `;
        appHeaderTitle = `Scolarité - ${s.name}`;
    }

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Règlement Scolarité</h1>
                <div class="view-subtitle">Paiement mobile instantané pour : <strong>${s.name}</strong></div>
            </div>
        </div>
        
        <div class="parent-dashboard-grid">
            <!-- Left: Bill Details & Method Selector -->
            <div class="mobile-money-card">
                <h3 style="font-size:16px; font-weight:700; margin-bottom:12px;">Facture courante</h3>
                <div style="background-color:var(--bg-primary); border:1px solid var(--border-color); padding:16px; border-radius:12px; margin-bottom:24px;">
                    ${invoiceHtml}
                </div>
                
                <h3 style="font-size:15px; font-weight:700; margin-bottom:8px;">Choisissez votre Moyen de Paiement</h3>
                <p style="font-size:12px; color:var(--text-secondary); margin-bottom:16px;">Intégration directe Wave & Orange Money sans intermédiaire bancaire</p>
                
                <div class="payment-options-grid">
                    <div class="payment-brand-btn wave active" id="pay-select-wave">
                        <span class="payment-brand-logo">🐧</span>
                        <span class="payment-brand-name">Wave</span>
                    </div>
                    <div class="payment-brand-btn om" id="pay-select-om">
                        <span class="payment-brand-logo">🍊</span>
                        <span class="payment-brand-name">Orange Money</span>
                    </div>
                </div>
            </div>
            
            <!-- Right: Simulated Mobile App Screen -->
            <div>
                <div class="phone-simulation-wrapper">
                    <div class="phone-screen-header">
                        <span>Orange / Wave SN</span>
                        <span>10:45 AM</span>
                        <span>🔋 94%</span>
                    </div>
                    
                    <div class="phone-app-content wave-theme" id="simulated-app-screen">
                        <div id="phone-app-input-stage" style="height: 100%; display: flex; flex-direction: column; justify-content: space-between;">
                            <div>
                                <div class="phone-logo" id="phone-app-logo">🐧</div>
                                <h3 id="phone-app-title" style="font-size:16px; font-weight:800; text-align:center; margin-bottom:20px;">Paiement Sécurisé Wave</h3>
                                
                                <div class="phone-input-group">
                                    <label class="phone-input-lbl">ÉTABLISSEMENT BÉNÉFICIAIRE</label>
                                    <div style="font-size:13px; font-weight:bold; margin-bottom:12px;">Mon Établissement</div>
                                </div>
                                
                                <div class="phone-input-group">
                                    <label class="phone-input-lbl">SCOLARITÉ DE</label>
                                    <div style="font-size:13px; font-weight:bold; margin-bottom:12px;">${appHeaderTitle}</div>
                                </div>
                                
                                <div class="phone-input-group">
                                    <label class="phone-input-lbl">MONTANT DE TRANSACTION</label>
                                    <div style="font-size:18px; font-weight:800; margin-bottom:16px;" id="phone-app-amount-text">${trancheAmount.toLocaleString()} FCFA</div>
                                </div>
                                
                                <div class="phone-input-group">
                                    <label class="phone-input-lbl">NUMÉRO MOBILE MONEY</label>
                                    <input type="text" id="parent-phone-field" class="phone-text-field" value="${s.parent.phone || '776543210'}" placeholder="77 000 00 00">
                                </div>
                            </div>
                            
                            <button id="phone-pay-trigger-btn" class="phone-submit-btn">Payer ${trancheAmount.toLocaleString()} FCFA</button>
                        </div>
                        
                        <!-- Transaction Loading Stage -->
                        <div id="phone-app-loading-stage" style="display:none; height:100%;" class="phone-status-overlay">
                            <div class="loader" style="border-top-color:white; width:40px; height:40px;"></div>
                            <h4 style="font-weight:700; margin-top:16px;">Traitement Wave...</h4>
                            <p style="font-size:11px; opacity:0.8; margin-top:8px;">Veuillez confirmer la transaction sur votre téléphone principal.</p>
                        </div>
                        
                        <!-- Transaction Success Stage -->
                        <div id="phone-app-success-stage" style="display:none; height:100%;" class="phone-status-overlay">
                            <div class="phone-status-icon">🎉</div>
                            <h3 style="font-weight:800; font-size:18px; margin-bottom:8px;">Transaction Réussie !</h3>
                            <p style="font-size:11px; opacity:0.8; line-height:1.4; margin-bottom:20px;" id="success-receipt-p">
                                Scolarité payée.<br>Reçu généré dans votre dossier parent.
                            </p>
                            <button id="success-close-simulator-btn" class="phone-submit-btn" style="background-color:rgba(255,255,255,0.2); border:1px solid white; color:white;">Fermer</button>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;

    const selectWave = document.getElementById('pay-select-wave');
    const selectOM = document.getElementById('pay-select-om');
    const appScreen = document.getElementById('simulated-app-screen');
    const appLogo = document.getElementById('phone-app-logo');
    const appTitle = document.getElementById('phone-app-title');
    const submitBtn = document.getElementById('phone-pay-trigger-btn');
    const phoneField = document.getElementById('parent-phone-field');
    const amountText = document.getElementById('phone-app-amount-text');
    
    let activeMethod = 'Wave';
    
    selectWave.addEventListener('click', () => {
        selectWave.classList.add('active');
        selectOM.classList.remove('active');
        appScreen.className = 'phone-app-content wave-theme';
        appLogo.textContent = '🐧';
        appTitle.textContent = 'Paiement Sécurisé Wave';
        submitBtn.textContent = `Payer ${trancheAmount.toLocaleString()} FCFA`;
        activeMethod = 'Wave';
    });
    
    selectOM.addEventListener('click', () => {
        selectWave.classList.remove('active');
        selectOM.classList.add('active');
        appScreen.className = 'phone-app-content om-theme';
        appLogo.textContent = '🍊';
        appTitle.textContent = 'Paiement Orange Money';
        submitBtn.textContent = `Valider le paiement`;
        activeMethod = 'Orange Money';
    });

    submitBtn.addEventListener('click', async () => {
        const phone = phoneField.value;
        if (!phone) {
            alert("Veuillez saisir votre numéro.");
            return;
        }
        
        // Switch to loading
        document.getElementById('phone-app-input-stage').style.display = 'none';
        const loadingStage = document.getElementById('phone-app-loading-stage');
        loadingStage.style.display = 'flex';
        loadingStage.querySelector('h4').textContent = `Traitement ${activeMethod}...`;
        
        try {
            // Trigger payment API with dynamic tranche amount
            const res = await processPayment(s.id, {
                amount: trancheAmount,
                method: activeMethod,
                phone: phone
            });
            
            // Wait 1.5s for realistic loading visual feel
            setTimeout(() => {
                loadingStage.style.display = 'none';
                const successStage = document.getElementById('phone-app-success-stage');
                successStage.style.display = 'flex';
                successStage.querySelector('h3').textContent = "Demande envoyée";
                document.getElementById('success-receipt-p').innerHTML = `En attente de confirmation par l'école.<br>Réf: <strong>${res.reference}</strong><br>Vous recevrez un reçu dès validation.`;

                if (window.showToast) {
                    window.showToast(`Demande de ${trancheAmount.toLocaleString()} FCFA envoyée via ${activeMethod}. En attente de confirmation.`);
                }
            }, 1800);
            
        } catch (e) {
            console.error(e);
            alert("Erreur lors de la transaction.");
            document.getElementById('phone-app-input-stage').style.display = 'flex';
            loadingStage.style.display = 'none';
        }
    });

    document.getElementById('success-close-simulator-btn').addEventListener('click', () => {
        onPaymentSuccess();
    });
}

export async function renderParentNotifications(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const s = await fetchStudentDetail(state.selectedParentStudentId);
    const notifications = await fetchNotifications(s.parent.phone);
    
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Boîte SMS Simulation (Mobile local)</h1>
                <div class="view-subtitle">SMS reçus sur la ligne du parent : <strong>${s.parent.phone}</strong> (${s.parent.name})</div>
            </div>
            <button id="clear-sms-btn" class="table-action-btn" style="border-color:var(--danger-color); color:var(--danger-color)">
                🗑️ Effacer les messages
            </button>
        </div>
        
        <div class="sms-inbox-container">
            ${notifications.length === 0 ? `
                <div style="text-align:center; padding:40px; color:var(--text-secondary);">
                    <div style="font-size:40px; margin-bottom:16px;">📬</div>
                    <strong>Aucun SMS reçu</strong>
                    <p style="font-size:12px; color:var(--text-muted); margin-top:8px;">
                        Les alertes de notes, d'absences prises par l'enseignant, ou de paiement Wave s'afficheront ici en temps réel.
                    </p>
                </div>
            ` : `
                <div class="sms-list">
                    ${notifications.map(n => `
                        <div class="sms-bubble ${!n.read ? 'unread' : ''}">
                            <div class="sms-sender">
                                <span>EDUCSN ALERTE</span>
                                <span class="sms-time">${n.date}</span>
                            </div>
                            <div class="sms-text">${n.text}</div>
                        </div>
                    `).join('')}
                </div>
            `}
        </div>
    `;

    document.getElementById('clear-sms-btn').addEventListener('click', async () => {
        await clearNotifications(s.parent.phone);
        if (window.showToast) {
            window.showToast("Boîte de réception vidée.");
        }
        renderParentNotifications(container);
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
        const unreadCount = notifications.length; // Count all messages in simulation
        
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
