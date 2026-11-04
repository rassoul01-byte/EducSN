import { fetchSummary, fetchClasses, fetchStudents, fetchStudentDetail, fetchDropoutRisk, triggerAlert, API_BASE_URL, apiFetch } from '../api.js';
import { openStudentImportModal } from './import_students_modal.js';
import { state } from '../app.js';

let attendanceChart = null;
let paymentChart = null;

export async function renderDirectorDashboard(container, onViewProfile) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const summary = await fetchSummary();
    const risks = await fetchDropoutRisk();
    
    // Fetch pending justifications under CCTF v2
    const justifRes = await apiFetch(`${API_BASE_URL}/director/justifications`);
    const justifications = justifRes.ok ? await justifRes.json() : [];
    
    // Top 3 highest risk students
    const topRisks = risks.slice(0, 3);
    
    container.innerHTML = `
        <div class="view-title-container" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
            <div>
                <h1 class="view-title">Tableau de Bord Directeur</h1>
                <div class="view-subtitle">Aperçu analytique de l'établissement en temps réel</div>
            </div>
            <button id="director-import-students-btn" class="save-section-btn" style="background:var(--accent-color); color:white; font-weight:800; padding:10px 20px; border-radius:10px; border:none; box-shadow:0 4px 14px rgba(21,128,61,0.25);">
                <i class="fa-solid fa-file-excel"></i> Importer des Élèves (Excel/CSV)
            </button>
        </div>
        
        <!-- Summary Cards Grid -->
        <div class="summary-cards-grid">
            <div class="summary-card">
                <div class="card-title">Élèves Inscrits</div>
                <div class="card-value">${summary.total_students}</div>
                <div class="card-trend neutral"><i class="fa-solid fa-location-dot"></i> ${summary.school_name || 'Mon Établissement'}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-school"></i></div>
            </div>
            
            <div class="summary-card">
                <div class="card-title">Moyenne Générale</div>
                <div class="card-value">${summary.general_average}/20</div>
                <div class="card-trend up"><i class="fa-solid fa-arrow-up"></i> +0.4 ce trimestre</div>
                <div class="card-icon-bg"><i class="fa-solid fa-chart-line"></i></div>
            </div>
            
            <div class="summary-card">
                <div class="card-title">Taux de Présence</div>
                <div class="card-value">${summary.attendance_rate}%</div>
                <div class="card-trend up"><i class="fa-solid fa-arrow-up"></i> +1.2% ce mois</div>
                <div class="card-icon-bg"><i class="fa-solid fa-calendar-days"></i></div>
            </div>
            
            <div class="summary-card">
                <div class="card-title">Recouvrement Frais</div>
                <div class="card-value">${summary.recovery_rate}%</div>
                <div class="card-trend up"><i class="fa-solid fa-arrow-up"></i> Wave & OM natif</div>
                <div class="card-icon-bg"><i class="fa-solid fa-credit-card"></i></div>
            </div>
        </div>
        
        <!-- Financial Card & Total Collected -->
        <div class="summary-card" style="margin-bottom:32px; background: var(--card-bg); border: 1.5px solid var(--border-color);">
            <div class="card-title" style="color:var(--accent-color)">Fonds Scolaires Récoltés</div>
            <div style="display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:16px;">
                <div>
                    <div class="card-value" style="font-size:38px; color:var(--accent-color)">${summary.total_collected.toLocaleString()} FCFA</div>
                    <div style="font-size:12px; color:var(--text-secondary); margin-top:6px;">Objectif budgétaire : ${summary.total_expected.toLocaleString()} FCFA (Frais mensuels à 90 000 FCFA/élève)</div>
                </div>
                <div style="background:rgba(255,255,255,0.05); padding:8px 16px; border-radius:12px; border:1px solid var(--border-color);">
                    <span style="font-size:12px; color:var(--text-secondary);">Reste à recouvrer :</span>
                    <strong style="color:var(--danger-color); font-size:15px; margin-left:6px;">${(summary.total_expected - summary.total_collected).toLocaleString()} FCFA</strong>
                </div>
            </div>
        </div>
        
        <!-- Charts Grid -->
        <div class="charts-grid">
            <div class="chart-card">
                <div class="chart-header">
                    <h3 class="chart-title">Taux d'Assiduité Global (15 derniers jours)</h3>
                </div>
                <div class="chart-canvas-container">
                    <canvas id="attendance-history-canvas"></canvas>
                </div>
            </div>
            
            <div class="chart-card">
                <div class="chart-header">
                    <h3 class="chart-title">Paiements Mobile Money</h3>
                </div>
                <div class="chart-canvas-container">
                    <canvas id="payments-breakdown-canvas"></canvas>
                </div>
            </div>
        </div>
        
        <!-- AI Predictive Risk Dashboard Section -->
        <div class="ai-risk-dashboard-card">
            <div class="ai-header">
                <span class="ai-badge">IA Prédictive</span>
                <h3 class="chart-title" style="margin: 0;">Détection Précoce du Décrochage Scolaire</h3>
                <span style="font-size:12px; color:var(--text-secondary); margin-left:auto;">Algorithme : Assiduité + Notes</span>
            </div>
            
            <p style="font-size:13px; color:var(--text-secondary); margin-bottom:16px; line-height:1.4;">
                Notre modèle analyse en temps réel la corrélation entre les absences répétées et la baisse des notes moyennes pour identifier les élèves à risque de décrochage.
            </p>
            
            <div style="overflow-x: auto;">
                <table class="ai-risk-table">
                    <thead>
                        <tr>
                            <th>Élève</th>
                            <th>Classe</th>
                            <th>Moyenne</th>
                            <th>Absences</th>
                            <th>Niveau de Risque</th>
                            <th>Facteur Principal</th>
                            <th style="text-align:right;">Actions Démo</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${topRisks.map(r => {
                            const barColor = r.risk_score >= 70 ? 'var(--danger-color)' : 'var(--warning-color)';
                            return `
                            <tr>
                                <td>
                                    <strong style="cursor:pointer; color:var(--accent-color);" class="student-profile-link" data-id="${r.student_id}">${r.name}</strong>
                                </td>
                                <td>${r.class_name}</td>
                                <td><strong>${r.average !== null ? r.average + "/20" : "N/A"}</strong></td>
                                <td><span style="color:var(--danger-color); font-weight:600;">${r.absences} cours</span></td>
                                <td>
                                    <div class="risk-meter-container">
                                        <div class="risk-bar-bg">
                                            <div class="risk-bar-fill" style="width: ${r.risk_score}%; background-color: ${barColor};"></div>
                                        </div>
                                        <span class="risk-percentage" style="color: ${barColor};">${r.risk_score}%</span>
                                    </div>
                                </td>
                                <td style="font-size:12px; color:var(--text-secondary); max-width:240px; text-overflow:ellipsis; overflow:hidden; white-space:nowrap;" title="${r.factors}">
                                    ${r.factors}
                                </td>
                                <td style="text-align:right;">
                                    <button class="send-alert-btn alert-trigger-btn" data-id="${r.student_id}" data-name="${r.name}">
                                        ⚡ Alerter Parent
                                    </button>
                                </td>
                            </tr>
                            `;
                        }).join('')}
                </table>
            </div>
        </div>

        <!-- CCTF v2: Pending Justifications validation section -->
        <div class="chart-card" style="margin-bottom: 32px;">
            <div class="chart-header">
                <h3 class="chart-title">📨 Justifications d'Absence en Attente</h3>
                <span class="badge-alert-count" style="display:${justifications.length > 0 ? 'inline-block' : 'none'}; position:static;">${justifications.length}</span>
            </div>
            <p style="font-size:13px; color:var(--text-secondary); margin-bottom:16px; line-height:1.4;">
                Absences signalées par les enseignants pour lesquelles les parents ont déposé un motif de justification. Les approuver changera l'état de l'absence en "Justifiée" et diminuera le score de risque de décrochage.
            </p>
            <div style="overflow-x: auto;">
                <table class="ai-risk-table">
                    <thead>
                        <tr>
                            <th>Élève</th>
                            <th>Classe</th>
                            <th>Date Absence</th>
                            <th>Motif Justificatif</th>
                            <th style="text-align:right;">Décision</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${justifications.length === 0 ? `
                            <tr><td colspan="5" style="text-align:center; padding:20px; color:var(--text-secondary);">Aucun justificatif en attente de traitement.</td></tr>
                        ` : justifications.map(j => `
                            <tr id="justif-row-${j.attendance_id}">
                                <td><strong>${j.student_name}</strong></td>
                                <td>${j.class_name}</td>
                                <td><code>${j.date}</code></td>
                                <td style="font-size:13px; color:var(--text-secondary);">${j.text || 'Aucun motif fourni'}</td>
                                <td style="text-align:right; white-space:nowrap; display:flex; gap:8px; justify-content:flex-end;">
                                    <button class="table-action-btn justif-approve-btn" data-id="${j.attendance_id}" style="background-color:rgba(0, 230, 118, 0.15); color:var(--success-color); border-color:var(--success-color)">Approuver</button>
                                    <button class="table-action-btn justif-reject-btn" data-id="${j.attendance_id}" style="background-color:rgba(255, 61, 0, 0.15); color:var(--danger-color); border-color:var(--danger-color)">Rejeter</button>
                                </td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
        </div>
    `;
    
    // Attach click events to student profile links in AI list
    const importBtn = document.getElementById('director-import-students-btn');
    if (importBtn) {
        importBtn.addEventListener('click', () => {
            openStudentImportModal(() => renderDirectorDashboard(container, onViewProfile));
        });
    }

    container.querySelectorAll('.student-profile-link').forEach(link => {
        link.addEventListener('click', () => {
            onViewProfile(parseInt(link.dataset.id));
        });
    });

    // Attach click events to justification decisions under CCTF v2
    container.querySelectorAll('.justif-approve-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.dataset.id;
            btn.disabled = true;
            try {
                const res = await apiFetch(`${API_BASE_URL}/director/justifications/${id}/validate`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ approved: true })
                });
                if (res.ok) {
                    if (window.showToast) window.showToast("Absence excusée avec succès !");
                    renderDirectorDashboard(container, onViewProfile);
                }
            } catch (e) {
                console.error(e);
            }
        });
    });

    container.querySelectorAll('.justif-reject-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const id = btn.dataset.id;
            btn.disabled = true;
            try {
                const res = await apiFetch(`${API_BASE_URL}/director/justifications/${id}/validate`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ approved: false })
                });
                if (res.ok) {
                    if (window.showToast) window.showToast("Justificatif refusé.");
                    renderDirectorDashboard(container, onViewProfile);
                }
            } catch (e) {
                console.error(e);
            }
        });
    });

    // Attach click events to Alert Parent button
    container.querySelectorAll('.alert-trigger-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const studentId = parseInt(btn.dataset.id);
            const studentName = btn.dataset.name;
            
            btn.disabled = true;
            btn.innerHTML = '⚡ Envoi...';
            
            try {
                const message = `Alerte de l'établissement: Nous constatons des absences répétées et une baisse des notes pour votre enfant ${studentName}. Merci de contacter le professeur principal au plus vite.`;
                const res = await triggerAlert({ student_id: studentId, message });
                
                btn.className = 'send-alert-btn sent';
                btn.innerHTML = '✓ Envoyé';
                if (window.showToast) {
                    window.showToast(`SMS urgent envoyé avec succès au parent de ${studentName} !`);
                }
            } catch (e) {
                console.error(e);
                btn.disabled = false;
                btn.innerHTML = '⚡ Alerter Parent';
                alert("Erreur lors de l'envoi de l'alerte.");
            }
        });
    });

    // Initialize Chart.js
    initCharts(summary);
}

function initCharts(summary) {
    // 1. Line Chart: Attendance History
    const attCtx = document.getElementById('attendance-history-canvas');
    if (attCtx) {
        if (attendanceChart) attendanceChart.destroy();
        
        const labels = summary.attendance_history.map(h => h.date);
        const data = summary.attendance_history.map(h => h.rate);
        
        attendanceChart = new Chart(attCtx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Taux de présence (%)',
                    data: data,
                    borderColor: '#00d2c4',
                    backgroundColor: 'rgba(0, 210, 196, 0.1)',
                    borderWidth: 3,
                    fill: true,
                    tension: 0.3,
                    pointBackgroundColor: '#00d2c4'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false }
                },
                scales: {
                    y: {
                        min: 80,
                        max: 100,
                        grid: { color: 'rgba(255, 255, 255, 0.05)' },
                        ticks: { color: '#8c96cc', font: { family: 'Outfit' } }
                    },
                    x: {
                        grid: { display: false },
                        ticks: { color: '#8c96cc', font: { family: 'Outfit' } }
                    }
                }
            }
        });
    }

    // 2. Doughnut Chart: Payments Share
    const payCtx = document.getElementById('payments-breakdown-canvas');
    if (payCtx) {
        if (paymentChart) paymentChart.destroy();
        
        const methods = Object.keys(summary.payments_by_method);
        const counts = Object.values(summary.payments_by_method);
        
        paymentChart = new Chart(payCtx, {
            type: 'doughnut',
            data: {
                labels: methods,
                datasets: [{
                    data: counts,
                    backgroundColor: ['#0099ff', '#ff6600', '#00e676'],
                    borderWidth: 2,
                    borderColor: '#101438'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right',
                        labels: { color: '#8c96cc', font: { family: 'Outfit', size: 12 } }
                    }
                }
            }
        });
    }
}

export async function renderStudentsList(container, onViewProfile) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const classes = await fetchClasses();
    const students = await fetchStudents();
    
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Classes & Élèves</h1>
                <div class="view-subtitle">Gestion administrative, moyenne générale et assiduité par classe</div>
            </div>
        </div>
        
        <!-- Classes Overview Cards Grid -->
        <h3 style="margin-bottom:16px; font-size:16px; font-weight:700;">Synthèse des Classes</h3>
        <div class="summary-cards-grid" style="grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin-bottom:32px;">
            ${classes.map(c => `
                <div class="summary-card" style="padding:16px;">
                    <div style="font-size:18px; font-weight:800; color:var(--text-primary);">${c.name}</div>
                    <div style="font-size:11px; color:var(--text-secondary); margin-top:2px;">${c.room}</div>
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:16px;">
                        <div>
                            <div style="font-size:14px; font-weight:700; color:var(--accent-color);">${c.headcount}</div>
                            <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase;">Élèves</div>
                        </div>
                        <div>
                            <div style="font-size:14px; font-weight:700; color:var(--success-color);">${c.average}/20</div>
                            <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase;">Moyenne</div>
                        </div>
                        <div>
                            <div style="font-size:14px; font-weight:700; color:#0099ff;">${c.attendance_rate}%</div>
                            <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase;">Présence</div>
                        </div>
                    </div>
                </div>
            `).join('')}
        </div>
        
        <!-- Filter bar -->
        <div class="filter-bar">
            <div class="search-input-wrapper">
                <span class="search-field-icon">🔍</span>
                <input type="text" id="students-search" class="search-field" placeholder="Rechercher un élève par nom ou matricule...">
            </div>
            
            <select id="class-filter-dropdown" class="filter-dropdown">
                <option value="">Toutes les classes</option>
                ${classes.map(c => `<option value="${c.id}">${c.name}</option>`).join('')}
            </select>
        </div>
        
        <!-- Students list table -->
        <div class="data-table-card">
            <table class="data-table" id="students-table-el">
                <thead>
                    <tr>
                        <th>Élève</th>
                        <th>Matricule</th>
                        <th>Classe</th>
                        <th>Moyenne</th>
                        <th>Présence</th>
                        <th>Scolarité</th>
                        <th>Risque IA</th>
                        <th style="text-align:right;">Action</th>
                    </tr>
                </thead>
                <tbody id="students-table-body">
                    <!-- Loaded dynamically via filterStudents() -->
                </tbody>
            </table>
        </div>
    `;
    
    const searchEl = document.getElementById('students-search');
    const filterEl = document.getElementById('class-filter-dropdown');
    
    // Initial load of students list
    filterStudents(students, '', null, onViewProfile);
    
    // Add real-time event listeners
    searchEl.addEventListener('input', (e) => {
        filterStudents(students, e.target.value, filterEl.value, onViewProfile);
    });
    
    filterEl.addEventListener('change', (e) => {
        filterStudents(students, searchEl.value, e.target.value, onViewProfile);
    });
}

function filterStudents(students, query, classId, onViewProfile) {
    const tableBody = document.getElementById('students-table-body');
    if (!tableBody) return;
    
    const filtered = students.filter(s => {
        const matchesQuery = s.name.toLowerCase().includes(query.toLowerCase()) || 
                             s.student_number.toLowerCase().includes(query.toLowerCase());
        const matchesClass = !classId || s.class_id == classId;
        return matchesQuery && matchesClass;
    });
    
    if (filtered.length === 0) {
        tableBody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:30px; color:var(--text-secondary);">Aucun élève trouvé</td></tr>`;
        return;
    }
    
    tableBody.innerHTML = filtered.map(s => {
        const payClass = s.payment_status === 'Payé' ? 'paid' : 'unpaid';
        const riskColor = s.risk_score >= 70 ? 'var(--danger-color)' : s.risk_score >= 40 ? 'var(--warning-color)' : 'var(--success-color)';
        
        return `
            <tr>
                <td>
                    <div class="student-row-info">
                        <div class="student-avatar">
                            ${s.first_name[0]}${s.last_name[0]}
                        </div>
                        <div>
                            <div class="student-name-text">${s.name}</div>
                        </div>
                    </div>
                </td>
                <td><code style="font-family:monospace; color:var(--text-secondary);">${s.student_number}</code></td>
                <td>${s.class_name}</td>
                <td><strong>${s.average !== null ? s.average + "/20" : "N/A"}</strong></td>
                <td>${s.attendance_rate}% <span style="font-size:11px; color:var(--text-muted);">(${s.absences} abs)</span></td>
                <td><span class="status-badge ${payClass}">${s.payment_status}</span></td>
                <td>
                    <span style="color: ${riskColor}; font-weight:700;">${s.risk_score}%</span>
                </td>
                <td style="text-align:right; display:flex; gap:6px; justify-content:flex-end;">
                    <button class="table-action-btn view-profile-btn" data-id="${s.id}">
                        📂 Profil
                    </button>
                    <button class="table-action-btn send-wa-btn" data-phone="${s.parent_phone || '771234567'}" data-name="${s.name}" data-class="${s.class_name}" style="background-color:#25d366; color:#ffffff; border:none; font-weight:bold;">
                        <i class="fa-brands fa-whatsapp"></i> WhatsApp
                    </button>
                </td>
            </tr>
        `;
    }).join('');
    
    // Add click events to profile button
    tableBody.querySelectorAll('.view-profile-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            onViewProfile(parseInt(btn.dataset.id));
        });
    });

    // Add click events to WhatsApp button
    tableBody.querySelectorAll('.send-wa-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const rawPhone = btn.dataset.phone.replace(/[^0-9]/g, '');
            const cleanPhone = rawPhone.length === 9 ? '221' + rawPhone : rawPhone;
            const studentName = btn.dataset.name;
            const className = btn.dataset.class;

            const text = `🏫 *NOTIFICATIONS SCOLAIRE EDUCSN*\n----------------------------------------\n👋 Bonjour,\nMessage de l'école concernant *${studentName}* (Classe : ${className}).\n\n📲 Retrouvez les notes, le bulletin et les présences de votre enfant sur l'Espace Parent : https://educsn.sn/parent`;
            const waUrl = `https://wa.me/${cleanPhone}?text=${encodeURIComponent(text)}`;
            window.open(waUrl, '_blank');
        });
    });
}

export async function renderStudentProfile(container, studentId, onBack) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const s = await fetchStudentDetail(studentId);
    
    container.innerHTML = `
        <div class="view-title-container" style="margin-bottom: 20px;">
            <div>
                <button id="profile-back-btn" class="table-action-btn" style="margin-bottom:12px;">← Retour à la liste</button>
                <h1 class="view-title">Dossier de l'Élève</h1>
            </div>
        </div>
        
        <div class="student-profile-container">
            <!-- Left Card: Profile Overview -->
            <div class="profile-sidebar-card">
                <div class="profile-avatar-large">
                    ${s.first_name[0]}${s.last_name[0]}
                </div>
                <h2 class="profile-name">${s.name}</h2>
                <div class="profile-number">Matricule: ${s.student_number}</div>
                
                <div class="profile-stats-grid">
                    <div class="profile-stat-box">
                        <div class="profile-stat-val">${s.average !== null ? s.average : "N/A"}</div>
                        <div class="profile-stat-lbl">Moyenne</div>
                    </div>
                    <div class="profile-stat-box">
                        <div class="profile-stat-val">${s.attendance_rate}%</div>
                        <div class="profile-stat-lbl">Assiduité</div>
                    </div>
                </div>
                
                <div class="profile-details-list">
                    <div class="profile-detail-item">
                        <div class="profile-detail-lbl">Classe & Salle</div>
                        <div class="profile-detail-val">${s.class_name}</div>
                    </div>
                    <div class="profile-detail-item">
                        <div class="profile-detail-lbl">Date de naissance</div>
                        <div class="profile-detail-val">${s.birth_date || 'Non spécifiée'}</div>
                    </div>
                    <div class="profile-detail-item">
                        <div class="profile-detail-lbl">Parent Responsable</div>
                        <div class="profile-detail-val">${s.parent.name}</div>
                    </div>
                    <div class="profile-detail-item">
                        <div class="profile-detail-lbl">Téléphone Parent (Wave & WhatsApp)</div>
                        <div class="profile-detail-val"><code style="font-family:monospace;">${s.parent.phone}</code></div>
                    </div>
                    <button id="send-parent-whatsapp-btn" class="table-action-btn" style="width:100%; margin-top:12px; background-color:#25d366; color:#ffffff; font-weight:bold; font-size:13px; padding:10px; border:none; border-radius:10px; cursor:pointer;">
                        <i class="fa-brands fa-whatsapp"></i> Notifier le Parent sur WhatsApp
                    </button>
                </div>

                <div style="margin-top:24px; padding-top:20px; border-top:1px solid var(--border-color);">
                    <div style="font-size:13px; font-weight:800; color:var(--text-primary); margin-bottom:12px; letter-spacing:0.5px;">📈 DIAGNOSTIC IA ANTI-DÉCROCHAGE</div>
                    
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; font-size:12px;">
                        <span style="color:var(--text-secondary);">Score Global :</span>
                        <strong style="color:${s.risk_score >= 70 ? 'var(--danger-color)' : s.risk_score >= 40 ? 'var(--warning-color)' : 'var(--success-color)'}; font-size:14px;">${s.risk_score}%</strong>
                    </div>

                    <!-- Breakdown bars -->
                    <div style="display:flex; flex-direction:column; gap:8px; margin-top:12px;">
                        <div>
                            <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-secondary); margin-bottom:2px;">
                                <span>Assiduité (40%)</span>
                                <span>${s.risk_breakdown.assiduite}% / 40%</span>
                            </div>
                            <div style="height:6px; background-color:var(--bg-primary); border-radius:3px; overflow:hidden;">
                                <div style="height:100%; width:${(s.risk_breakdown.assiduite / 40) * 100}%; background-color:var(--accent-color);"></div>
                            </div>
                        </div>

                        <div>
                            <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-secondary); margin-bottom:2px;">
                                <span>Performance (35%)</span>
                                <span>${s.risk_breakdown.performance}% / 35%</span>
                            </div>
                            <div style="height:6px; background-color:var(--bg-primary); border-radius:3px; overflow:hidden;">
                                <div style="height:100%; width:${(s.risk_breakdown.performance / 35) * 100}%; background-color:#ffb300;"></div>
                            </div>
                        </div>

                        <div>
                            <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-secondary); margin-bottom:2px;">
                                <span>Financier (15%)</span>
                                <span>${s.risk_breakdown.financier}% / 15%</span>
                            </div>
                            <div style="height:6px; background-color:var(--bg-primary); border-radius:3px; overflow:hidden;">
                                <div style="height:100%; width:${(s.risk_breakdown.financier / 15) * 100}%; background-color:#f44336;"></div>
                            </div>
                        </div>

                        <div>
                            <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-secondary); margin-bottom:2px;">
                                <span>Historique (10%)</span>
                                <span>${s.risk_breakdown.historique}% / 10%</span>
                            </div>
                            <div style="height:6px; background-color:var(--bg-primary); border-radius:3px; overflow:hidden;">
                                <div style="height:100%; width:${(s.risk_breakdown.historique / 10) * 100}%; background-color:#00e676;"></div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            
            <!-- Right Content: Grades, Bulletin and Attendances -->
            <div class="profile-tabs-content">
                <!-- Academic Grades Card -->
                <div class="profile-section-card">
                    <div class="section-card-title">
                        <span>Notes obtenues - Trimestre 1</span>
                        <button id="show-bulletin-btn" class="table-action-btn" style="background-color:var(--accent-color); color:#0a0d25; border-color:var(--accent-color);">
                            📜 Bulletin de Notes Officiel
                        </button>
                    </div>
                    
                    <div style="overflow-x: auto;">
                        <table class="data-table">
                            <thead>
                                <tr>
                                    <th>Matière</th>
                                    <th>Note</th>
                                    <th>Coeff</th>
                                    <th>Date</th>
                                    <th>Appréciation Enseignant</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${s.grades.length === 0 ? `
                                    <tr><td colspan="5" style="text-align:center; padding:20px; color:var(--text-secondary);">Aucune note enregistrée</td></tr>
                                ` : s.grades.map(g => `
                                    <tr>
                                        <td><strong>${g.subject}</strong></td>
                                        <td><span style="font-size:15px; font-weight:700; color:var(--accent-color);">${g.score}/20</span></td>
                                        <td>${g.coefficient}</td>
                                        <td style="font-size:12px; color:var(--text-secondary);">${g.date}</td>
                                        <td style="font-size:13px; font-style:italic; color:var(--text-secondary);">${g.comment || '-'}</td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>
                
                <!-- Attendance History Card -->
                <div class="profile-section-card">
                    <div class="section-card-title">Historique des Absences (${s.absences_count} signalées)</div>
                    <div style="overflow-x: auto;">
                        <table class="data-table">
                            <thead>
                                <tr>
                                    <th>Date d'Absence</th>
                                    <th>Statut</th>
                                    <th>Motif Justification</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${s.attendances.filter(a => a.status === 'Absent').length === 0 ? `
                                    <tr><td colspan="3" style="text-align:center; padding:20px; color:var(--success-color);">Aucune absence enregistrée. Félicitations !</td></tr>
                                ` : s.attendances.filter(a => a.status === 'Absent').map(a => `
                                    <tr>
                                        <td><strong>${a.date}</strong></td>
                                        <td><span class="status-badge unpaid">Absent</span></td>
                                        <td style="font-size:13px; color:var(--text-secondary); font-style:italic;">
                                            ${a.reason || '<span style="color:var(--danger-color)">Non justifié</span>'}
                                        </td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>

        <!-- Bulletin Modal Box -->
        <div id="bulletin-modal-el" class="sync-overlay" style="display:none; padding:40px; overflow-y:auto; align-items:flex-start;">
            <div style="position:relative; width:100%; max-width:800px; margin: 40px auto;">
                <button id="close-bulletin-btn" class="table-action-btn" style="position:absolute; top:-40px; right:0; background:white; color:black; border:none; padding:8px 16px; font-weight:bold;">
                    Fermer le Bulletin ✕
                </button>
                
                <!-- Print Paper container -->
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

    document.getElementById('profile-back-btn').addEventListener('click', onBack);
    
    // WhatsApp Parent Notification Handler
    const waBtn = document.getElementById('send-parent-whatsapp-btn');
    if (waBtn) {
        waBtn.addEventListener('click', () => {
            const rawPhone = (s.parent.phone || '771234567').replace(/[^0-9]/g, '');
            const cleanPhone = rawPhone.length === 9 ? '221' + rawPhone : rawPhone;
            const text = `🏫 *NOTIFICATIONS SCOLAIRE EDUCSN*\n----------------------------------------\n👋 Bonjour ${s.parent.name},\nMessage de la direction concernant votre enfant *${s.name}* (Classe : ${s.class_name}).\n\n📊 Moyenne Générale : ${s.average !== null ? s.average + '/20' : 'Non renseignée'}\n📅 Taux de Présence : ${s.attendance_rate}%\n💳 Statut Scolarité : ${s.payment.status}\n\n📲 Accédez au dossier complet sur l'Espace Parent : https://educsn.sn/parent`;
            const waUrl = `https://wa.me/${cleanPhone}?text=${encodeURIComponent(text)}`;
            window.open(waUrl, '_blank');
        });
    }

    // Bulletin modal controls
    const modal = document.getElementById('bulletin-modal-el');
    document.getElementById('show-bulletin-btn').addEventListener('click', () => {
        modal.style.display = 'flex';
    });
    document.getElementById('close-bulletin-btn').addEventListener('click', () => {
        modal.style.display = 'none';
    });
}

export async function renderDetailedAiAlerts(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const risks = await fetchDropoutRisk();
    
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">⚠️ IA Détection de Décrochage</h1>
                <div class="view-subtitle">Alertes prédictives générées par l'analyse croisée des notes et des présences</div>
            </div>
        </div>
        
        <div class="ai-risk-dashboard-card" style="border-color:var(--danger-color); background: rgba(255, 61, 0, 0.02); margin-bottom: 24px;">
            <div style="display:flex; align-items:center; gap:12px; margin-bottom:12px;">
                <span class="status-badge unpaid" style="font-size:12px;">Système d'Alerte Actif</span>
                <strong style="color:var(--text-primary);">Total alertes prioritaires détectées : ${risks.filter(r => r.risk_score >= 40).length} élèves</strong>
            </div>
            <p style="font-size:13px; color:var(--text-secondary); line-height:1.4;">
                Les dossiers ci-dessous présentent des scores de risque élevés (supérieurs à 40%). L'algorithme combine la baisse moyenne pondérée aux coefficients et le taux d'absences injustifiées. Cliquez sur <strong>⚡ Envoyer SMS urgent</strong> pour alerter immédiatement la famille.
            </p>
        </div>
        
        <div class="data-table-card">
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Élève</th>
                        <th>Classe</th>
                        <th>Moyenne</th>
                        <th>Assiduité</th>
                        <th>Score Risque</th>
                        <th>Facteurs Déterminants</th>
                        <th style="text-align:right;">Actions Directes</th>
                    </tr>
                </thead>
                <tbody>
                    ${risks.length === 0 ? `
                        <tr><td colspan="7" style="text-align:center; padding:30px; color:var(--success-color);">Aucun élève à risque de décrochage identifié. Excellent !</td></tr>
                    ` : risks.map(r => {
                        const barColor = r.risk_score >= 70 ? 'var(--danger-color)' : 'var(--warning-color)';
                        return `
                            <tr>
                                <td><strong>${r.name}</strong></td>
                                <td>${r.class_name}</td>
                                <td><strong style="color:var(--danger-color);">${r.average !== null ? r.average + "/20" : "N/A"}</strong></td>
                                <td>
                                    <span style="font-weight:600; color:${r.attendance_rate < 90 ? 'var(--danger-color)' : 'var(--text-primary)'}">
                                        ${r.attendance_rate}%
                                    </span>
                                    <span style="font-size:11px; color:var(--text-muted);"> (${r.absences} abs)</span>
                                </td>
                                <td>
                                    <div class="risk-meter-container">
                                        <div class="risk-bar-bg">
                                            <div class="risk-bar-fill" style="width: ${r.risk_score}%; background-color: ${barColor};"></div>
                                        </div>
                                        <span class="risk-percentage" style="color: ${barColor}; font-weight:bold;">${r.risk_score}%</span>
                                    </div>
                                </td>
                                <td style="font-size:12px; color:var(--text-secondary);">${r.factors}</td>
                                <td style="text-align:right;">
                                    <button class="send-alert-btn alert-action-btn" data-id="${r.student_id}" data-name="${r.name}">
                                        ⚡ Alerter Parent
                                    </button>
                                </td>
                            </tr>
                        `;
                    }).join('')}
                </tbody>
            </table>
        </div>
    `;

    // Alert click actions
    container.querySelectorAll('.alert-action-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const studentId = parseInt(btn.dataset.id);
            const studentName = btn.dataset.name;
            
            btn.disabled = true;
            btn.innerHTML = '⚡ Envoi...';
            
            try {
                const message = `Alerte urgente EDUCSN: Le Directeur constate des absences importantes et une baisse du niveau pour ${studentName}. Merci de vous connecter à l'espace parent ou d'appeler l'école.`;
                await triggerAlert({ student_id: studentId, message });
                
                btn.className = 'send-alert-btn sent';
                btn.innerHTML = '✓ SMS Envoyé';
                if (window.showToast) {
                    window.showToast(`Notification de décrochage envoyée au parent de ${studentName} !`);
                }
            } catch (e) {
                console.error(e);
                btn.disabled = false;
                btn.innerHTML = '⚡ Alerter Parent';
                alert("Erreur lors de l'envoi de l'alerte.");
            }
        });
    });
}

export async function renderPricingRoadmap(container) {
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Modèle Économique & Roadmap</h1>
                <div class="view-subtitle">Notre plan de déploiement et tarification locale (Sénégal & UEMOA)</div>
            </div>
        </div>
        
        <!-- Pricing Section -->
        <h3 style="margin-bottom:16px; font-weight:700;">Grille Tarifaire Mensuelle (Slide 12)</h3>
        <div class="pricing-grid">
            <div class="pricing-card">
                <div class="pricing-name">Freemium</div>
                <div class="pricing-cost">0 FCFA <span>/ mois</span></div>
                <ul class="pricing-features-list">
                    <li>Jusqu'à 50 élèves</li>
                    <li>1 seul établissement</li>
                    <li>Fonctionnalités de base</li>
                    <li>Feuille d'appel classique</li>
                </ul>
            </div>
            
            <div class="pricing-card">
                <div class="pricing-name">Basic</div>
                <div class="pricing-cost">45 000 FCFA <span>/ mois</span></div>
                <ul class="pricing-features-list">
                    <li>Jusqu'à 300 élèves</li>
                    <li>Bulletins numériques</li>
                    <li>Notifications SMS limitées</li>
                    <li>Support email standard</li>
                </ul>
            </div>
            
            <div class="pricing-card premium-pick">
                <span class="pricing-badge">Populaire</span>
                <div class="pricing-name" style="color:var(--accent-color);">Premium</div>
                <div class="pricing-cost" style="color:var(--accent-color);">90 000 FCFA <span>/ mois</span></div>
                <ul class="pricing-features-list">
                    <li>Jusqu'à 1000 élèves</li>
                    <li><strong>IA prédictive de décrochage</strong></li>
                    <li><strong>Paiement mobile Wave/OM natif</strong></li>
                    <li>Rapports statistiques avancés</li>
                </ul>
            </div>
            
            <div class="pricing-card">
                <div class="pricing-name">Entreprise</div>
                <div class="pricing-cost">Sur Devis <span>/ mois</span></div>
                <ul class="pricing-features-list">
                    <li>Multi-établissements</li>
                    <li>API d'intégration IEF / IA</li>
                    <li>Support dédié 24/7</li>
                    <li>Serveurs locaux dédiés</li>
                </ul>
            </div>
        </div>
        
        <!-- Financial Hypotheses -->
        <div class="ai-risk-dashboard-card" style="margin-bottom:32px;">
            <h4 style="color:var(--accent-color); font-weight:700; margin-bottom:8px;">Projections Financières Année 1 (Slide 13)</h4>
            <p style="font-size:13px; color:var(--text-secondary); line-height:1.4;">
                Hypothèse retenue : Revenu moyen de <strong>60 000 FCFA / école / mois</strong>, basé sur un mix Basic/Premium.<br>
                Objectif de traction : 5 écoles pilotes au T1, 15 payantes au T2, 30 au T3, et 50 payantes au T4 (ARR estimé : ~28 Millions FCFA).
            </p>
        </div>
        
        <!-- Roadmap Section -->
        <h3 style="margin-bottom:16px; font-weight:700;">Feuille de Route du Projet (Slide 16)</h3>
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:20px;">
            <div class="summary-card" style="border-left: 4px solid var(--accent-color);">
                <strong style="color:var(--accent-color); display:block; margin-bottom:8px;">Mois 1-3 : MVP (Actuel)</strong>
                <p style="font-size:12px; color:var(--text-secondary); line-height:1.4;">
                    Gestion de base des élèves, notes, présences et tableau de bord décisionnel.
                </p>
            </div>
            
            <div class="summary-card" style="border-left: 4px solid var(--warning-color);">
                <strong style="color:var(--warning-color); display:block; margin-bottom:8px;">Mois 4-6 : Bêta</strong>
                <p style="font-size:12px; color:var(--text-secondary); line-height:1.4;">
                    Support multi-établissements, authentification par école, notifications push, paiement en ligne connecté.
                </p>
            </div>
            
            <div class="summary-card" style="border-left: 4px solid #0099ff;">
                <strong style="color:#0099ff; display:block; margin-bottom:8px;">Mois 7-9 : V1 Officielle</strong>
                <p style="font-size:12px; color:var(--text-secondary); line-height:1.4;">
                    Application mobile parents autonome, activation complète de l'IA prédictive, intégration directe Wave/Orange Money.
                </p>
            </div>
            
            <div class="summary-card" style="border-left: 4px solid var(--success-color);">
                <strong style="color:var(--success-color); display:block; margin-bottom:8px;">Mois 10-12+ : Évolutions</strong>
                <p style="font-size:12px; color:var(--text-secondary); line-height:1.4;">
                    Mode hors-ligne résilient pour zones rurales, assistant chatbot IA éducatif, module e-learning et expansion régionale (UEMOA).
                </p>
            </div>
        </div>
    `;
}
