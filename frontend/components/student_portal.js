import { fetchStudentDetail, fetchTimetable, fetchHomework } from '../api.js';
import { state } from '../app.js';
import { weekGrid, homeworkList } from './timetable_portal.js';

export async function renderStudentPortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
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
        <div class="parent-dashboard-grid" style="align-items: flex-start;">
            <!-- Left: Weekly Timetable -->
            <div class="profile-section-card" style="flex: 2;">
                <div class="section-card-title"><span><i class="fa-solid fa-calendar-days"></i> Emploi du Temps Hebdomadaire</span></div>
                <p style="font-size:12px; color:var(--text-secondary); margin-bottom:16px;">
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
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:16px;">
                        <span style="font-size:14px; color:var(--text-secondary);">Moyenne Générale :</span>
                        <strong style="font-size:22px; color:var(--accent-color);">${s.average !== null ? s.average + '/20' : 'N/A'}</strong>
                    </div>
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px;">
                        <span style="font-size:14px; color:var(--text-secondary);">Absences totales :</span>
                        <strong style="font-size:16px; color:var(--danger-color);">${s.absences_count} cours</strong>
                    </div>
                </div>
            </div>
        </div>
    `;
}
