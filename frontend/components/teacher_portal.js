import { fetchStudents, fetchClasses, fetchAssignments, saveAttendanceSheet, addGrade, escapeHtml, TERMS } from '../api.js';
import { attendanceStore as store, localDate } from '../attendance_queue.js';
import { notifyError, loadingHtml, emptyHtml } from '../ui_states.js';
import { state } from '../app.js';

const LIST_TIMEOUT_MS = 8000; // weak network: fall back on the lists kept on the phone
let rosterRefreshed = false;
let usingSavedLists = false;
const userId = () => state.user?.id;

/** Keeps every class list on the phone (once per visit), so the sheet also opens without network. */
async function refreshRoster(classes) {
    if (rosterRefreshed) return;
    rosterRefreshed = true;
    try {
        for (const c of classes) {
            store.rememberStudents(userId(), c.id, await fetchStudents({ class_id: c.id }, LIST_TIMEOUT_MS));
        }
    } catch (_) {
        rosterRefreshed = false; // network lost meanwhile: try again next time
    }
}

/** Classes assigned to the teacher; keeps a valid selected class in the state. */
async function teacherClasses() {
    let classes;
    try {
        classes = await fetchClasses(LIST_TIMEOUT_MS); // the API returns only the teacher's assigned classes
        usingSavedLists = false;
        store.rememberClasses(userId(), classes);
        refreshRoster(classes);
    } catch (err) {
        classes = err?.kind === 'offline' ? store.rosterClasses(userId()) : null;
        if (!classes) throw err;
        usingSavedLists = true;
    }
    if (classes.length && !classes.some(c => c.id === state.selectedTeacherClassId)) {
        state.selectedTeacherClassId = classes[0].id;
    }
    return classes;
}

const NO_CLASS = () => emptyHtml({
    icon: 'fa-chalkboard',
    title: 'Aucune classe affectée',
    text: "La direction ne vous a pas encore attribué de classe. Dès que c'est fait, elle apparaît ici.",
});

/** Class selector shown at the top of the attendance and grades screens. */
function classSwitcher(classes) {
    return `<label class="form-label u-mb-4" for="teacher-class-switch">CLASSE</label>
        <select id="teacher-class-switch" class="filter-dropdown">
            ${classes.map(c => `<option value="${c.id}" ${c.id === state.selectedTeacherClassId ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('')}
        </select>`;
}

function onClassSwitch(container, rerender) {
    container.querySelector('#teacher-class-switch')?.addEventListener('change', (e) => {
        state.selectedTeacherClassId = parseInt(e.target.value, 10);
        rerender(container);
    });
}

/** Students of the sheet: from the server, else the list kept on the phone when there is no network. */
async function sheetStudents(classId) {
    // The class request just timed out: do not make the teacher wait a second time
    if (usingSavedLists && store.rosterStudents(userId(), classId)) return store.rosterStudents(userId(), classId);
    try {
        const students = await fetchStudents({ class_id: classId }, LIST_TIMEOUT_MS);
        store.rememberStudents(userId(), classId, students);
        return students;
    } catch (err) {
        const saved = err?.kind === 'offline' ? store.rosterStudents(userId(), classId) : null;
        if (!saved) throw err;
        usingSavedLists = true;
        return saved;
    }
}

const dayFr = (date) => new Date(`${date}T12:00:00`).toLocaleDateString('fr-FR');

/** Banner listing the sheets still on this phone (empty when there is none). */
function queueBannerInner() {
    const sheets = store.pending(userId());
    if (sheets.length === 0) return '';
    const waiting = sheets.filter(s => !s.error);
    const refused = sheets.filter(s => s.error);
    return `
        <div class="subscription-banner ${refused.length ? 'danger' : 'warning'} u-mb-16" role="status">
            ${waiting.length ? `<div><strong>${waiting.length} appel(s) gardé(s) sur ce téléphone</strong>, envoyé(s) dès le retour du réseau :
                ${waiting.map(s => `${escapeHtml(s.className)} (${dayFr(s.date)})`).join(', ')}.</div>` : ''}
            ${refused.map(s => `<div class="u-mt-6"><strong>Appel refusé : ${escapeHtml(s.className)} (${dayFr(s.date)}).</strong> ${escapeHtml(s.error)}
                <button type="button" class="table-action-btn queue-remove" data-id="${escapeHtml(s.id)}">Supprimer cet appel</button></div>`).join('')}
            <button type="button" class="table-action-btn u-mt-8" id="queue-retry">Réessayer maintenant</button>
        </div>`;
}

function refreshQueueBanner() {
    const el = document.getElementById('attendance-queue-banner');
    if (!el) return;
    el.innerHTML = queueBannerInner();
    el.querySelector('#queue-retry')?.addEventListener('click', () => syncAttendanceQueue({ retryRejected: true, announceWaiting: true }));
    el.querySelectorAll('.queue-remove').forEach(btn => btn.addEventListener('click', () => {
        store.remove(btn.dataset.id);
        refreshQueueBanner();
    }));
}

/** Sends what is waiting on this phone; called at startup, when the network returns and regularly. */
export async function syncAttendanceQueue({ retryRejected = false, announceWaiting = false } = {}) {
    if (!userId() || store.pending(userId()).length === 0) return;
    const r = await store.flush(userId(), saveAttendanceSheet, { retryRejected });
    refreshQueueBanner();
    if (r.sent) window.showToast?.(`${r.sent} appel(s) envoyé(s) à l'établissement.`);
    r.rejected.forEach(s => notifyError(`Appel refusé (${s.className}) : ${s.error}`));
    if (announceWaiting && r.remaining) window.showToast?.('Toujours pas de connexion : les appels restent gardés sur ce téléphone.', 'warning');
}

/** "Mes classes": the teacher's classes, each opening the attendance sheet or the grades. */
export async function renderTeacherClasses(container, goTo) {
    container.innerHTML = loadingHtml();
    const classes = await teacherClasses();
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Mes classes</h1>
                <div class="view-subtitle">${usingSavedLists
                    ? "Hors connexion : l'appel reste possible, la saisie des notes demande le réseau."
                    : "Choisissez une classe pour faire l'appel ou saisir des notes."}</div>
            </div>
        </div>
        ${classes.length === 0 ? NO_CLASS() : `
        <div class="summary-cards-grid">
            ${classes.map(c => `
                <div class="summary-card">
                    <div class="card-title">${escapeHtml(c.room || 'Classe')}</div>
                    <div class="card-value">${escapeHtml(c.name)}</div>
                    <div class="card-trend neutral">${c.headcount} élève(s)</div>
                    <div class="u-flex u-wrap u-gap-8 u-mt-12">
                        <button type="button" class="save-section-btn class-open" data-id="${c.id}" data-go="teacher-attendance">Faire l'appel</button>
                        <button type="button" class="table-action-btn class-open" data-id="${c.id}" data-go="teacher-grades">Saisir les notes</button>
                    </div>
                </div>`).join('')}
        </div>`}
    `;
    container.querySelectorAll('.class-open').forEach(btn => btn.addEventListener('click', () => {
        state.selectedTeacherClassId = parseInt(btn.dataset.id, 10);
        goTo(btn.dataset.go);
    }));
}

export async function renderTeacherAttendance(container) {
    container.innerHTML = loadingHtml();
    const classes = await teacherClasses();
    if (classes.length === 0) { container.innerHTML = NO_CLASS(); return; }
    const currentClass = classes.find(c => c.id === state.selectedTeacherClassId);

    const classId = state.selectedTeacherClassId;
    const students = await sheetStudents(classId);
    const className = escapeHtml(currentClass?.name || '');

    // Attendance state; a sheet of today still waiting on this phone is shown as it was taken
    const waitingSheet = store.sheetFor(userId(), classId, localDate());
    const attendanceState = {}; // studentId -> { status: 'Présent', reason: '' }
    students.forEach(s => {
        const entry = waitingSheet?.entries.find(e => e.student_id === s.id);
        attendanceState[s.id] = { status: entry?.status || 'Présent', reason: entry?.reason || '' };
    });

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Feuille d'appel</h1>
                <div class="view-subtitle">Prise de présence pour la classe : <strong>${className}</strong>
                    ${usingSavedLists ? "<br>Hors connexion : l'appel sera gardé sur ce téléphone puis envoyé au retour du réseau." : ''}</div>
                <div class="u-mt-8">${classSwitcher(classes)}</div>
            </div>
            <button id="save-attendance-btn" class="save-section-btn">💾 Enregistrer l'Appel</button>
        </div>

        <div id="attendance-queue-banner"></div>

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
                                <div class="u-fs-xs u-muted">Matricule: ${s.student_number}</div>
                            </td>
                            <td>
                                <div class="attendance-btn-group" data-id="${s.id}">
                                    <button class="attendance-btn present ${attendanceState[s.id].status === 'Présent' ? 'active' : ''}" data-status="Présent">Présent</button>
                                    <button class="attendance-btn absent ${attendanceState[s.id].status === 'Absent' ? 'active' : ''}" data-status="Absent">Absent</button>
                                </div>
                            </td>
                            <td>
                                <input type="text" id="reason-input-${s.id}" class="grade-comment-field" placeholder="Justification (maladie, retard...)" value="${escapeHtml(attendanceState[s.id].reason)}" ${attendanceState[s.id].status === 'Absent' ? '' : 'hidden'}>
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
            const buttons = btn.parentElement.querySelectorAll('.attendance-btn');
            buttons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            // Show/hide reason input based on status
            const reasonInput = document.getElementById(`reason-input-${studentId}`);
            if (status === 'Absent') {
                reasonInput.hidden = false;
                attendanceState[studentId].status = 'Absent';
            } else {
                reasonInput.hidden = true;
                attendanceState[studentId].status = 'Présent';
            }
        });
    });

    onClassSwitch(container, renderTeacherAttendance);
    refreshQueueBanner();
    syncAttendanceQueue();

    // Save attendance callback
    document.getElementById('save-attendance-btn').addEventListener('click', async (e) => {
        const btn = e.target;
        btn.disabled = true;
        btn.innerHTML = '💾 Enregistrement...';

        try {
            const date = localDate();
            const entries = Object.keys(attendanceState).map(id => {
                const studentId = parseInt(id, 10);
                const { status } = attendanceState[studentId];
                const reason = document.getElementById(`reason-input-${studentId}`).value;
                return { student_id: studentId, status, reason: status === 'Absent' ? (reason || 'Non justifié') : null };
            });
            if (entries.length === 0) {
                notifyError("Cette classe n'a pas encore d'élèves.");
                btn.disabled = false;
                btn.innerHTML = '💾 Enregistrer l\'Appel';
                return;
            }

            // Kept on the phone first: nothing is lost if the network fails during the sending
            const saved = store.save(userId(), { classId, className: currentClass?.name || '', date, entries });
            const r = await store.flush(userId(), saveAttendanceSheet);
            const stillHere = store.pending(userId()).find(s => s.id === saved.id);
            if (!stillHere) {
                window.showToast?.("Feuille d'appel enregistrée.");
            } else if (stillHere.error) {
                notifyError(`Appel refusé : ${stillHere.error}`);
            } else {
                window.showToast?.("Pas de connexion : l'appel est gardé sur ce téléphone et sera envoyé au retour du réseau.", 'warning');
            }
            r.rejected.filter(s => s.id !== saved.id).forEach(s => notifyError(`Appel refusé (${s.className}) : ${s.error}`));

            // Reload view
            renderTeacherAttendance(container);
        } catch (err) {
            console.error(err);
            btn.disabled = false;
            btn.innerHTML = '💾 Enregistrer l\'Appel';
            notifyError(err, "La feuille d'appel n'a pas pu être enregistrée.");
        }
    });
}

export async function renderTeacherGrades(container) {
    container.innerHTML = loadingHtml();
    const classes = await teacherClasses();
    if (classes.length === 0) { container.innerHTML = NO_CLASS(); return; }
    const currentClass = classes.find(c => c.id === state.selectedTeacherClassId);

    const [students, mine] = await Promise.all([
        fetchStudents({ class_id: state.selectedTeacherClassId }),
        fetchAssignments()
    ]);
    const className = escapeHtml(currentClass?.name || '');
    // A teacher only grades the subjects the direction assigned them in this class
    const subjects = mine.assignments.filter(a => a.class_id === state.selectedTeacherClassId).map(a => a.subject);

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Saisie des notes</h1>
                <div class="view-subtitle">Entrée des notes pour la classe : <strong>${className}</strong></div>
                <div class="u-mt-8">${classSwitcher(classes)}</div>
            </div>
            <button id="save-grades-btn" class="save-section-btn">💾 Valider les Notes</button>
        </div>

        <div class="u-wrap u-gap-14 class-header-bar">
            <div class="form-row">
                <div>
                    <label for="grade-subject" class="form-label u-mb-4">MATIÈRE</label>
                    <select id="grade-subject" class="filter-dropdown" style="padding:6px 12px; font-size:13px; min-width:200px;">
                        ${subjects.length === 0 ? '<option value="">Aucune matière affectée</option>' : subjects.map(sub =>
                            `<option value="${sub}" ${sub === state.lastGradeSubject ? 'selected' : ''}>${sub}</option>`).join('')}
                    </select>
                </div>
                <div>
                    <label for="grade-term" class="form-label u-mb-4">PÉRIODE</label>
                    <select id="grade-term" class="filter-dropdown" style="padding:6px 12px; font-size:13px;">
                        ${TERMS.map(t => `<option value="${t}" ${t === (state.lastGradeTerm || TERMS[0]) ? 'selected' : ''}>${t}</option>`).join('')}
                    </select>
                </div>
                <div>
                    <label for="grade-kind" class="form-label u-mb-4">ÉVALUATION</label>
                    <select id="grade-kind" class="filter-dropdown" style="padding:6px 12px; font-size:13px;">
                        <option value="devoir" ${state.lastGradeKind !== 'composition' ? 'selected' : ''}>Devoir</option>
                        <option value="composition" ${state.lastGradeKind === 'composition' ? 'selected' : ''}>Composition</option>
                    </select>
                </div>
                <div>
                    <label for="grade-coefficient" class="form-label u-mb-4">COEFFICIENT DE LA MATIÈRE</label>
                    <select id="grade-coefficient" class="filter-dropdown" style="padding:6px 12px; font-size:13px;">
                        ${[1, 2, 3, 4, 5, 6, 7, 8].map(c => `<option value="${c}" ${c === (state.lastGradeCoefficient || 2) ? 'selected' : ''}>${c}</option>`).join('')}
                    </select>
                </div>
            </div>
            <span class="u-fs-sm u-muted">Professeur : ${escapeHtml(state.user?.full_name || '')}</span>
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
                                <div class="u-fs-xs u-muted">Moy. actuelle: ${s.average !== null ? s.average + '/20' : 'N/A'}</div>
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

    onClassSwitch(container, renderTeacherGrades);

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
            notifyError("Aucune matière ne vous est affectée dans cette classe. Demandez à la direction de vous l'attribuer.");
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
            notifyError(err, "Les notes n'ont pas pu être enregistrées.");
        }
    });
}
