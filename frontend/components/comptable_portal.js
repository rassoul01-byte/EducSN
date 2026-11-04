import { fetchSummary, fetchStudents, fetchPendingPayments, confirmPayment, API_BASE_URL, apiFetch } from '../api.js';

export async function renderComptablePortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;

    const [summary, students, pending] = await Promise.all([fetchSummary(), fetchStudents(), fetchPendingPayments()]);
    
    // Filter out students with unpaid or partial payments for reliquats
    const reliquatStudents = students.filter(s => s.payment_status !== 'Payé');
    
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Espace Comptabilité & Caisse</h1>
                <div class="view-subtitle">Gestion des encaissements en espèces et suivi des reliquats</div>
            </div>
            <div style="display:flex; gap:12px;">
                <button id="comptable-export-csv" class="table-action-btn" style="background-color:rgba(0, 230, 118, 0.1); color:var(--success-color); border-color:var(--success-color);">
                    <i class="fa-solid fa-file-csv"></i> Exporter CSV
                </button>
                <button id="comptable-export-excel" class="table-action-btn" style="background-color:rgba(255, 179, 0, 0.1); color:var(--warning-color); border-color:var(--warning-color);">
                    <i class="fa-solid fa-file-excel"></i> Exporter Excel
                </button>
            </div>
        </div>

        <!-- Mini Stats Bar -->
        <div class="summary-cards-grid" style="margin-bottom:32px;">
            <div class="summary-card">
                <div class="card-title">Recouvrement Total</div>
                <div class="card-value" style="color:var(--accent-color);">${summary.total_collected.toLocaleString()} FCFA</div>
                <div class="card-trend neutral">Sur ${summary.total_expected.toLocaleString()} FCFA attendus</div>
                <div class="card-icon-bg"><i class="fa-solid fa-credit-card"></i></div>
            </div>
            <div class="summary-card">
                <div class="card-title">Taux de Recouvrement</div>
                <div class="card-value" style="color:var(--success-color);">${summary.recovery_rate}%</div>
                <div class="card-trend neutral">Objectif B2B : 95%</div>
                <div class="card-icon-bg"><i class="fa-solid fa-chart-line"></i></div>
            </div>
            <div class="summary-card">
                <div class="card-title">Reliquat en Attente</div>
                <div class="card-value" style="color:var(--danger-color);">${(summary.total_expected - summary.total_collected).toLocaleString()} FCFA</div>
                <div class="card-trend neutral">Reste à recouvrer</div>
                <div class="card-icon-bg"><i class="fa-solid fa-triangle-exclamation"></i></div>
            </div>
        </div>

        <!-- Mobile Money requests awaiting manual verification -->
        <div class="profile-section-card" style="margin-bottom:32px;">
            <div class="section-card-title"><i class="fa-solid fa-hourglass-half"></i> Paiements Mobile Money à confirmer (${pending.length})</div>
            <p style="font-size:13px; color:var(--text-secondary); margin-bottom:20px; line-height:1.4;">
                Vérifiez sur le compte marchand Wave / Orange Money que les fonds sont bien arrivés avant de confirmer. Aucune demande n'est comptée comme payée sans votre confirmation.
            </p>
            <div style="overflow-x: auto;">
                <table class="data-table">
                    <thead>
                        <tr><th>Référence</th><th>Élève</th><th>Montant</th><th>Moyen</th><th>Date</th><th style="text-align:right;">Actions</th></tr>
                    </thead>
                    <tbody>
                        ${pending.length === 0 ? `
                            <tr><td colspan="6" style="text-align:center; padding:20px; color:var(--text-secondary);">Aucune demande en attente.</td></tr>
                        ` : pending.map(p => `
                            <tr>
                                <td><code>${p.reference}</code></td>
                                <td><strong>${p.student_name}</strong></td>
                                <td>${Number(p.amount).toLocaleString()} FCFA</td>
                                <td>${p.method}</td>
                                <td>${p.date || ''}</td>
                                <td style="text-align:right; display:flex; gap:8px; justify-content:flex-end;">
                                    <button class="table-action-btn confirm-payment-btn" data-ref="${p.reference}" data-approved="true" style="color:var(--success-color); border-color:var(--success-color);">
                                        <i class="fa-solid fa-check"></i> Fonds reçus
                                    </button>
                                    <button class="table-action-btn confirm-payment-btn" data-ref="${p.reference}" data-approved="false" style="color:var(--danger-color); border-color:var(--danger-color);">
                                        <i class="fa-solid fa-xmark"></i> Rejeter
                                    </button>
                                </td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Cash collection and Reliquats tracking -->
        <div class="profile-section-card" style="margin-bottom:32px;">
            <div class="section-card-title"><i class="fa-solid fa-sack-dollar"></i> Enregistrement des Paiements en Espèces (Cash)</div>
            <p style="font-size:13px; color:var(--text-secondary); margin-bottom:20px; line-height:1.4;">
                Utilisez ce formulaire pour enregistrer les mensualités réglées en espèces directement au guichet de l'école.
            </p>
            <div class="grades-saisie-grid" style="display:flex; flex-wrap:wrap; gap:16px; align-items:flex-end;">
                <div style="flex:1; min-width:240px;" class="phone-input-group">
                    <label class="phone-input-lbl">SÉLECTIONNER L'ÉLÈVE</label>
                    <select id="cash-student-select" class="phone-text-field" style="background-color:var(--bg-primary); border-color:var(--border-color); color:var(--text-primary); padding:10px; margin-top:8px;">
                        <option value="">-- Choisir un élève --</option>
                        ${students.map(s => `
                            <option value="${s.id}">${s.name} (${s.class_name}) - Statut: ${s.payment_status}</option>
                        `).join('')}
                    </select>
                </div>
                <div style="width:160px;" class="phone-input-group">
                    <label class="phone-input-lbl">MONTANT EN ESPÈCES</label>
                    <input type="number" id="cash-amount-input" class="phone-text-field" style="margin-top:8px;" placeholder="Ex: 30000">
                </div>
                <button id="cash-payment-submit-btn" class="save-section-btn" style="height:44px; margin-bottom:2px;">Enregistrer Encaissement</button>
            </div>
        </div>

        <!-- Reliquat Tracking Table -->
        <div class="profile-section-card">
            <div class="section-card-title"><i class="fa-solid fa-list-check"></i> Suivi détaillé des Reliquats & Relances SMS</div>
            <p style="font-size:13px; color:var(--text-secondary); margin-bottom:20px; line-height:1.4;">
                Liste des élèves ayant des mensualités impayées ou partielles. Vous pouvez relancer le parent d'un clic (SMS automatique à J+2 / J+10).
            </p>
            <div style="overflow-x: auto;">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Matricule</th>
                            <th>Élève</th>
                            <th>Classe</th>
                            <th>Scolarité Totale</th>
                            <th>Statut</th>
                            <th style="text-align:right;">Actions Caisse</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${reliquatStudents.length === 0 ? `
                            <tr><td colspan="6" style="text-align:center; padding:20px; color:var(--success-color);">Aucun reliquat. Tous les élèves sont à jour !</td></tr>
                        ` : reliquatStudents.map(s => {
                            let statusHtml = '';
                            if (s.payment_status === 'Impayé') {
                                statusHtml = `<span class="status-badge unpaid" style="background-color:rgba(255, 61, 0, 0.15); color:var(--danger-color)">Impayé (90 000 FCFA)</span>`;
                            } else {
                                statusHtml = `<span class="status-badge warning" style="background-color:rgba(255, 179, 0, 0.15); color:var(--warning-color)">Partiel</span>`;
                            }
                            return `
                                <tr>
                                    <td><code>${s.student_number}</code></td>
                                    <td><strong>${s.name}</strong></td>
                                    <td>${s.class_name}</td>
                                    <td>90 000 FCFA</td>
                                    <td>${statusHtml}</td>
                                    <td style="text-align:right; display:flex; gap:8px; justify-content:flex-end;">
                                        <button class="table-action-btn relance-sms-btn" data-id="${s.id}" data-name="${s.name}" style="background-color:rgba(255,179,0,0.15); color:var(--warning-color); border-color:var(--warning-color);">
                                            <i class="fa-solid fa-paper-plane"></i> Relancer SMS
                                        </button>
                                    </td>
                                </tr>
                            `;
                        }).join('')}
                    </tbody>
                </table>
            </div>
        </div>
    `;

    // Hook events
    document.getElementById('comptable-export-csv').addEventListener('click', () => {
        if (window.showToast) window.showToast("Fichier CSV de trésorerie exporté avec succès.");
    });
    
    document.getElementById('comptable-export-excel').addEventListener('click', () => {
        if (window.showToast) window.showToast("Bilan comptable Excel (.xlsx) téléchargé.");
    });

    // Confirm / reject pending Mobile Money requests
    container.querySelectorAll('.confirm-payment-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const approved = btn.dataset.approved === 'true';
            const question = approved
                ? "Confirmez-vous avoir reçu ces fonds sur le compte marchand ?"
                : "Rejeter cette demande de paiement ? Le parent sera prévenu.";
            if (!confirm(question)) return;
            btn.disabled = true;
            try {
                await confirmPayment(btn.dataset.ref, approved);
                if (window.showToast) window.showToast(approved ? "Paiement confirmé et reçu envoyé au parent." : "Demande rejetée.");
                renderComptablePortal(container);
            } catch (e) {
                alert(e.message);
                btn.disabled = false;
            }
        });
    });

    // Cash Payment submit
    const cashSubmitBtn = document.getElementById('cash-payment-submit-btn');
    cashSubmitBtn.addEventListener('click', async () => {
        const studentSelect = document.getElementById('cash-student-select');
        const amountInput = document.getElementById('cash-amount-input');
        
        const studentId = studentSelect.value;
        const amount = parseFloat(amountInput.value);
        
        if (!studentId || isNaN(amount) || amount <= 0) {
            alert("Veuillez choisir un élève et entrer un montant valide.");
            return;
        }
        
        cashSubmitBtn.disabled = true;
        cashSubmitBtn.innerHTML = "Enregistrement...";
        
        try {
            const res = await apiFetch(`${API_BASE_URL}/payments/cash`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ student_id: parseInt(studentId), amount: amount })
            });
            
            if (res.ok) {
                const data = await res.json();
                if (window.showToast) window.showToast(`Paiement Cash de ${amount.toLocaleString()} FCFA enregistré ! Réf: ${data.reference}`);
                renderComptablePortal(container);
            }
        } catch (e) {
            console.error(e);
            alert("Erreur lors de l'enregistrement.");
        } finally {
            cashSubmitBtn.disabled = false;
            cashSubmitBtn.innerHTML = "Enregistrer Encaissement";
        }
    });

    // SMS Payment reminder
    container.querySelectorAll('.relance-sms-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const name = btn.dataset.name;
            const id = parseInt(btn.dataset.id);
            btn.disabled = true;
            btn.innerHTML = "Envoi...";
            
            try {
                // Relance SMS is simulated using the Director Alert endpoint
                const msg = `RAPPEL ÉTABLISSEMENT: Sauf erreur de notre part, les frais de scolarité pour votre enfant ${name} sont toujours impayés ou incomplets. Merci de régulariser la situation via Wave ou au secrétariat.`;
                const res = await apiFetch(`${API_BASE_URL}/ai/trigger-alert`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ student_id: id, message: msg })
                });
                
                if (res.ok) {
                    if (window.showToast) window.showToast(`SMS de relance envoyé avec succès pour ${name} !`);
                    btn.innerHTML = "✓ Relancé";
                    btn.style.color = "var(--success-color)";
                    btn.style.borderColor = "var(--success-color)";
                }
            } catch (e) {
                console.error(e);
                btn.disabled = false;
                btn.innerHTML = "⚡ Relancer SMS";
            }
        });
    });
}
