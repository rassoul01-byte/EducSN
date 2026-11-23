import { fetchSummary, fetchClasses, fetchStudentsPage, fetchStudentDetail, fetchDropoutRisk, fetchRiskMethod, triggerAlert, API_BASE_URL, apiFetch, downloadFile, deleteStudent } from '../api.js';
import { notifyError, refreshView, confirmDialog, loadingHtml } from '../ui_states.js';
import { openStudentImportModal } from './import_students_modal.js';
import { state } from '../app.js';

const chartColor = (token) => getComputedStyle(document.body).getPropertyValue(token).trim();
let attendanceChart = null;
let paymentChart = null;

export async function renderDirectorDashboard(container, onViewProfile) {
    container.innerHTML = loadingHtml();

    const summary = await fetchSummary();
    const risks = await fetchDropoutRisk();

    // Fetch pending justifications under CCTF v2
    const justifRes = await apiFetch(`${API_BASE_URL}/director/justifications`);
    // Side panel: a failure must not hide the dashboard, but must not look like "nothing pending" either
    const justificationsFailed = !justifRes.ok;
    const justifications = justifRes.ok ? await justifRes.json() : [];

    // Top 3 highest risk students
    const topRisks = risks.slice(0, 3);

    // No data yet -> "—" (a real 0 % is shown as 0 %)
    const metric = (value, unit) => (value === null || value === undefined) ? '—' : `${value}${unit}`;
    const isNewSchool = summary.total_students === 0;

    container.innerHTML = `
        <div class="u-flex u-justify-between u-items-center u-wrap u-gap-12 view-title-container">
            <div>
                <h1 class="view-title">Tableau de Bord Directeur</h1>
                <div class="view-subtitle">Aperçu analytique de l'établissement en temps réel</div>
            </div>
            <button id="director-import-students-btn" class="save-section-btn" style="background:var(--accent-color); color:var(--on-accent); font-weight:800; padding:10px 20px; border-radius:10px; border:none; box-shadow:0 4px 14px rgba(21,128,61,0.25);">
                <i class="fa-solid fa-file-excel"></i> Importer des Élèves (Excel/CSV)
            </button>
        </div>

        ${isNewSchool ? `
        <!-- First steps of a new school -->
        <div class="profile-section-card u-mb-24" id="welcome-steps">
            <div class="section-card-title"><span><i class="fa-solid fa-flag-checkered"></i> Bienvenue sur EducSN : vos premiers pas</span></div>
            <ol class="u-fs-base u-lh-relaxed" style="padding-left:20px; margin:0 0 12px;">
                <li><strong>Importez vos élèves</strong> (copier-coller depuis Excel) : les classes et les fiches familles sont créées.</li>
                <li><strong>Créez les accès</strong> de vos enseignants, de votre comptable et des parents.</li>
                <li><strong>Renseignez vos frais</strong> (inscription, mensualité) pour suivre les paiements.</li>
            </ol>
            <div class="u-flex u-wrap u-gap-10">
                <button type="button" class="save-section-btn" id="welcome-import">1. Importer les élèves</button>
                <a class="table-action-btn" href="#/equipe">2. Équipe & comptes</a>
                <a class="table-action-btn" href="#/caisse">3. Frais de scolarité</a>
            </div>
        </div>` : ''}

        <!-- Summary Cards Grid -->
        <div class="summary-cards-grid">
            <div class="summary-card">
                <div class="card-title">Élèves Inscrits</div>
                <div class="card-value">${summary.total_students}</div>
                <div class="card-trend neutral"><i class="fa-solid fa-location-dot"></i> ${summary.school_name || state.school?.name || 'Mon établissement'}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-school"></i></div>
            </div>

            <div class="summary-card">
                <div class="card-title">Moyenne Générale</div>
                <div class="card-value">${metric(summary.general_average, '/20')}</div>
                <div class="card-trend neutral">${summary.general_average === null ? 'Aucune note saisie' : 'Moyenne pondérée de la période'}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-chart-line"></i></div>
            </div>

            <div class="summary-card">
                <div class="card-title">Taux de Présence</div>
                <div class="card-value">${metric(summary.attendance_rate, '%')}</div>
                <div class="card-trend neutral">${summary.attendance_rate === null ? "Aucun appel enregistré" : "Sur tous les appels enregistrés"}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-calendar-days"></i></div>
            </div>

            <div class="summary-card">
                <div class="card-title">Recouvrement Frais</div>
                <div class="card-value">${metric(summary.recovery_rate, '%')}</div>
                <div class="card-trend neutral">${summary.recovery_rate === null ? 'Aucun frais défini' : "Encaissé sur le dû de l'année"}</div>
                <div class="card-icon-bg"><i class="fa-solid fa-credit-card"></i></div>
            </div>
        </div>

        <!-- Financial Card & Total Collected -->
        <div class="summary-card" style="margin-bottom:32px; background: var(--card-bg); border: 1.5px solid var(--border-color);">
            <div class="u-accent card-title">Fonds Scolaires Récoltés</div>
            <div class="u-flex u-justify-between u-items-end u-wrap u-gap-16">
                <div>
                    <div class="card-value" style="font-size:38px; color:var(--accent-color)">${summary.total_collected.toLocaleString()} FCFA</div>
                    <div class="u-fs-sm u-muted u-mt-6">Dû pour l'année (grilles de frais) : ${summary.total_expected.toLocaleString()} FCFA · En retard : ${summary.total_overdue.toLocaleString()} FCFA (${summary.students_overdue} élève(s))</div>
                </div>
                <div style="background:rgba(255,255,255,0.05); padding:8px 16px; border-radius:12px; border:1px solid var(--border-color);">
                    <span class="u-fs-sm u-muted">Reste à recouvrer :</span>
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

        <!-- Dropout-risk indicator -->
        <div class="risk-panel-card">
            <div class="risk-panel-header">
                <span class="risk-panel-badge">Indicateur</span>
                <h3 class="u-m-0 chart-title">Élèves à risque de décrochage</h3>
            </div>

            <p class="u-fs-md u-muted u-mb-16 u-lh-snug">
                Score sur 100 calculé à partir des absences non justifiées, de la moyenne, des frais échus impayés et des antécédents disciplinaires. C'est un signal pour engager le dialogue avec la famille, pas un diagnostic.
            </p>

            <div class="u-scroll-x">
                <table class="risk-table">
                    <thead>
                        <tr>
                            <th>Élève</th>
                            <th>Classe</th>
                            <th>Moyenne</th>
                            <th>Absences</th>
                            <th>Niveau de Risque</th>
                            <th>Raisons</th>
                            <th class="u-text-right">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${topRisks.map(r => {
                            const barColor = r.risk_score >= 70 ? 'var(--danger-color)' : 'var(--warning-color)';
                            return `
                            <tr>
                                <td>
                                    <strong class="u-pointer u-accent student-profile-link" data-id="${r.student_id}">${r.name}</strong>
                                </td>
                                <td>${r.class_name}</td>
                                <td><strong>${r.average !== null ? r.average + "/20" : "N/A"}</strong></td>
                                <td><span class="u-danger u-fw-semibold">${r.absences} cours</span></td>
                                <td>
                                    <div class="risk-meter-container">
                                        <div class="risk-bar-bg">
                                            <div class="risk-bar-fill" style="width: ${r.risk_score}%; background-color: ${barColor};"></div>
                                        </div>
                                        <span class="risk-percentage" style="color: ${barColor};">${r.risk_score}/100</span>
                                    </div>
                                </td>
                                <td style="font-size:12px; color:var(--text-secondary); max-width:240px; text-overflow:ellipsis; overflow:hidden; white-space:nowrap;" title="${r.factors}">
                                    ${r.factors}
                                </td>
                                <td class="u-text-right">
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
        <div class="u-mb-32 chart-card">
            <div class="chart-header">
                <h3 class="chart-title">📨 Justifications d'Absence en Attente</h3>
                <span class="badge-alert-count" style="display:${justifications.length > 0 ? 'inline-block' : 'none'}; position:static;">${justifications.length}</span>
            </div>
            <p class="u-fs-md u-muted u-mb-16 u-lh-snug">
                Absences signalées par les enseignants pour lesquelles les parents ont déposé un motif de justification. Les approuver changera l'état de l'absence en "Justifiée" et diminuera le score de risque de décrochage.
            </p>
            <div class="u-scroll-x">
                <table class="risk-table">
                    <thead>
                        <tr>
                            <th>Élève</th>
                            <th>Classe</th>
                            <th>Date Absence</th>
                            <th>Motif Justificatif</th>
                            <th class="u-text-right">Décision</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${justifications.length === 0 ? `
                            <tr><td colspan="5" class="empty-cell">${justificationsFailed ? 'Les justificatifs n\'ont pas pu être chargés. Actualisez la page.' : 'Aucun justificatif en attente de traitement.'}</td></tr>
                        ` : justifications.map(j => `
                            <tr id="justif-row-${j.attendance_id}">
                                <td><strong>${j.student_name}</strong></td>
                                <td>${j.class_name}</td>
                                <td><code>${j.date}</code></td>
                                <td class="u-fs-md u-muted">${j.text || 'Aucun motif fourni'}</td>
                                <td class="u-text-right u-nowrap u-flex u-gap-8 u-justify-end">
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

    // Attach click events to student profile links in the risk list
    const importBtn = document.getElementById('director-import-students-btn');
    if (importBtn) {
        importBtn.addEventListener('click', () => {
            openStudentImportModal(() => refreshView(container));
        });
        document.getElementById('welcome-import')?.addEventListener('click', () => importBtn.click());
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
                    refreshView(container);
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
                    refreshView(container);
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
                await triggerAlert({ student_id: studentId, message });

                btn.className = 'send-alert-btn sent';
                btn.innerHTML = '✓ Envoyé';
                if (window.showToast) {
                    window.showToast(`Alerte envoyée au parent de ${studentName}.`);
                }
            } catch (e) {
                console.error(e);
                btn.disabled = false;
                btn.innerHTML = '⚡ Alerter Parent';
                notifyError(e, "L'alerte n'a pas pu être envoyée.");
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
                        grid: { color: chartColor('--border-color') },
                        ticks: { color: chartColor('--text-secondary'), font: { family: 'Outfit' } }
                    },
                    x: {
                        grid: { display: false },
                        ticks: { color: chartColor('--text-secondary'), font: { family: 'Outfit' } }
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

const STUDENTS_PER_PAGE = 50;

export async function renderStudentsList(container, onViewProfile) {
    container.innerHTML = loadingHtml();

    const classes = await fetchClasses();

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Classes & Élèves</h1>
                <div class="view-subtitle">Gestion administrative, moyenne générale et assiduité par classe</div>
            </div>
            <button id="school-export-btn" class="table-action-btn"><i class="fa-solid fa-download"></i> Exporter toutes les données</button>
        </div>

        <!-- Classes Overview Cards Grid -->
        <h3 class="u-mb-16 u-fs-lg u-fw-bold">Synthèse des Classes</h3>
        <div class="summary-cards-grid" style="grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin-bottom:32px;">
            ${classes.map(c => `
                <div class="u-p-16 summary-card">
                    <div class="u-fs-xl u-fw-heavy u-text">${c.name}</div>
                    <div class="u-fs-xs u-muted u-mt-2">${c.room}</div>
                    <div class="u-flex u-justify-between u-items-center u-mt-16">
                        <div>
                            <div class="u-fs-base u-fw-bold u-accent">${c.headcount}</div>
                            <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase;">Élèves</div>
                        </div>
                        <div>
                            <div class="u-fs-base u-fw-bold u-success">${c.average === null || c.average === undefined ? '—' : c.average + '/20'}</div>
                            <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase;">Moyenne</div>
                        </div>
                        <div>
                            <div style="font-size:14px; font-weight:700; color:var(--info-color);">${c.attendance_rate}%</div>
                            <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase;">Présence</div>
                        </div>
                    </div>
                </div>
            `).join('')}
        </div>

        <!-- Filter bar -->
        <div class="filter-bar">
            <div class="search-input-wrapper">
                <span class="search-field-icon" aria-hidden="true">🔍</span>
                <input type="text" id="students-search" class="search-field" aria-label="Rechercher un élève par nom ou matricule" placeholder="Rechercher un élève par nom ou matricule...">
            </div>

            <select id="class-filter-dropdown" class="filter-dropdown" aria-label="Filtrer par classe">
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
                        <th>Risque</th>
                        <th class="u-text-right">Action</th>
                    </tr>
                </thead>
                <tbody id="students-table-body">
                    <!-- Filled by loadPage() -->
                </tbody>
            </table>
        </div>
        <div id="students-pager" class="students-pager" aria-live="polite"></div>
    `;

    document.getElementById('school-export-btn').addEventListener('click', () =>
        downloadFile('/school/export', 'donnees_etablissement.json').catch(err => notifyError(err)));

    const searchEl = document.getElementById('students-search');
    const filterEl = document.getElementById('class-filter-dropdown');

    const page = { offset: 0 };
    let latest = 0;

    // One page at a time, searched on the server: a school may have thousands of students
    async function loadPage() {
        const request = ++latest;
        const query = searchEl.value.trim();
        const classId = filterEl.value;
        try {
            const { students, total } = await fetchStudentsPage({ query, classId, limit: STUDENTS_PER_PAGE, offset: page.offset });
            if (request !== latest || !container.isConnected) return; // a more recent search is on its way
            filterStudents(students, query, classId, onViewProfile);
            renderPager(total);
        } catch (err) {
            if (request === latest) notifyError(err);
        }
    }

    function renderPager(total) {
        const pager = document.getElementById('students-pager');
        if (!pager) return;
        if (total <= STUDENTS_PER_PAGE) { pager.innerHTML = total ? `<span class="u-fs-sm u-muted">${total} élève(s)</span>` : ''; return; }
        const last = Math.min(page.offset + STUDENTS_PER_PAGE, total);
        pager.innerHTML = `
            <button type="button" class="table-action-btn" id="students-prev" ${page.offset === 0 ? 'disabled' : ''}>← Précédents</button>
            <span class="u-fs-sm u-muted">${page.offset + 1} à ${last} sur ${total} élèves</span>
            <button type="button" class="table-action-btn" id="students-next" ${last >= total ? 'disabled' : ''}>Suivants →</button>`;
        pager.querySelector('#students-prev').addEventListener('click', () => { page.offset -= STUDENTS_PER_PAGE; loadPage(); });
        pager.querySelector('#students-next').addEventListener('click', () => { page.offset += STUDENTS_PER_PAGE; loadPage(); });
    }

    let searchTimer = null;
    searchEl.addEventListener('input', () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => { page.offset = 0; loadPage(); }, 300); // when the typing pauses
    });
    filterEl.addEventListener('change', () => { page.offset = 0; loadPage(); });

    await loadPage();
}

function filterStudents(filtered, query, classId, onViewProfile) {
    const tableBody = document.getElementById('students-table-body');
    if (!tableBody) return;

    if (filtered.length === 0) {
        tableBody.innerHTML = `<tr><td colspan="8" class="empty-cell">${query || classId ? 'Aucun élève ne correspond à cette recherche.' : 'Aucun élève inscrit pour le moment. Importez-les depuis le tableau de bord.'}</td></tr>`;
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
                <td>${s.attendance_rate}% <span class="u-fs-xs u-faint">(${s.absences} abs)</span></td>
                <td><span class="status-badge ${payClass}">${s.payment_status}</span></td>
                <td>
                    <span style="color: ${riskColor}; font-weight:700;">${s.risk_score}/100</span>
                </td>
                <td class="u-text-right u-flex u-gap-6 u-justify-end">
                    <button class="table-action-btn view-profile-btn" data-id="${s.id}">
                        📂 Profil
                    </button>
                    <button class="table-action-btn send-wa-btn" data-phone="${s.parent_phone || ''}" data-name="${s.name}" data-class="${s.class_name}" style="background-color:var(--whatsapp-color); color:#ffffff; border:none; font-weight:bold;">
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
            if (!rawPhone) { notifyError("Aucun téléphone de parent n'est renseigné pour cet élève."); return; }
            const cleanPhone = rawPhone.length === 9 ? '221' + rawPhone : rawPhone;
            const studentName = btn.dataset.name;
            const className = btn.dataset.class;

            const text = `🏫 *NOTIFICATIONS SCOLAIRE EDUCSN*\n----------------------------------------\n👋 Bonjour,\nMessage de l'école concernant *${studentName}* (Classe : ${className}).\n\n📲 Retrouvez les notes, le bulletin et les présences de votre enfant sur l'Espace Parent : ${window.location.origin}`;
            const waUrl = `https://wa.me/${cleanPhone}?text=${encodeURIComponent(text)}`;
            window.open(waUrl, '_blank', 'noopener');
        });
    });
}

export async function renderStudentProfile(container, studentId, onBack) {
    container.innerHTML = loadingHtml();

    const s = await fetchStudentDetail(studentId);

    container.innerHTML = `
        <div class="u-mb-20 view-title-container">
            <div>
                <button id="profile-back-btn" class="u-mb-12 table-action-btn">← Retour à la liste</button>
                <h1 class="view-title">Dossier de l'Élève</h1>
            </div>
            <div class="u-flex u-wrap u-gap-10">
                <button id="student-export-btn" class="table-action-btn"><i class="fa-solid fa-download"></i> Exporter ses données</button>
                <button id="student-delete-btn" class="table-action-btn u-danger"><i class="fa-solid fa-trash"></i> Supprimer l'élève</button>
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
                    <button id="send-parent-whatsapp-btn" class="table-action-btn" style="width:100%; margin-top:12px; background-color:var(--whatsapp-color); color:#ffffff; font-weight:bold; font-size:13px; padding:10px; border:none; border-radius:10px; cursor:pointer;">
                        <i class="fa-brands fa-whatsapp"></i> Notifier le Parent sur WhatsApp
                    </button>
                </div>

                <div style="margin-top:24px; padding-top:20px; border-top:1px solid var(--border-color);">
                    <div style="font-size:13px; font-weight:800; color:var(--text-primary); margin-bottom:12px; letter-spacing:0.5px;">📈 INDICATEUR DE RISQUE DE DÉCROCHAGE</div>

                    <div class="u-flex u-justify-between u-items-center u-mb-6 u-fs-sm">
                        <span class="u-muted">Score :</span>
                        <strong style="color:${s.risk_score >= 70 ? 'var(--danger-color)' : s.risk_score >= 40 ? 'var(--warning-color)' : 'var(--success-color)'}; font-size:14px;">${s.risk_score}/100</strong>
                    </div>

                    <!-- Breakdown bars -->
                    <div class="u-flex u-col u-gap-8 u-mt-12">
                        <div>
                            <div class="meta-row u-mb-2">
                                <span>Assiduité (40 %)</span>
                                <span>${s.risk_breakdown.assiduite} / 40 pts</span>
                            </div>
                            <div class="progress-track">
                                <div style="height:100%; width:${(s.risk_breakdown.assiduite / 40) * 100}%; background-color:var(--accent-color);"></div>
                            </div>
                        </div>

                        <div>
                            <div class="meta-row u-mb-2">
                                <span>Résultats (35 %)</span>
                                <span>${s.risk_breakdown.performance} / 35 pts</span>
                            </div>
                            <div class="progress-track">
                                <div style="height:100%; width:${(s.risk_breakdown.performance / 35) * 100}%; background-color:#ffb300;"></div>
                            </div>
                        </div>

                        <div>
                            <div class="meta-row u-mb-2">
                                <span>Scolarité (15 %)</span>
                                <span>${s.risk_breakdown.financier} / 15 pts</span>
                            </div>
                            <div class="progress-track">
                                <div style="height:100%; width:${(s.risk_breakdown.financier / 15) * 100}%; background-color:#f44336;"></div>
                            </div>
                        </div>

                        <div>
                            <div class="meta-row u-mb-2">
                                <span>Discipline (10 %)</span>
                                <span>${s.risk_breakdown.historique} / 10 pts</span>
                            </div>
                            <div class="progress-track">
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
                        <span>Notes obtenues - ${s.report.term}</span>
                        <button id="show-bulletin-btn" class="table-action-btn" style="background-color:var(--accent-color); color:var(--on-accent); border-color:var(--accent-color);">
                            📜 Bulletin de Notes Officiel
                        </button>
                    </div>

                    <div class="u-scroll-x">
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
                                ${s.grades.filter(g => g.term === s.report.term).length === 0 ? `
                                    <tr><td colspan="5" class="empty-cell">Aucune note enregistrée</td></tr>
                                ` : s.grades.filter(g => g.term === s.report.term).map(g => `
                                    <tr>
                                        <td><strong>${g.subject}</strong></td>
                                        <td><span class="u-fs-base-plus u-fw-bold u-accent">${g.score}/20</span></td>
                                        <td>${g.coefficient}</td>
                                        <td class="u-fs-sm u-muted">${g.date}</td>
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
                    <div class="u-scroll-x">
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
                                    <tr><td colspan="3" class="u-text-center u-p-20 u-success">Aucune absence enregistrée. Félicitations !</td></tr>
                                ` : s.attendances.filter(a => a.status === 'Absent').map(a => `
                                    <tr>
                                        <td><strong>${a.date}</strong></td>
                                        <td><span class="status-badge unpaid">Absent</span></td>
                                        <td style="font-size:13px; color:var(--text-secondary); font-style:italic;">
                                            ${a.reason || '<span class="u-danger">Non justifié</span>'}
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
                                <div class="u-fw-heavy u-fs-xs u-mt-2">ÉTABLISSEMENT</div>
                            </div>
                        </div>
                    </div>

                    <!-- Main Title Banner -->
                    <div class="bulletin-main-title-container">
                        <h2 class="bulletin-main-title">BULLETIN DE NOTES - ${s.report.term.toUpperCase()}</h2>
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
                                    <th class="u-text-left">DISCIPLINES</th>
                                    <th style="text-align:center; width:50px;">COEF</th>
                                    <th style="text-align:center; width:60px;">NOTES</th>
                                    <th style="text-align:center; width:75px;">MOYENNE</th>
                                    <th style="text-align:center; width:70px;">POINTS</th>
                                    <th class="u-text-left">APPRÉCIATION</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${s.report.subjects.length === 0 ? `
                                    <tr><td colspan="6" class="u-text-center">Aucune note pour cette période</td></tr>
                                ` : s.report.subjects.map(line => `
                                    <tr>
                                        <td><strong>${line.subject.toUpperCase()}</strong></td>
                                        <td class="u-text-center">${line.coefficient}</td>
                                        <td class="u-text-center">${line.marks_count}</td>
                                        <td class="u-text-center u-fw-bold">${line.average.toFixed(2)}</td>
                                        <td class="u-text-center">${line.points.toFixed(2)}</td>
                                        <td style="font-size:11px; font-style:italic;">${line.mention}</td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>

                    <!-- Summary (computed server-side: weighted by coefficients, real class rank) -->
                    <div class="bulletin-summary-table-wrapper">
                        <table class="bulletin-summary-table">
                            <tr>
                                <td><strong>TOTAL DES POINTS :</strong></td>
                                <td class="u-text-right"><strong>${s.report.total_points.toFixed(2)} / ${s.report.total_coefficients * 20}</strong></td>
                            </tr>
                            <tr>
                                <td><strong>MOYENNE GÉNÉRALE :</strong></td>
                                <td class="u-text-right"><strong class="highlight-score">${s.report.average !== null ? s.report.average.toFixed(2) : 'N/A'} / 20</strong></td>
                            </tr>
                            <tr>
                                <td><strong>RANG :</strong></td>
                                <td class="u-text-right"><strong>${s.report.rank_label ? `${s.report.rank_label} / ${s.report.ranked_students} élève(s) classé(s)` : 'Non classé'}</strong></td>
                            </tr>
                            <tr>
                                <td><strong>MOYENNE DE LA CLASSE :</strong></td>
                                <td class="u-text-right"><strong>${s.report.class_average !== null ? `${s.report.class_average.toFixed(2)} (min ${s.report.class_min.toFixed(2)} · max ${s.report.class_max.toFixed(2)})` : 'N/A'}</strong></td>
                            </tr>
                            <tr>
                                <td><strong>DÉCISION DU CONSEIL :</strong></td>
                                <td class="u-text-right"><strong>${s.report.decision || '—'}</strong></td>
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

    document.getElementById('student-export-btn').addEventListener('click', () =>
        downloadFile(`/students/${s.id}/export`, `eleve_${s.id}.json`).catch(err => notifyError(err)));

    document.getElementById('student-delete-btn').addEventListener('click', async (e) => {
        const btn = e.currentTarget;
        const number = s.student_number;
        const confirmed = await confirmDialog({
            title: `Supprimer définitivement ${s.name} ?`,
            message: "Son dossier, ses notes, ses absences, ses bulletins et ses messages seront effacés, ainsi que le compte de son parent s'il n'a pas d'autre enfant ici. Les montants déjà encaissés restent en comptabilité, sans nom. Cette action est irréversible : exportez d'abord ses données si besoin.",
            confirmLabel: 'Supprimer définitivement', danger: true,
            requireText: number, requireLabel: `Pour confirmer, saisissez le matricule : ${number}`,
        });
        if (!confirmed) return;
        btn.disabled = true;
        try {
            await deleteStudent(s.id, number);
            window.showToast?.("Dossier de l'élève supprimé.");
            onBack();
        } catch (err) {
            notifyError(err);
            btn.disabled = false;
        }
    });

    // WhatsApp Parent Notification Handler
    const waBtn = document.getElementById('send-parent-whatsapp-btn');
    if (waBtn) {
        waBtn.addEventListener('click', () => {
            const rawPhone = (s.parent.phone || '').replace(/[^0-9]/g, '');
            if (!rawPhone) { notifyError("Aucun téléphone de parent n'est renseigné pour cet élève."); return; }
            const cleanPhone = rawPhone.length === 9 ? '221' + rawPhone : rawPhone;
            const text = `🏫 *NOTIFICATIONS SCOLAIRE EDUCSN*\n----------------------------------------\n👋 Bonjour ${s.parent.name},\nMessage de la direction concernant votre enfant *${s.name}* (Classe : ${s.class_name}).\n\n📊 Moyenne Générale : ${s.average !== null ? s.average + '/20' : 'Non renseignée'}\n📅 Taux de Présence : ${s.attendance_rate}%\n💳 Statut Scolarité : ${s.payment.status}\n\n📲 Accédez au dossier complet sur l'Espace Parent : ${window.location.origin}`;
            const waUrl = `https://wa.me/${cleanPhone}?text=${encodeURIComponent(text)}`;
            window.open(waUrl, '_blank', 'noopener');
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

export async function renderRiskAlerts(container) {
    container.innerHTML = loadingHtml();

    const [risks, method] = await Promise.all([fetchDropoutRisk(), fetchRiskMethod()]);

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Risque de décrochage</h1>
                <div class="view-subtitle">Élèves dont l'indicateur atteint ${method.alert_threshold}/100, du plus exposé au moins exposé</div>
            </div>
        </div>

        <div class="u-mb-24 risk-panel-card">
            <div class="u-flex u-items-center u-gap-12 u-mb-12 u-wrap">
                <strong class="u-text">${risks.length} élève(s) à suivre, dont ${risks.filter(r => r.risk_score >= method.high_threshold).length} à risque élevé (≥ ${method.high_threshold}/100)</strong>
            </div>
            <details>
                <summary class="u-pointer u-fs-md u-fw-semibold">Comment le score est calculé</summary>
                <p style="font-size:13px; color:var(--text-secondary); line-height:1.5; margin:8px 0;">
                    Chaque critère est noté de 0 à 100 puis pondéré ; le total est sur 100. Ce n'est pas de l'intelligence artificielle : une règle fixe, appliquée à tous les élèves, à partir des données saisies dans EducSN.
                </p>
                <div class="u-scroll-x"><table class="u-fs-md data-table">
                    <thead><tr><th>Critère</th><th>Poids</th><th>Ce qui est mesuré</th></tr></thead>
                    <tbody>${method.criteria.map(c => `<tr><td><strong>${c.label}</strong></td><td>${c.weight} %</td><td>${c.rule}</td></tr>`).join('')}</tbody>
                </table></div>
                <p style="font-size:12px; color:var(--text-secondary); margin:8px 0 0;">Modéré à partir de ${method.alert_threshold}/100, élevé à partir de ${method.high_threshold}/100. Valider un justificatif d'absence fait baisser le score.</p>
            </details>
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
                        <th>Raisons</th>
                        <th class="u-text-right">Actions Directes</th>
                    </tr>
                </thead>
                <tbody>
                    ${risks.length === 0 ? `
                        <tr><td colspan="7" class="empty-cell">Aucun élève n'atteint le seuil d'alerte (${method.alert_threshold}/100).</td></tr>
                    ` : risks.map(r => {
                        const barColor = r.risk_score >= 70 ? 'var(--danger-color)' : 'var(--warning-color)';
                        return `
                            <tr>
                                <td><strong>${r.name}</strong></td>
                                <td>${r.class_name}</td>
                                <td><strong class="u-danger">${r.average !== null ? r.average + "/20" : "N/A"}</strong></td>
                                <td>
                                    <span style="font-weight:600; color:${r.attendance_rate < 90 ? 'var(--danger-color)' : 'var(--text-primary)'}">
                                        ${r.attendance_rate}%
                                    </span>
                                    <span class="u-fs-xs u-faint"> (${r.absences} abs)</span>
                                </td>
                                <td>
                                    <div class="risk-meter-container">
                                        <div class="risk-bar-bg">
                                            <div class="risk-bar-fill" style="width: ${r.risk_score}%; background-color: ${barColor};"></div>
                                        </div>
                                        <span class="risk-percentage" style="color: ${barColor}; font-weight:bold;">${r.risk_score}/100</span>
                                    </div>
                                </td>
                                <td class="u-fs-sm u-muted">${r.factors}</td>
                                <td class="u-text-right">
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
                btn.innerHTML = '✓ Parent prévenu';
                if (window.showToast) {
                    window.showToast(`Notification de décrochage envoyée au parent de ${studentName} !`);
                }
            } catch (e) {
                console.error(e);
                btn.disabled = false;
                btn.innerHTML = '⚡ Alerter Parent';
                notifyError(e, "L'alerte n'a pas pu être envoyée.");
            }
        });
    });
}
