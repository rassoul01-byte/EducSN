import { fetchStudents, fetchClasses, addAttendance, addGrade, escapeHtml, TERMS } from '../api.js';

// Usual subjects (free entry also possible)
const SUBJECTS = ['Mathématiques', 'Français', 'Anglais', 'Espagnol', 'Arabe', 'Histoire-Géographie', 'Sciences Physiques',
    'SVT', 'Philosophie', 'Éducation Civique', 'EPS', 'Informatique', 'Économie'];
import { state } from '../app.js';

export async function renderTeacherQrCode(container, onScanSuccess) {
    const classes = await fetchClasses();
    if (classes.length && !classes.some(c => c.id === state.selectedTeacherClassId)) {
        state.selectedTeacherClassId = classes[0].id;
    }
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Scanner QR Code de Classe</h1>
                <div class="view-subtitle">Identification rapide de l'enseignant et de sa classe de cours</div>
            </div>
        </div>
        
        <div class="qr-scanner-card">
            <h3 style="font-size:18px; font-weight:700; margin-bottom:12px;">Établissement : Mon Établissement</h3>
            <p class="qr-scanner-instructions">
                Pour des raisons de sécurité et de traçabilité, veuillez scanner le QR code affiché dans la salle de classe ou sur la fiche de cours pour charger la liste d'appel.
            </p>
            
            <div style="margin-bottom:20px;">
                <label style="font-size:13px; font-weight:600; color:var(--text-secondary); display:block; margin-bottom:8px;">CLASSE À DÉVERROUILLER</label>
                <select id="teacher-class-select" class="filter-dropdown" style="width:200px; text-align:center;">
                    ${classes.length === 0 ? '<option value="">Aucune classe</option>' : classes.map(c => `
                        <option value="${c.id}" ${state.selectedTeacherClassId === c.id ? 'selected' : ''}>${c.name}${c.room ? ` (${c.room})` : ''}</option>
                    `).join('')}
                </select>
            </div>
            
            <div class="qr-code-holder" id="qr-scan-simulator-area">
                <div class="qr-pulse-ring"></div>
                <!-- Simulated QR code SVG -->
                <svg class="qr-placeholder-svg" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
                    <rect width="100" height="100" fill="white" />
                    <!-- Outer corners -->
                    <rect x="5" y="5" width="25" height="25" fill="black" />
                    <rect x="8" y="8" width="19" height="19" fill="white" />
                    <rect x="12" y="12" width="11" height="11" fill="black" />
                    
                    <rect x="70" y="5" width="25" height="25" fill="black" />
                    <rect x="73" y="8" width="19" height="19" fill="white" />
                    <rect x="77" y="12" width="11" height="11" fill="black" />
                    
                    <rect x="5" y="70" width="25" height="25" fill="black" />
                    <rect x="8" y="73" width="19" height="19" fill="white" />
                    <rect x="12" y="77" width="11" height="11" fill="black" />
                    
                    <!-- Random QR bits -->
                    <rect x="40" y="10" width="8" height="8" fill="black" />
                    <rect x="55" y="15" width="6" height="6" fill="black" />
                    <rect x="45" y="30" width="10" height="5" fill="black" />
                    <rect x="10" y="45" width="15" height="8" fill="black" />
                    <rect x="35" y="45" width="12" height="12" fill="black" />
                    <rect x="55" y="40" width="20" height="10" fill="black" />
                    <rect x="80" y="40" width="10" height="15" fill="black" />
                    <rect x="75" y="70" width="12" height="8" fill="black" />
                    <rect x="45" y="75" width="15" height="15" fill="black" />
                    <rect x="30" y="80" width="8" height="8" fill="black" />
                </svg>
            </div>
            
            <button id="qr-scan-btn" class="simulate-scan-btn">
                📷 Simuler le Scan du QR Code
            </button>
        </div>
    `;

    const classSelect = document.getElementById('teacher-class-select');
    classSelect.addEventListener('change', (e) => {
        state.selectedTeacherClassId = parseInt(e.target.value);
    });

    const scanBtn = document.getElementById('qr-scan-btn');
    const qrArea = document.getElementById('qr-scan-simulator-area');
    
    const triggerScan = () => {
        state.isClassQrScanned = true;
        qrArea.style.borderColor = 'var(--success-color)';
        if (window.showToast) {
            window.showToast("QR Code scanné ! Classe déverrouillée.");
        }
        setTimeout(() => {
            onScanSuccess();
        }, 1000);
    };

    scanBtn.addEventListener('click', triggerScan);
    qrArea.addEventListener('click', triggerScan);
}

export async function renderTeacherAttendance(container) {
    if (!state.isClassQrScanned) {
        renderLockScreen(container, "Feuille d'Appel Numérique");
        return;
    }

    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    // Fetch students of the selected class
    const students = await fetchStudents({ class_id: state.selectedTeacherClassId });
    const className = students.length > 0 ? students[0].class_name : "Classe";
    
    // Store attendance state locally
    const attendanceState = {}; // studentId -> { status: 'Présent', reason: '' }
    students.forEach(s => {
        attendanceState[s.id] = { status: 'Présent', reason: '' };
    });

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Feuille d'Appel Numérique</h1>
                <div class="view-subtitle">Prise de présence en temps réel pour la classe : <strong>${className}</strong></div>
            </div>
            <button id="save-attendance-btn" class="save-section-btn">💾 Enregistrer l'Appel</button>
        </div>
        
        <div class="data-table-card">
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Élève</th>
                        <th>Statut de présence</th>
                        <th style="width: 40%;">Motif d'absence / Commentaire</th>
                    </tr>
                </thead>
                <tbody>
                    ${students.map(s => `
                        <tr id="attendance-row-${s.id}">
                            <td>
                                <strong>${s.name}</strong>
                                <div style="font-size:11px; color:var(--text-secondary);">Matricule: ${s.student_number}</div>
                            </td>
                            <td>
                                <div class="attendance-btn-group" data-id="${s.id}">
                                    <button class="attendance-btn present active" data-status="Présent">Présent</button>
                                    <button class="attendance-btn absent" data-status="Absent">Absent</button>
                                </div>
                            </td>
                            <td>
                                <input type="text" id="reason-input-${s.id}" class="grade-comment-field" placeholder="Justification (maladie, retard...)" style="display:none;">
                            </td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        </div>
    `;

    // Attach click events to attendance buttons
    container.querySelectorAll('.attendance-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const studentId = parseInt(btn.parentElement.dataset.id);
            const status = btn.dataset.status;
            
            // Toggle active classes
            const row = document.getElementById(`attendance-row-${studentId}`);
            const buttons = btn.parentElement.querySelectorAll('.attendance-btn');
            buttons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            
            // Show/hide reason input based on status
            const reasonInput = document.getElementById(`reason-input-${studentId}`);
            if (status === 'Absent') {
                reasonInput.style.display = 'block';
                attendanceState[studentId].status = 'Absent';
            } else {
                reasonInput.style.display = 'none';
                attendanceState[studentId].status = 'Présent';
            }
        });
    });

    // Save attendance callback
    document.getElementById('save-attendance-btn').addEventListener('click', async (e) => {
        const btn = e.target;
        btn.disabled = true;
        btn.innerHTML = '💾 Enregistrement...';
        
        try {
            // Send requests sequentially
            for (const studentId of Object.keys(attendanceState)) {
                const sId = parseInt(studentId);
                const status = attendanceState[sId].status;
                const reason = document.getElementById(`reason-input-${sId}`).value;
                
                await addAttendance({
                    student_id: sId,
                    status: status,
                    reason: status === 'Absent' ? (reason || 'Non justifié') : null,
                    term: 'Trimestre 1'
                });
            }
            
            if (window.showToast) {
                window.showToast("Feuille d'appel enregistrée ! Notifications parent envoyées.");
            }
            
            // Reload view
            renderTeacherAttendance(container);
        } catch (err) {
            console.error(err);
            btn.disabled = false;
            btn.innerHTML = '💾 Enregistrer l\'Appel';
            alert("Erreur lors de la sauvegarde de la feuille d'appel.");
        }
    });
}

export async function renderTeacherGrades(container) {
    if (!state.isClassQrScanned) {
        renderLockScreen(container, "Saisie des Notes");
        return;
    }

    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    const students = await fetchStudents({ class_id: state.selectedTeacherClassId });
    const className = students.length > 0 ? students[0].class_name : "Classe";

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Saisie des Notes Hebdomadaires</h1>
                <div class="view-subtitle">Entrée des notes pour la classe : <strong>${className}</strong></div>
            </div>
            <button id="save-grades-btn" class="save-section-btn">💾 Valider les Notes</button>
        </div>
        
        <div class="class-header-bar" style="flex-wrap:wrap; gap:14px;">
            <div style="display:flex; flex-wrap:wrap; gap:14px; align-items:flex-end;">
                <div>
                    <label for="grade-subject" style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:4px;">MATIÈRE</label>
                    <input id="grade-subject" list="grade-subject-list" class="filter-dropdown" style="padding:6px 12px; font-size:13px; min-width:200px;" placeholder="Choisir ou saisir une matière" value="${escapeHtml(state.lastGradeSubject || '')}">
                    <datalist id="grade-subject-list">
                        ${SUBJECTS.map(sub => `<option value="${sub}"></option>`).join('')}
                    </datalist>
                </div>
                <div>
                    <label for="grade-term" style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:4px;">PÉRIODE</label>
                    <select id="grade-term" class="filter-dropdown" style="padding:6px 12px; font-size:13px;">
                        ${TERMS.map(t => `<option value="${t}" ${t === (state.lastGradeTerm || TERMS[0]) ? 'selected' : ''}>${t}</option>`).join('')}
                    </select>
                </div>
                <div>
                    <label for="grade-kind" style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:4px;">ÉVALUATION</label>
                    <select id="grade-kind" class="filter-dropdown" style="padding:6px 12px; font-size:13px;">
                        <option value="devoir" ${state.lastGradeKind !== 'composition' ? 'selected' : ''}>Devoir</option>
                        <option value="composition" ${state.lastGradeKind === 'composition' ? 'selected' : ''}>Composition</option>
                    </select>
                </div>
                <div>
                    <label for="grade-coefficient" style="display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:4px;">COEFFICIENT DE LA MATIÈRE</label>
                    <select id="grade-coefficient" class="filter-dropdown" style="padding:6px 12px; font-size:13px;">
                        ${[1, 2, 3, 4, 5, 6, 7, 8].map(c => `<option value="${c}" ${c === (state.lastGradeCoefficient || 2) ? 'selected' : ''}>${c}</option>`).join('')}
                    </select>
                </div>
            </div>
            <span style="font-size:12px; color:var(--text-secondary);">Professeur : ${escapeHtml(state.user?.full_name || '')}</span>
        </div>
        
        <div class="data-table-card">
            <table class="data-table">
                <thead>
                    <tr>
                        <th style="width:35%">Élève</th>
                        <th style="width:20%">Note / 20</th>
                        <th>Appréciation / Commentaire</th>
                    </tr>
                </thead>
                <tbody>
                    ${students.map(s => `
                        <tr>
                            <td>
                                <strong>${s.name}</strong>
                                <div style="font-size:11px; color:var(--text-secondary);">Moy. actuelle: ${s.average !== null ? s.average + '/20' : 'N/A'}</div>
                            </td>
                            <td>
                                <input type="number" id="grade-input-${s.id}" class="grade-input-field" step="0.5" min="0" max="20" placeholder="-">
                            </td>
                            <td>
                                <input type="text" id="comment-input-${s.id}" class="grade-comment-field" placeholder="Faire un commentaire sur la note...">
                            </td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        </div>
    `;

    document.getElementById('save-grades-btn').addEventListener('click', async (e) => {
        const btn = e.target;
        let count = 0;
        
        btn.disabled = true;
        btn.innerHTML = 'Saving...';
        
        const subject = document.getElementById('grade-subject').value.trim();
        const term = document.getElementById('grade-term').value;
        const coefficient = parseInt(document.getElementById('grade-coefficient').value, 10);
        const kind = document.getElementById('grade-kind').value;
        if (!subject) {
            alert('Choisissez la matière avant de valider les notes.');
            btn.disabled = false;
            btn.innerHTML = '💾 Valider les Notes';
            return;
        }
        state.lastGradeSubject = subject;
        state.lastGradeTerm = term;
        state.lastGradeCoefficient = coefficient;
        state.lastGradeKind = kind;

        try {
            for (const s of students) {
                const gradeInput = document.getElementById(`grade-input-${s.id}`);
                const commentInput = document.getElementById(`comment-input-${s.id}`);
                
                if (gradeInput.value !== "") {
                    const score = parseFloat(gradeInput.value);
                    if (score >= 0 && score <= 20) {
                        await addGrade({
                            student_id: s.id,
                            subject,
                            score: score,
                            coefficient,
                            comment: commentInput.value || null,
                            term,
                            kind
                        });
                        count++;
                    }
                }
            }
            
            if (window.showToast) {
                window.showToast(`${count} note(s) enregistrée(s) avec succès ! parents prévenus.`);
            }
            
            // Reload page to update average details
            renderTeacherGrades(container);
            
        } catch (err) {
            console.error(err);
            btn.disabled = false;
            btn.innerHTML = '💾 Valider les Notes';
            alert("Erreur lors de l'enregistrement des notes.");
        }
    });
}

function renderLockScreen(container, title) {
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">${title}</h1>
            </div>
        </div>
        
        <div class="qr-scanner-card" style="padding:80px 24px;">
            <div style="font-size:60px; margin-bottom:20px;">🔒</div>
            <h3 style="font-size:20px; font-weight:700; margin-bottom:12px;">Accès Verrouillé</h3>
            <p class="qr-scanner-instructions" style="max-width:320px;">
                Vous devez d'abord scanner le QR Code de la classe pour déverrouiller la feuille d'appel numérique et la grille des notes.
            </p>
            <button id="lock-screen-scan-btn" class="simulate-scan-btn" style="margin-top:20px;">
                🔑 Scanner QR Code
            </button>
        </div>
    `;

    document.getElementById('lock-screen-scan-btn').addEventListener('click', () => {
        // Switch view to QR Code
        const navItem = document.querySelector(`.nav-item[data-view="teacher-qrcode"]`);
        if (navItem) {
            navItem.click();
        }
    });
}
