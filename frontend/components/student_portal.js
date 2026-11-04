import { fetchStudentDetail, API_BASE_URL, apiFetch } from '../api.js';
import { state } from '../app.js';

export async function renderStudentPortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    
    // Student linked to the logged-in account (set by app.js)
    const studentId = state.selectedParentStudentId;
    const s = await fetchStudentDetail(studentId);
    
    // Fetch timetable and homework
    const timetableRes = await apiFetch(`${API_BASE_URL}/timetable/${s.class_id}`);
    const timetable = timetableRes.ok ? await timetableRes.json() : [];
    
    const homeworkRes = await apiFetch(`${API_BASE_URL}/homework/${s.class_id}`);
    const homeworks = homeworkRes.ok ? await homeworkRes.json() : [];
    
    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Portail Élève : ${s.name}</h1>
                <div class="view-subtitle">Classe de ${s.class_name} | Matricule : <code>${s.student_number}</code></div>
            </div>
        </div>

        <!-- Timetable and Homework tabs grid -->
        <div class="parent-dashboard-grid" style="align-items: flex-start;">
            <!-- Left: Weekly Timetable -->
            <div class="profile-section-card" style="flex: 2;">
                <div class="section-card-title"><i class="fa-solid fa-calendar-days"></i> Emploi du Temps Hebdomadaire</div>
                <p style="font-size:12px; color:var(--text-secondary); margin-bottom:16px;">
                    Horaires officiels de la classe de ${s.class_name} pour l'année en cours.
                </p>
                <div style="overflow-x: auto;">
                    <table class="data-table" style="font-size:13px;">
                        <thead>
                            <tr>
                                <th>Jour</th>
                                <th>Horaires</th>
                                <th>Matière</th>
                                <th>Salle</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${timetable.map(t => `
                                <tr>
                                    <td><strong>${t.day}</strong></td>
                                    <td><code>${t.hours}</code></td>
                                    <td style="color:var(--accent-color); font-weight:600;">${t.subject}</td>
                                    <td><span style="font-size:12px; opacity:0.8;"><i class="fa-solid fa-location-dot"></i> ${t.room}</span></td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- Right: Homework Assignments and Grades -->
            <div style="display:flex; flex-direction:column; gap:24px; flex: 1.2;">
                <!-- Homework Card -->
                <div class="profile-section-card">
                    <div class="section-card-title"><i class="fa-solid fa-book-bookmark"></i> Cahier de Textes & Devoirs</div>
                    <div class="sms-list" style="margin-top:12px; max-height:360px; overflow-y:auto; gap:12px;">
                        ${homeworks.length === 0 ? `
                            <p style="font-size:13px; color:var(--text-secondary); text-align:center;">Aucun devoir à faire.</p>
                        ` : homeworks.map(h => `
                            <div style="background-color:var(--bg-primary); border:1px solid var(--border-color); border-radius:12px; padding:12px; display:flex; flex-direction:column; gap:4px;">
                                <div style="display:flex; justify-content:space-between; align-items:center;">
                                    <strong style="color:var(--accent-color); font-size:14px;">${h.subject}</strong>
                                    <span class="status-badge" style="font-size:10px; padding:2px 8px; background-color:rgba(255,179,0,0.15); color:var(--warning-color);">${h.status}</span>
                                </div>
                                <p style="font-size:12px; color:var(--text-secondary); line-height:1.4; margin:4px 0;">${h.description}</p>
                                <span style="font-size:11px; color:var(--danger-color); font-weight:600;"><i class="fa-solid fa-clock"></i> Pour : ${h.due_date}</span>
                            </div>
                        `).join('')}
                    </div>
                </div>

                <!-- Academic Results Summary -->
                <div class="profile-section-card">
                    <div class="section-card-title"><i class="fa-solid fa-chart-simple"></i> Mes Résultats Académiques</div>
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
