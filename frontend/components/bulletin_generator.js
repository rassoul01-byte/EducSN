// Director "Bulletins" page: school information printed on the bulletins, class
import { readLogo } from '../logo.js';
import { notifyError, confirmDialog, loadingHtml } from '../ui_states.js';
// overview for a period (averages, ranks, decisions), preview PDF and publication.
// Every figure comes from the API (services/grading.py, services/report_cards.py).

import {
    fetchClasses, fetchSchoolSettings, saveSchoolSettings, fetchClassReportCards,
    publishReportCards, openPdf, TERMS, saveSchoolLogo } from '../api.js';

const pageState = { classId: null, term: TERMS[0] };

function field(id, label, value, placeholder = '') {
    return `
        <div style="flex:1 1 180px;">
            <label class="phone-input-lbl" for="${id}">${label}</label>
            <input id="${id}" class="u-w-full u-mt-6 phone-text-field" value="${value || ''}" placeholder="${placeholder}">
        </div>`;
}

export async function renderBulletinGenerator(container) {
    container.innerHTML = loadingHtml();
    const [classes, school] = await Promise.all([fetchClasses(), fetchSchoolSettings()]);
    if (!pageState.classId || !classes.some(c => c.id === pageState.classId)) {
        pageState.classId = classes[0]?.id || null;
    }

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Bulletins scolaires</h1>
                <div class="view-subtitle">Calculés à partir des notes saisies (moyennes pondérées, rang, décision du conseil). Une fois publiés, les bulletins sont archivés et visibles par les familles.</div>
            </div>
        </div>

        <div class="u-mb-24 profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-school"></i> En-tête des bulletins</span></div>
            <form id="school-settings-form" class="form-row">
                ${field('set-name', "NOM DE L'ÉTABLISSEMENT", school.name)}
                ${field('set-academy', "INSPECTION D'ACADÉMIE (IA)", school.academy, 'Ex : DAKAR')}
                ${field('set-ief', 'IEF', school.ief, 'Ex : DAKAR PLATEAU')}
                ${field('set-address', 'ADRESSE', school.address)}
                ${field('set-phone', 'TÉLÉPHONE', school.phone)}
                ${field('set-motto', 'DEVISE', school.motto, 'Ex : Travail - Discipline - Réussite')}
                <button type="submit" class="save-section-btn" style="height:44px;">Enregistrer</button>
            </form>
            <div class="u-flex u-wrap u-gap-10 u-items-center u-mt-16">
                <label class="phone-input-lbl" for="set-logo">LOGO (PNG, JPEG OU WEBP, 100 KO MAX)</label>
                <input type="file" id="set-logo" accept="image/png,image/jpeg,image/webp" class="phone-text-field">
                <button type="button" id="remove-logo" class="table-action-btn">Retirer le logo</button>
            </div>
        </div>

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-scroll"></i> Bulletins de la classe</span></div>
            ${classes.length === 0 ? '<p class="u-muted">Aucune classe. Importez d\'abord vos élèves.</p>' : `
            <div style="display:flex; flex-wrap:wrap; gap:14px; align-items:flex-end; margin-bottom:18px;">
                <div>
                    <label class="phone-input-lbl" for="bul-class">CLASSE</label>
                    <select id="bul-class" class="filter-dropdown" style="display:block; margin-top:6px; padding:8px 12px;">
                        ${classes.map(c => `<option value="${c.id}" ${c.id === pageState.classId ? 'selected' : ''}>${c.name}</option>`).join('')}
                    </select>
                </div>
                <div>
                    <label class="phone-input-lbl" for="bul-term">PÉRIODE</label>
                    <select id="bul-term" class="filter-dropdown" style="display:block; margin-top:6px; padding:8px 12px;">
                        ${TERMS.map(t => `<option value="${t}" ${t === pageState.term ? 'selected' : ''}>${t}</option>`).join('')}
                    </select>
                </div>
                <button id="bul-publish-btn" class="save-section-btn" style="height:40px; margin-left:auto;">
                    <i class="fa-solid fa-paper-plane"></i> Publier les bulletins de la classe
                </button>
            </div>
            <div id="bul-table" class="u-scroll-x"></div>`}
        </div>
    `;

    const saveLogo = async (logo) => {
        try {
            const res = await saveSchoolLogo(logo);
            window.setSchoolLogo?.(res.logo_url);
            window.showToast?.(res.logo_url ? 'Logo enregistré.' : 'Logo retiré.');
        } catch (err) {
            notifyError(err);
        }
    };
    container.querySelector('#set-logo')?.addEventListener('change', async (e) => {
        try {
            const logo = await readLogo(e.target.files[0]);
            if (logo) await saveLogo(logo);
        } catch (err) {
            notifyError(err.message);
        } finally {
            e.target.value = '';
        }
    });
    container.querySelector('#remove-logo')?.addEventListener('click', () => saveLogo(null));

    container.querySelector('#school-settings-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const val = id => container.querySelector(`#${id}`).value.trim() || null;
        try {
            await saveSchoolSettings({
                name: val('set-name') || school.name, academy: val('set-academy'), ief: val('set-ief'),
                address: val('set-address'), phone: val('set-phone'), motto: val('set-motto')
            });
            window.showToast?.("En-tête des bulletins enregistré.");
        } catch (err) {
            notifyError(err);
        }
    });

    if (!classes.length) return;

    const classSelect = container.querySelector('#bul-class');
    const termSelect = container.querySelector('#bul-term');
    const tableEl = container.querySelector('#bul-table');

    async function loadTable() {
        pageState.classId = parseInt(classSelect.value, 10);
        pageState.term = termSelect.value;
        tableEl.innerHTML = '<div class="loader" style="margin:20px auto;"></div>';
        const data = await fetchClassReportCards(pageState.classId, pageState.term);
        tableEl.innerHTML = `
            <table class="data-table">
                <thead><tr><th>Élève</th><th>Moyenne</th><th>Rang</th><th>Décision</th><th>Bulletin publié</th><th class="u-text-right">PDF</th></tr></thead>
                <tbody>
                    ${data.students.length === 0 ? '<tr><td colspan="6" class="empty-cell">Aucun élève dans cette classe.</td></tr>' :
                    data.students.map(row => `
                        <tr>
                            <td><strong>${row.name}</strong></td>
                            <td>${row.average !== null ? row.average.toFixed(2) + ' / 20' : '<span class="u-muted">Pas de note</span>'}</td>
                            <td>${row.rank_label || '-'}</td>
                            <td class="u-fs-sm">${row.decision || '-'}</td>
                            <td class="u-fs-sm">${row.published
                                ? `Version ${row.published.version} · ${new Date(row.published.published_at).toLocaleDateString('fr-FR')}`
                                : '<span class="u-muted">Non publié</span>'}</td>
                            <td class="u-text-right">
                                <div class="u-flex u-gap-6 u-justify-end u-wrap">
                                    ${row.average !== null ? `<button class="table-action-btn bul-preview" data-student="${row.student_id}" title="Calculé à partir des notes actuelles, non archivé">Aperçu</button>` : ''}
                                    ${row.published ? `<button class="table-action-btn bul-official" data-card="${row.published.id}" style="color:var(--success-color); border-color:var(--success-color);"><i class="fa-solid fa-file-pdf"></i> Officiel</button>` : ''}
                                </div>
                            </td>
                        </tr>`).join('')}
                </tbody>
            </table>`;

        tableEl.querySelectorAll('.bul-preview').forEach(btn => btn.addEventListener('click', () => {
            openPdf(`/students/${btn.dataset.student}/report.pdf?term=${encodeURIComponent(pageState.term)}`).catch(err => notifyError(err));
        }));
        tableEl.querySelectorAll('.bul-official').forEach(btn => btn.addEventListener('click', () => {
            openPdf(`/report-cards/${btn.dataset.card}/pdf`).catch(err => notifyError(err));
        }));
    }

    classSelect.addEventListener('change', loadTable);
    termSelect.addEventListener('change', loadTable);

    container.querySelector('#bul-publish-btn').addEventListener('click', async (e) => {
        const className = classSelect.options[classSelect.selectedIndex].textContent;
        const btn = e.currentTarget; // read before waiting: the event no longer has it afterwards
        if (!await confirmDialog({
            title: `Publier les bulletins ${pageState.term} de la ${className} ?`,
            message: "Les bulletins seront archivés (une nouvelle version s'ils l'étaient déjà) et les parents seront prévenus.",
            confirmLabel: 'Publier',
        })) return;
        btn.disabled = true;
        try {
            const res = await publishReportCards(pageState.classId, pageState.term);
            window.showToast?.(res.message);
            await loadTable();
        } catch (err) {
            notifyError(err);
        } finally {
            btn.disabled = false;
        }
    });

    await loadTable();
}
