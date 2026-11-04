// Timetable & teaching assignments (director) and "my week & homework" (teacher).

import {
    fetchAssignments, createAssignment, deleteAssignment,
    fetchTimetable, fetchMyTimetable, addTimetableSlot, deleteTimetableSlot,
    fetchHomework, addHomework, deleteHomework, WEEK_DAYS, formatDateFr,
} from '../api.js';
import { state } from '../app.js';

// Usual subjects (free entry also possible)
export const SUBJECTS = ['Mathématiques', 'Français', 'Anglais', 'Espagnol', 'Arabe', 'Histoire-Géographie', 'Sciences Physiques',
    'SVT', 'Philosophie', 'Éducation Civique', 'EPS', 'Informatique', 'Économie'];

const LABEL = 'display:block; font-size:12px; font-weight:600; color:var(--text-secondary); margin-bottom:4px;';
const INPUT = 'padding:6px 12px; font-size:13px;';
const loader = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
const muted = (text) => `<p style="font-size:13px; color:var(--text-secondary); margin:8px 0;">${text}</p>`;

/** Week grid: one column per day. Each slot shows hours, subject and the extra line (class or teacher). */
export function weekGrid(slots, { extra = (s) => s.teacher_name, deletable = false } = {}) {
    if (!slots.length) return muted("Aucun cours n'est encore planifié.");
    const days = WEEK_DAYS.map((name, i) => ({ name, slots: slots.filter(s => s.day_index === i + 1) }))
        .filter((d, i) => d.slots.length || i < 5);
    return `<div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:12px;">
        ${days.map(d => `
            <div style="background:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:10px;">
                <div style="font-weight:700; font-size:13px; margin-bottom:8px;">${d.name}</div>
                ${d.slots.length === 0 ? '<div style="font-size:12px; color:var(--text-secondary);">—</div>' : d.slots.map(s => `
                    <div style="border-left:3px solid var(--accent-color); padding:4px 8px; margin-bottom:8px; font-size:12px;">
                        <div style="display:flex; justify-content:space-between; gap:6px;">
                            <code>${s.hours}</code>
                            ${deletable ? `<button class="table-action-btn slot-delete" data-id="${s.id}" title="Supprimer ce créneau" aria-label="Supprimer ce créneau" style="padding:0 6px;">✕</button>` : ''}
                        </div>
                        <div style="font-weight:600; color:var(--accent-color);">${s.subject}</div>
                        <div style="color:var(--text-secondary);">${[extra(s), s.room].filter(Boolean).join(' · ')}</div>
                    </div>`).join('')}
            </div>`).join('')}
    </div>`;
}

/** Homework list; delete buttons on the items the user may delete. */
export function homeworkList(items, { showClass = false } = {}) {
    if (!items.length) return muted('Aucun devoir pour le moment.');
    return items.map(h => `
        <div style="background:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:12px; margin-bottom:10px;">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                <strong style="color:var(--accent-color); font-size:14px;">${h.subject}${showClass && h.class_name ? ` · ${h.class_name}` : ''}</strong>
                <span class="status-badge" style="font-size:10px; padding:2px 8px; ${h.status === 'À faire'
                    ? 'background-color:rgba(255,179,0,0.15); color:var(--warning-color);'
                    : 'background-color:rgba(0,0,0,0.05); color:var(--text-secondary);'}">${h.status}</span>
            </div>
            <p style="font-size:13px; line-height:1.4; margin:6px 0; white-space:pre-line;">${h.description}</p>
            <div style="display:flex; justify-content:space-between; align-items:center; font-size:12px;">
                <span style="color:var(--danger-color); font-weight:600;"><i class="fa-solid fa-clock"></i> Pour le ${formatDateFr(h.due_date)}</span>
                <span style="color:var(--text-secondary);">${h.author || ''}
                    ${h.can_delete ? `<button class="table-action-btn hw-delete" data-id="${h.id}" style="margin-left:6px;">Supprimer</button>` : ''}</span>
            </div>
        </div>`).join('');
}

function wireDeletes(container, selector, action, refresh, confirmText) {
    container.querySelectorAll(selector).forEach(btn => btn.addEventListener('click', async () => {
        if (confirmText && !confirm(confirmText)) return;
        btn.disabled = true;
        try { await action(btn.dataset.id); refresh(); } catch (err) { alert(err.message); btn.disabled = false; }
    }));
}

// --------------------------------------------------------------------------- //
// Director
// --------------------------------------------------------------------------- //
export async function renderDirectorTimetable(container) {
    container.innerHTML = loader;
    const data = await fetchAssignments();
    const { assignments, teachers, classes } = data;
    if (classes.length && !classes.some(c => c.id === state.selectedTimetableClassId)) {
        state.selectedTimetableClassId = classes[0].id;
    }
    const classId = state.selectedTimetableClassId;
    const slots = classId ? await fetchTimetable(classId) : [];
    const classSubjects = assignments.filter(a => a.class_id === classId).map(a => a.subject);
    const activeTeachers = teachers.filter(t => t.active);

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Emploi du temps & affectations</h1>
                <div class="view-subtitle">Confiez chaque matière d'une classe à un enseignant : il ne verra que ses classes et ne notera que ses matières.</div>
            </div>
        </div>

        <div class="profile-section-card" style="margin-bottom:24px;">
            <div class="section-card-title"><span><i class="fa-solid fa-chalkboard-user"></i> Affectations des enseignants</span></div>
            ${activeTeachers.length === 0 || classes.length === 0
                ? muted(activeTeachers.length === 0
                    ? "Créez d'abord les comptes enseignants dans « Équipe & Comptes »."
                    : "Importez d'abord vos élèves pour créer les classes.")
                : `<form id="assign-form" style="display:flex; flex-wrap:wrap; gap:12px; align-items:flex-end; margin-bottom:16px;">
                    <div><label for="as-teacher" style="${LABEL}">ENSEIGNANT</label>
                        <select id="as-teacher" class="filter-dropdown" style="${INPUT}" required>
                            ${activeTeachers.map(t => `<option value="${t.id}">${t.name}</option>`).join('')}</select></div>
                    <div><label for="as-class" style="${LABEL}">CLASSE</label>
                        <select id="as-class" class="filter-dropdown" style="${INPUT}" required>
                            ${classes.map(c => `<option value="${c.id}" ${c.id === classId ? 'selected' : ''}>${c.name}</option>`).join('')}</select></div>
                    <div><label for="as-subject" style="${LABEL}">MATIÈRE</label>
                        <input id="as-subject" list="subject-list" class="filter-dropdown" style="${INPUT} min-width:180px;" required maxlength="80" placeholder="Choisir ou saisir"></div>
                    <button type="submit" class="save-section-btn">Affecter</button>
                </form>`}
            <datalist id="subject-list">${SUBJECTS.map(s => `<option value="${s}"></option>`).join('')}</datalist>
            ${assignments.length === 0 ? muted('Aucune affectation pour le moment.') : `
                <div style="overflow-x:auto;"><table class="data-table">
                    <thead><tr><th>Classe</th><th>Matière</th><th>Enseignant</th><th></th></tr></thead>
                    <tbody>${assignments.map(a => `<tr>
                        <td>${a.class_name}</td><td><strong>${a.subject}</strong></td><td>${a.teacher_name}</td>
                        <td style="text-align:right;"><button class="table-action-btn as-delete" data-id="${a.id}">Retirer</button></td>
                    </tr>`).join('')}</tbody>
                </table></div>`}
        </div>

        <div class="profile-section-card">
            <div class="section-card-title" style="flex-wrap:wrap; gap:12px;">
                <span><i class="fa-solid fa-calendar-days"></i> Emploi du temps</span>
                ${classes.length ? `<select id="tt-class" class="filter-dropdown" style="${INPUT}" aria-label="Classe">
                    ${classes.map(c => `<option value="${c.id}" ${c.id === classId ? 'selected' : ''}>${c.name}</option>`).join('')}</select>` : ''}
            </div>
            ${classes.length ? `
            <form id="slot-form" style="display:flex; flex-wrap:wrap; gap:12px; align-items:flex-end; margin:12px 0 16px;">
                <div><label for="sl-day" style="${LABEL}">JOUR</label>
                    <select id="sl-day" class="filter-dropdown" style="${INPUT}">
                        ${WEEK_DAYS.map((d, i) => `<option value="${i + 1}">${d}</option>`).join('')}</select></div>
                <div><label for="sl-start" style="${LABEL}">DÉBUT</label>
                    <input id="sl-start" type="time" class="filter-dropdown" style="${INPUT}" value="08:00" required></div>
                <div><label for="sl-end" style="${LABEL}">FIN</label>
                    <input id="sl-end" type="time" class="filter-dropdown" style="${INPUT}" value="10:00" required></div>
                <div><label for="sl-subject" style="${LABEL}">MATIÈRE</label>
                    <input id="sl-subject" list="class-subject-list" class="filter-dropdown" style="${INPUT} min-width:160px;" required maxlength="80">
                    <datalist id="class-subject-list">${[...new Set([...classSubjects, ...SUBJECTS])].map(s => `<option value="${s}"></option>`).join('')}</datalist></div>
                <div><label for="sl-room" style="${LABEL}">SALLE</label>
                    <input id="sl-room" class="filter-dropdown" style="${INPUT} width:110px;" maxlength="40" placeholder="ex. B1"></div>
                <button type="submit" class="save-section-btn">Ajouter le cours</button>
            </form>
            <p style="font-size:12px; color:var(--text-secondary); margin:0 0 12px;">L'enseignant affecté à la matière est rattaché automatiquement ; les chevauchements (classe ou enseignant) sont refusés.</p>
            ${weekGrid(slots, { deletable: true })}` : ''}
        </div>
    `;

    const refresh = () => renderDirectorTimetable(container);

    container.querySelector('#assign-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        try {
            await createAssignment({
                teacher_user_id: container.querySelector('#as-teacher').value,
                class_id: parseInt(container.querySelector('#as-class').value, 10),
                subject: container.querySelector('#as-subject').value.trim(),
            });
            window.showToast?.('Affectation enregistrée.');
            refresh();
        } catch (err) { alert(err.message); }
    });
    wireDeletes(container, '.as-delete', deleteAssignment, refresh, "Retirer cette matière à l'enseignant ?");

    container.querySelector('#tt-class')?.addEventListener('change', (e) => {
        state.selectedTimetableClassId = parseInt(e.target.value, 10);
        refresh();
    });
    container.querySelector('#slot-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        try {
            await addTimetableSlot(classId, {
                day: parseInt(container.querySelector('#sl-day').value, 10),
                start_time: container.querySelector('#sl-start').value,
                end_time: container.querySelector('#sl-end').value,
                subject: container.querySelector('#sl-subject').value.trim(),
                room: container.querySelector('#sl-room').value.trim() || null,
            });
            window.showToast?.('Cours ajouté.');
            refresh();
        } catch (err) { alert(err.message); }
    });
    wireDeletes(container, '.slot-delete', deleteTimetableSlot, refresh, 'Supprimer ce cours ?');
}

// --------------------------------------------------------------------------- //
// Teacher
// --------------------------------------------------------------------------- //
export async function renderTeacherSchedule(container) {
    container.innerHTML = loader;
    const [{ assignments }, slots] = await Promise.all([fetchAssignments(), fetchMyTimetable()]);
    const classes = [...new Map(assignments.map(a => [a.class_id, a.class_name])).entries()];
    const homework = (await Promise.all(classes.map(([id, name]) =>
        fetchHomework(id).then(list => list.map(h => ({ ...h, class_name: name }))))))
        .flat().sort((a, b) => a.due_date.localeCompare(b.due_date));
    const today = new Date().toISOString().slice(0, 10);

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Mon emploi du temps & devoirs</h1>
                <div class="view-subtitle">Vos classes et matières sont attribuées par la direction.</div>
            </div>
        </div>

        <div class="profile-section-card" style="margin-bottom:24px;">
            <div class="section-card-title"><span><i class="fa-solid fa-chalkboard-user"></i> Mes classes et matières</span></div>
            ${assignments.length === 0
                ? muted("Aucune classe ne vous est encore affectée. Demandez à la direction de vous attribuer vos classes et matières.")
                : `<div style="display:flex; flex-wrap:wrap; gap:8px;">${assignments.map(a =>
                    `<span class="status-badge" style="font-size:12px; padding:4px 10px;">${a.class_name} · ${a.subject}</span>`).join('')}</div>`}
        </div>

        <div class="profile-section-card" style="margin-bottom:24px;">
            <div class="section-card-title"><span><i class="fa-solid fa-calendar-days"></i> Ma semaine</span></div>
            ${weekGrid(slots, { extra: (s) => s.class_name })}
        </div>

        ${assignments.length ? `
        <div class="profile-section-card" style="margin-bottom:24px;">
            <div class="section-card-title"><span><i class="fa-solid fa-book-bookmark"></i> Donner un devoir</span></div>
            <form id="hw-form" style="display:flex; flex-direction:column; gap:12px; max-width:640px;">
                <div style="display:flex; flex-wrap:wrap; gap:12px;">
                    <div><label for="hw-target" style="${LABEL}">CLASSE ET MATIÈRE</label>
                        <select id="hw-target" class="filter-dropdown" style="${INPUT}">
                            ${assignments.map((a, i) => `<option value="${i}">${a.class_name} · ${a.subject}</option>`).join('')}</select></div>
                    <div><label for="hw-due" style="${LABEL}">POUR LE</label>
                        <input id="hw-due" type="date" class="filter-dropdown" style="${INPUT}" min="${today}" required></div>
                </div>
                <div><label for="hw-desc" style="${LABEL}">CONSIGNE</label>
                    <textarea id="hw-desc" class="filter-dropdown" rows="3" style="${INPUT} width:100%; resize:vertical;" minlength="3" maxlength="1000" required placeholder="ex. Exercices 4 et 5 page 120"></textarea></div>
                <div><button type="submit" class="save-section-btn">Publier le devoir</button></div>
            </form>
        </div>` : ''}

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-list-check"></i> Devoirs de mes classes</span></div>
            ${homeworkList(homework, { showClass: true })}
        </div>
    `;

    const refresh = () => renderTeacherSchedule(container);
    container.querySelector('#hw-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const a = assignments[parseInt(container.querySelector('#hw-target').value, 10)];
        try {
            await addHomework({
                class_id: a.class_id, subject: a.subject,
                description: container.querySelector('#hw-desc').value.trim(),
                due_date: container.querySelector('#hw-due').value,
            });
            window.showToast?.('Devoir publié : élèves et parents le voient dans leur espace.');
            refresh();
        } catch (err) { alert(err.message); }
    });
    wireDeletes(container, '.hw-delete', deleteHomework, refresh, 'Supprimer ce devoir ?');
}
