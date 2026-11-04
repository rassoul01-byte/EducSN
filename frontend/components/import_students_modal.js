// Batch Excel/CSV Student Importer Modal for Schools

import { API_BASE_URL, apiFetch, escapeHtml } from '../api.js';

export function openStudentImportModal(onImportSuccess) {
    let existingModal = document.getElementById('student-import-modal');
    if (existingModal) existingModal.remove();

    const modal = document.createElement('div');
    modal.id = 'student-import-modal';
    modal.className = 'modal-backdrop';
    modal.style.cssText = 'position:fixed; top:0; left:0; width:100vw; height:100vh; background:rgba(0,0,0,0.6); z-index:99999; display:flex; align-items:center; justify-content:center; backdrop-filter:blur(6px);';

    // Example rows shown in the preview only; nothing is imported until a CSV is pasted.
    const exampleStudents = [
        { first_name: "Abdoulaye", last_name: "Ndiaye", class_name: "3ème A", gender: "M", birth_date: "2010-04-12", parent_name: "Mamadou Ndiaye", parent_phone: "778901234" },
        { first_name: "Fatou", last_name: "Diop", class_name: "4ème A", gender: "F", birth_date: "2011-08-25", parent_name: "Babacar Diop", parent_phone: "776543210" },
        { first_name: "Cheikh", last_name: "Fall", class_name: "5ème A", gender: "M", birth_date: "2012-02-15", parent_name: "Awa Fall", parent_phone: "775551234" }
    ];

    let parsedStudents = [];

    modal.innerHTML = `
        <div style="background:var(--card-bg); width:95%; max-width:850px; border-radius:18px; border:1.5px solid var(--border-color); padding:28px; box-shadow:0 20px 40px rgba(0,0,0,0.3); font-family:'Outfit', sans-serif; color:var(--text-primary); max-height:90vh; overflow-y:auto;">
            
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:20px; border-bottom:1px solid var(--border-color); padding-bottom:14px;">
                <div>
                    <h2 style="font-size:20px; font-weight:800; color:var(--accent-color); margin:0;">
                        <i class="fa-solid fa-file-import"></i> Importation d'Élèves en Masse (Excel / CSV)
                    </h2>
                    <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">Importez les dossiers élèves et créez automatiquement les comptes parents et les classes.</div>
                </div>
                <button id="close-import-modal-btn" style="background:none; border:none; font-size:20px; color:var(--text-secondary); cursor:pointer;"><i class="fa-solid fa-xmark"></i></button>
            </div>

            <!-- Download Template & Instruction Header -->
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; background:var(--accent-light); padding:14px 18px; border-radius:12px; margin-bottom:20px; border:1px solid var(--accent-color);">
                <div style="font-size:13px; color:var(--accent-color); font-weight:600;">
                    <i class="fa-solid fa-circle-info"></i> Téléchargez le modèle CSV pré-formaté avec les colonnes : <code>Prénom, Nom, Classe, Sexe, DateNaissance, NomParent, TelephoneParent</code>
                </div>
                <button id="download-template-csv-btn" class="table-action-btn" style="background:var(--accent-color); color:white; border:none; font-weight:800; padding:8px 16px; border-radius:8px; font-size:12px;">
                    <i class="fa-solid fa-download"></i> Télécharger Modèle Excel/CSV
                </button>
            </div>

            <!-- Paste CSV area / File Input -->
            <div style="margin-bottom:20px;">
                <label style="display:block; font-size:12px; font-weight:700; color:var(--text-secondary); margin-bottom:6px;">
                    COLLER LES DONNÉES CSV OU GLISSER-DÉPOSER LE FICHIER :
                </label>
                <textarea id="csv-paste-textarea" style="width:100%; height:110px; padding:12px; border-radius:10px; border:1px solid var(--border-color); background:var(--bg-primary); color:var(--text-primary); font-family:monospace; font-size:12px;" placeholder="Prenom,Nom,Classe,Sexe,DateNaissance,NomParent,TelephoneParent&#10;Abdoulaye,Ndiaye,3ème A,M,2010-04-12,Mamadou Ndiaye,778901234&#10;Fatou,Diop,4ème A,F,2011-08-25,Babacar Diop,776543210"></textarea>
            </div>

            <!-- Preview Table Header -->
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                <h3 style="font-size:14px; font-weight:800; margin:0;"><i class="fa-solid fa-eye"></i> Aperçu Avant Importation (<span id="preview-count">0</span> élèves détectés — exemple ci-dessous)</h3>
            </div>

            <!-- Live Preview Table -->
            <div style="overflow-x:auto; margin-bottom:24px; max-height:220px; border:1px solid var(--border-color); border-radius:10px;">
                <table class="data-table" style="font-size:12px;">
                    <thead>
                        <tr>
                            <th>Prénom</th>
                            <th>Nom</th>
                            <th>Classe</th>
                            <th>Sexe</th>
                            <th>Date Naiss.</th>
                            <th>Nom Parent</th>
                            <th>Tél. Parent</th>
                        </tr>
                    </thead>
                    <tbody id="preview-students-tbody">
                        ${exampleStudents.map(s => `
                            <tr>
                                <td><strong>${escapeHtml(s.first_name)}</strong></td>
                                <td>${escapeHtml(s.last_name)}</td>
                                <td><span class="badge" style="background:#e0f2fe; color:#0369a1; font-weight:700;">${escapeHtml(s.class_name)}</span></td>
                                <td>${escapeHtml(s.gender)}</td>
                                <td><code>${escapeHtml(s.birth_date)}</code></td>
                                <td>${escapeHtml(s.parent_name)}</td>
                                <td><code>${escapeHtml(s.parent_phone)}</code></td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>

            <!-- Modal Footer Buttons -->
            <div style="display:flex; justify-content:flex-end; gap:12px;">
                <button id="cancel-import-btn" class="table-action-btn" style="padding:10px 18px;">Annuler</button>
                <button id="execute-import-btn" class="save-section-btn" style="background:var(--accent-color); color:white; font-weight:800; padding:12px 24px; border-radius:10px; border:none; box-shadow:0 4px 14px rgba(21,128,61,0.25);">
                    <i class="fa-solid fa-check-double"></i> Importer <span id="btn-import-count">0</span> Élèves Maintenant
                </button>
            </div>
        </div>
    `;

    document.body.appendChild(modal);

    // Parse CSV Textarea input dynamically
    const textarea = document.getElementById('csv-paste-textarea');
    textarea.addEventListener('input', () => {
        const text = textarea.value.trim();
        if (!text) return;

        const lines = text.split('\n');
        const newStudents = [];
        lines.forEach((line, idx) => {
            if (idx === 0 && line.toLowerCase().includes('prenom')) return; // Header skip
            const parts = line.split(',').map(p => p.trim());
            if (parts.length >= 3) {
                newStudents.push({
                    first_name: parts[0] || 'Élève',
                    last_name: parts[1] || 'Inscrit',
                    class_name: parts[2] || '3ème A',
                    gender: parts[3] || 'M',
                    birth_date: parts[4] || null,
                    parent_name: parts[5] || `Parent ${parts[1] || ''}`,
                    parent_phone: parts[6] || null
                });
            }
        });

        if (newStudents.length > 0) {
            parsedStudents = newStudents;
            document.getElementById('preview-count').textContent = parsedStudents.length;
            document.getElementById('btn-import-count').textContent = parsedStudents.length;
            document.getElementById('preview-students-tbody').innerHTML = parsedStudents.map(s => `
                <tr>
                    <td><strong>${escapeHtml(s.first_name)}</strong></td>
                    <td>${escapeHtml(s.last_name)}</td>
                    <td><span class="badge" style="background:#e0f2fe; color:#0369a1; font-weight:700;">${escapeHtml(s.class_name)}</span></td>
                    <td>${escapeHtml(s.gender)}</td>
                    <td><code>${escapeHtml(s.birth_date)}</code></td>
                    <td>${escapeHtml(s.parent_name)}</td>
                    <td><code>${escapeHtml(s.parent_phone)}</code></td>
                </tr>
            `).join('');
        }
    });

    // Download CSV Template
    document.getElementById('download-template-csv-btn').addEventListener('click', () => {
        const csvContent = "Prenom,Nom,Classe,Sexe,DateNaissance,NomParent,TelephoneParent\nAbdoulaye,Ndiaye,3ème A,M,2010-04-12,Mamadou Ndiaye,778901234\nFatou,Diop,4ème A,F,2011-08-25,Babacar Diop,776543210\nCheikh,Fall,5ème A,M,2012-02-15,Awa Fall,775551234";
        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = "Modele_Import_Eleves_EducSN.csv";
        a.click();
        URL.revokeObjectURL(url);
    });

    // Execute Import Action
    document.getElementById('execute-import-btn').addEventListener('click', async () => {
        const executeBtn = document.getElementById('execute-import-btn');
        if (parsedStudents.length === 0) {
            alert("Collez d'abord vos élèves au format CSV (l'exemple affiché n'est pas importé).");
            return;
        }
        executeBtn.disabled = true;
        executeBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Importation en cours...';

        try {
            const res = await apiFetch(`${API_BASE_URL}/students/import`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ students: parsedStudents })
            });

            const data = await res.json();
            if (res.ok) {
                if (window.showToast) window.showToast(`🎉 ${data.imported_count} élèves importés avec succès dans leurs classes !`);
                modal.remove();
                if (onImportSuccess) onImportSuccess();
            } else {
                alert(data.detail || "Erreur lors de l'importation");
            }
        } catch (err) {
            console.error(err);
            alert("Erreur de connexion lors de l'importation.");
        } finally {
            executeBtn.disabled = false;
        }
    });

    // Close handlers
    document.getElementById('close-import-modal-btn').addEventListener('click', () => modal.remove());
    document.getElementById('cancel-import-btn').addEventListener('click', () => modal.remove());
}
