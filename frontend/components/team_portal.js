// Director screen: staff accounts (teachers, accountants) and family access (parents, students)

import {
    fetchTeam, createStaffAccount, createParentAccount, createStudentAccount,
    regenerateActivationCode, setAccountStatus
} from '../api.js';

const STATUS = {
    none: { label: 'Aucun accès', bg: 'rgba(148,163,184,0.18)', color: 'var(--text-secondary)' },
    pending: { label: "En attente d'activation", bg: 'rgba(255,179,0,0.15)', color: 'var(--warning-color)' },
    active: { label: 'Actif', bg: 'rgba(0,230,118,0.15)', color: 'var(--success-color)' },
    disabled: { label: 'Désactivé', bg: 'rgba(255,61,0,0.15)', color: 'var(--danger-color)' }
};

function statusBadge(status) {
    const s = STATUS[status] || STATUS.none;
    return `<span class="status-badge" style="background-color:${s.bg}; color:${s.color};">${s.label}</span>`;
}

function openModal(innerHtml) {
    document.getElementById('team-modal')?.remove();
    const modal = document.createElement('div');
    modal.id = 'team-modal';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.style.cssText = 'position:fixed; inset:0; background:rgba(0,0,0,0.55); z-index:99999; display:flex; align-items:center; justify-content:center; padding:16px;';
    modal.innerHTML = `
        <div style="background:var(--card-bg); color:var(--text-primary); width:100%; max-width:520px; border-radius:18px; border:1px solid var(--border-color); padding:26px; max-height:90vh; overflow-y:auto;">
            ${innerHtml}
        </div>`;
    modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
    document.body.appendChild(modal);
    modal.querySelector('input, button')?.focus();
    return modal;
}

/** Shows the one-time activation code to hand over to the person. */
function showCredentials(data) {
    const waUrl = typeof data.whatsapp_url === 'string' && data.whatsapp_url.startsWith('https://wa.me/') ? data.whatsapp_url : null;
    const modal = openModal(`
        <h2 style="font-size:19px; font-weight:800; margin:0 0 4px;"><i class="fa-solid fa-key" style="color:var(--accent-color);"></i> Accès créé pour ${data.user.full_name}</h2>
        <p style="font-size:13px; color:var(--text-secondary); margin:0 0 18px;">Transmettez ces informations à la personne. <strong>Le code ne sera plus affiché</strong> : en cas de perte, générez-en un nouveau.</p>
        <div style="display:grid; gap:10px; margin-bottom:18px;">
            <div><div class="phone-input-lbl">IDENTIFIANT DE CONNEXION</div><code style="font-size:15px;">${data.identifier}</code></div>
            <div><div class="phone-input-lbl">CODE D'ACTIVATION (valable ${data.expires_in_days} jours)</div>
                <div id="team-code" style="font-size:28px; font-weight:800; letter-spacing:4px; color:var(--accent-color);">${data.activation_code}</div></div>
        </div>
        <label class="phone-input-lbl" for="team-message">MESSAGE À ENVOYER</label>
        <textarea id="team-message" class="phone-text-field" rows="6" readonly style="width:100%; margin-top:6px; resize:vertical;"></textarea>
        <div style="display:flex; flex-wrap:wrap; gap:10px; margin-top:16px; justify-content:flex-end;">
            <button class="table-action-btn" id="team-copy-btn"><i class="fa-solid fa-copy"></i> Copier le message</button>
            ${waUrl ? `<a class="table-action-btn" id="team-wa-btn" href="${waUrl}" target="_blank" rel="noopener" style="background:#25d366; color:#fff; border:none; text-decoration:none;"><i class="fa-brands fa-whatsapp"></i> Envoyer par WhatsApp</a>` : ''}
            <button class="save-section-btn" id="team-close-btn">J'ai transmis le code</button>
        </div>`);
    modal.querySelector('#team-message').value = data.message;
    modal.querySelector('#team-copy-btn').addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(data.message);
            window.showToast?.('Message copié.');
        } catch (_) {
            modal.querySelector('#team-message').select();
        }
    });
    modal.querySelector('#team-close-btn').addEventListener('click', () => modal.remove());
}

/** Asks for an email / phone (student accounts have no default identifier). */
function askIdentifier(title, onSubmit) {
    const modal = openModal(`
        <h2 style="font-size:18px; font-weight:800; margin:0 0 6px;">${title}</h2>
        <p style="font-size:13px; color:var(--text-secondary); margin:0 0 16px;">Renseignez au moins un identifiant de connexion.</p>
        <form id="team-id-form" style="display:grid; gap:12px;">
            <div><label class="phone-input-lbl" for="team-id-email">EMAIL</label>
                <input id="team-id-email" type="email" class="phone-text-field" style="width:100%; margin-top:6px;" placeholder="eleve@exemple.sn"></div>
            <div><label class="phone-input-lbl" for="team-id-phone">TÉLÉPHONE</label>
                <input id="team-id-phone" type="tel" class="phone-text-field" style="width:100%; margin-top:6px;" placeholder="77 123 45 67"></div>
            <div style="display:flex; gap:10px; justify-content:flex-end;">
                <button type="button" class="table-action-btn" id="team-id-cancel">Annuler</button>
                <button type="submit" class="save-section-btn">Créer l'accès</button>
            </div>
        </form>`);
    modal.querySelector('#team-id-cancel').addEventListener('click', () => modal.remove());
    modal.querySelector('#team-id-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const email = modal.querySelector('#team-id-email').value.trim();
        const phone = modal.querySelector('#team-id-phone').value.trim();
        if (!email && !phone) { alert('Renseignez un email ou un téléphone.'); return; }
        const payload = {};
        if (email) payload.email = email;
        if (phone) payload.phone = phone;
        modal.remove();
        await onSubmit(payload);
    });
}

export async function renderTeamPortal(container) {
    container.innerHTML = `<div class="loader-container" style="text-align:center; padding:40px;"><div class="loader"></div></div>`;
    const team = await fetchTeam();

    const familyAction = (status, userId, kind, studentId) => {
        if (status === 'none') {
            return `<button class="table-action-btn team-create-${kind}" data-student="${studentId}"><i class="fa-solid fa-user-plus"></i> Créer l'accès</button>`;
        }
        return `<button class="table-action-btn team-new-code" data-user="${userId}"><i class="fa-solid fa-rotate"></i> Nouveau code</button>`;
    };

    container.innerHTML = `
        <div class="view-title-container">
            <div>
                <h1 class="view-title">Équipe & Comptes</h1>
                <div class="view-subtitle">Créez les accès de votre équipe et des familles. Chaque personne active son compte avec un code à usage unique.</div>
            </div>
        </div>

        <div class="profile-section-card" style="margin-bottom:28px;">
            <div class="section-card-title"><span><i class="fa-solid fa-user-plus"></i> Ajouter un membre de l'équipe</span></div>
            <form id="team-staff-form" style="display:flex; flex-wrap:wrap; gap:14px; align-items:flex-end;">
                <div style="flex:1 1 200px;"><label class="phone-input-lbl" for="staff-name">NOM COMPLET</label>
                    <input id="staff-name" class="phone-text-field" required minlength="2" style="width:100%; margin-top:6px;" placeholder="Ex : Aïssatou Diallo"></div>
                <div style="flex:0 1 160px;"><label class="phone-input-lbl" for="staff-role">RÔLE</label>
                    <select id="staff-role" class="phone-text-field" style="width:100%; margin-top:6px; background-color:var(--bg-primary); color:var(--text-primary);">
                        <option value="teacher">Enseignant</option>
                        <option value="accountant">Comptable</option>
                    </select></div>
                <div style="flex:1 1 180px;"><label class="phone-input-lbl" for="staff-email">EMAIL</label>
                    <input id="staff-email" type="email" class="phone-text-field" style="width:100%; margin-top:6px;" placeholder="facultatif si téléphone"></div>
                <div style="flex:1 1 150px;"><label class="phone-input-lbl" for="staff-phone">TÉLÉPHONE</label>
                    <input id="staff-phone" type="tel" class="phone-text-field" style="width:100%; margin-top:6px;" placeholder="77 123 45 67"></div>
                <div style="flex:1 1 150px;" id="staff-speciality-wrap"><label class="phone-input-lbl" for="staff-speciality">MATIÈRE</label>
                    <input id="staff-speciality" class="phone-text-field" style="width:100%; margin-top:6px;" placeholder="Ex : Mathématiques"></div>
                <button type="submit" class="save-section-btn" style="height:44px;">Créer l'accès</button>
            </form>
        </div>

        <div class="profile-section-card" style="margin-bottom:28px;">
            <div class="section-card-title"><span><i class="fa-solid fa-users"></i> Équipe (${team.staff.length})</span></div>
            <div style="overflow-x:auto;">
                <table class="data-table">
                    <thead><tr><th>Nom</th><th>Rôle</th><th>Identifiant</th><th>Statut</th><th style="text-align:right;">Actions</th></tr></thead>
                    <tbody>
                        ${team.staff.map(u => `
                            <tr>
                                <td><strong>${u.full_name}</strong></td>
                                <td>${u.role_label}</td>
                                <td><code>${u.email || u.phone || ''}</code></td>
                                <td>${statusBadge(u.status)}</td>
                                <td style="text-align:right;">
                                    ${u.role === 'director' ? '<span style="font-size:12px; color:var(--text-secondary);">Vous</span>' : `
                                    <div style="display:flex; gap:8px; justify-content:flex-end; flex-wrap:wrap;">
                                        <button class="table-action-btn team-new-code" data-user="${u.id}"><i class="fa-solid fa-rotate"></i> Nouveau code</button>
                                        <button class="table-action-btn team-toggle" data-user="${u.id}" data-active="${u.status !== 'disabled'}"
                                            style="color:${u.status === 'disabled' ? 'var(--success-color)' : 'var(--danger-color)'};">
                                            ${u.status === 'disabled' ? 'Réactiver' : 'Désactiver'}</button>
                                    </div>`}
                                </td>
                            </tr>`).join('')}
                    </tbody>
                </table>
            </div>
        </div>

        <div class="profile-section-card">
            <div class="section-card-title"><span><i class="fa-solid fa-people-roof"></i> Accès des familles</span></div>
            <p style="font-size:13px; color:var(--text-secondary); margin:0 0 14px;">Un seul compte parent suffit pour tous ses enfants inscrits (même numéro de téléphone).</p>
            <input id="team-family-filter" class="phone-text-field" type="search" placeholder="Rechercher un élève ou un parent…" aria-label="Rechercher une famille" style="width:100%; max-width:360px; margin-bottom:14px;">
            <div style="overflow-x:auto;">
                <table class="data-table">
                    <thead><tr><th>Élève</th><th>Classe</th><th>Parent</th><th>Accès parent</th><th>Accès élève</th></tr></thead>
                    <tbody id="team-family-rows">
                        ${team.families.length === 0 ? `<tr><td colspan="5" style="text-align:center; padding:20px; color:var(--text-secondary);">Aucun élève inscrit. Importez vos élèves depuis le tableau de bord.</td></tr>` :
                        team.families.map(f => `
                            <tr data-search="${(f.student_name + ' ' + (f.parent_name || '') + ' ' + (f.parent_phone || '')).toLowerCase()}">
                                <td><strong>${f.student_name}</strong></td>
                                <td>${f.class_name}</td>
                                <td>${f.parent_name || '<em style="color:var(--text-secondary);">Non renseigné</em>'}<br><code style="font-size:11px;">${f.parent_phone || ''}</code></td>
                                <td><div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">${statusBadge(f.parent_account_status)}${f.parent_name ? familyAction(f.parent_account_status, f.parent_user_id, 'parent', f.student_id) : ''}</div></td>
                                <td><div style="display:flex; flex-direction:column; gap:6px; align-items:flex-start;">${statusBadge(f.student_account_status)}${familyAction(f.student_account_status, f.student_user_id, 'student', f.student_id)}</div></td>
                            </tr>`).join('')}
                    </tbody>
                </table>
            </div>
        </div>
    `;

    const refresh = () => renderTeamPortal(container);
    const run = async (btn, action) => {
        btn.disabled = true;
        try {
            const data = await action();
            if (data?.activation_code) showCredentials(data);
            await refresh();
        } catch (e) {
            alert(e.message);
            btn.disabled = false;
        }
    };

    const roleSelect = container.querySelector('#staff-role');
    const specialityWrap = container.querySelector('#staff-speciality-wrap');
    roleSelect.addEventListener('change', () => {
        specialityWrap.style.display = roleSelect.value === 'teacher' ? '' : 'none';
    });

    container.querySelector('#team-staff-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const payload = {
            full_name: container.querySelector('#staff-name').value.trim(),
            role: roleSelect.value
        };
        const email = container.querySelector('#staff-email').value.trim();
        const phone = container.querySelector('#staff-phone').value.trim();
        const speciality = container.querySelector('#staff-speciality').value.trim();
        if (!email && !phone) { alert('Renseignez un email ou un téléphone : ce sera son identifiant de connexion.'); return; }
        if (email) payload.email = email;
        if (phone) payload.phone = phone;
        if (speciality && payload.role === 'teacher') payload.speciality = speciality;
        await run(e.submitter || e.target.querySelector('button[type=submit]'), () => createStaffAccount(payload));
    });

    container.querySelectorAll('.team-new-code').forEach(btn => btn.addEventListener('click', () => {
        if (!confirm("Générer un nouveau code ? L'ancien code ne fonctionnera plus.")) return;
        run(btn, () => regenerateActivationCode(btn.dataset.user));
    }));

    container.querySelectorAll('.team-toggle').forEach(btn => btn.addEventListener('click', () => {
        const disable = btn.dataset.active === 'true';
        if (disable && !confirm('Désactiver ce compte ? La personne ne pourra plus se connecter.')) return;
        run(btn, () => setAccountStatus(btn.dataset.user, !disable));
    }));

    container.querySelectorAll('.team-create-parent').forEach(btn => btn.addEventListener('click', () => {
        run(btn, () => createParentAccount(btn.dataset.student));
    }));

    container.querySelectorAll('.team-create-student').forEach(btn => btn.addEventListener('click', () => {
        askIdentifier("Créer l'accès élève", (payload) => run(btn, () => createStudentAccount(btn.dataset.student, payload)));
    }));

    container.querySelector('#team-family-filter').addEventListener('input', (e) => {
        const q = e.target.value.trim().toLowerCase();
        container.querySelectorAll('#team-family-rows tr[data-search]').forEach(tr => {
            tr.style.display = !q || tr.dataset.search.includes(q) ? '' : 'none';
        });
    });
}

