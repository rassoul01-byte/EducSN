import { fetchStudentDetail, fetchTimetable, fetchHomework } from '../api.js';
import { state } from '../app.js';
import { weekGrid, homeworkList } from './timetable_portal.js';

export async function renderStudentPortal(container) {
    container.innerHTML = `<div class="u-text-center u-p-40 loader-container"><div class="loader"></div></div>`;
    
    // Student linked to the logged-in account (set by app.js)
    const studentId = state.selectedParentStudentId;
    const s = await fetchStudentDetail(studentId);
    
    const [timetable, homeworks] = s.class_id
        ? await Promise.all([fetchTimetable(s.class_id).catch(() => []), fetchHomework(s.class_id).catch(() => [])])
        : [[], []];
    const isParent = state.role === 'parent';
    
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">${isParent ? 'Emploi du temps & devoirs' : 'Portail Élève'} : ${s.name}</h1>
                <div class="view-subtitle">Classe de ${s.class_name} | Matricule : <code>${s.student_number}</code></div>
            </div>
        </div>

        <!-- Timetable and Homework tabs grid -->
        <div class="u-items-start parent-dashboard-grid">
            <!-- Left: Weekly Timetable -->
            <div class="u-flex-2 profile-section-card">
                <div class="section-card-title"><span><i class="fa-solid fa-calendar-days"></i> Emploi du Temps Hebdomadaire</span></div>
                <p class="u-fs-sm u-muted u-mb-16">
                    Cours de la classe de ${s.class_name}, définis par la direction.
                </p>
                ${weekGrid(timetable)}
            </div>

            <!-- Right: Homework Assignments and Grades -->
            <div style="display:flex; flex-direction:column; gap:24px; flex: 1.2;">
                <!-- Homework Card -->
                <div class="profile-section-card">
                    <div class="section-card-title"><span><i class="fa-solid fa-book-bookmark"></i> Cahier de Textes & Devoirs</span></div>
                    <div style="margin-top:12px; max-height:420px; overflow-y:auto;">${homeworkList(homeworks)}</div>
                </div>

                <!-- Academic Results Summary -->
                <div class="profile-section-card">
                    <div class="section-card-title"><span><i class="fa-solid fa-chart-simple"></i> Mes Résultats Académiques</span></div>
                    <div class="u-flex u-justify-between u-items-center u-mt-16">
                        <span class="u-fs-base u-muted">Moyenne Générale :</span>
                        <strong class="u-fs-3xl u-accent">${s.average !== null ? s.average + '/20' : 'N/A'}</strong>
                    </div>
                    <div class="u-flex u-justify-between u-items-center u-mt-8">
                        <span class="u-fs-base u-muted">Absences totales :</span>
                        <strong class="u-fs-lg u-danger">${s.absences_count} cours</strong>
                    </div>
                </div>
            </div>
        </div>
    `;
}
