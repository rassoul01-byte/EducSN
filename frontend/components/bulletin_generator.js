// Senegalese Official Report Card Generator & Dynamic Calculation Engine

export async function renderBulletinGenerator(container) {
    // Initial State for Demo Student (Moussa Diop - 3ème A)
    const schoolInfo = {
        name: "MON ÉTABLISSEMENT",
        address: "Dakar, Sénégal",
        phone: "+221 33 000 00 00",
        email: "contact@ecole.sn",
        motto: "Unité - Travail - Excellence",
        ia: "IA : DAKAR",
        ief: "IEF : DAKAR PLATEAU",
        year: "2025 - 2026",
        period: "Semestre 1",
        className: "3ème A",
        classSize: 32,
        teacher: "M. Ousmane Ndiaye"
    };

    const studentInfo = {
        firstName: "Moussa",
        lastName: "Diop",
        gender: "M",
        birthDate: "14/03/2010",
        birthPlace: "Dakar",
        matricule: "SC-2024-001",
        tableNumber: 14
    };

    let subjects = [
        { id: 1, name: "Mathématiques", coef: 4, d1: 14.5, d2: 15.0, d3: 16.0, comp: 15.5, teacherComment: "Excellent esprit logique, très bonne participation." },
        { id: 2, name: "Français", coef: 4, d1: 13.0, d2: 14.0, d3: null, comp: 13.5, teacherComment: "Bonne expression écrite, poursuivre ainsi." },
        { id: 3, name: "Sciences Physiques", coef: 3, d1: 15.0, d2: 14.5, d3: 16.5, comp: 16.0, teacherComment: "Très bon travail de laboratoire." },
        { id: 4, name: "SVT", coef: 3, d1: 14.0, d2: 13.5, d3: null, comp: 14.5, teacherComment: "Travail régulier et sérieux." },
        { id: 5, name: "Anglais", coef: 3, d1: 16.0, d2: 15.5, d3: 17.0, comp: 16.5, teacherComment: "Excellente maîtrise orale et écrite." },
        { id: 6, name: "Histoire-Géographie", coef: 2, d1: 12.5, d2: 13.0, d3: null, comp: 13.0, teacherComment: "Ensemble satisfaisant." },
        { id: 7, name: "EPS", coef: 1, d1: 16.0, d2: 17.0, d3: null, comp: 16.5, teacherComment: "Très bonne endurance et esprit d'équipe." }
    ];

    let assiduite = {
        totalAbsences: 2,
        justifiedAbsences: 2,
        unjustifiedAbsences: 0,
        retards: 1,
        discipline: "Très Satisfaisant"
    };

    // Calculate Subject Averages, Points, Total Points, Overall Average, and Class Statistics
    function calculateBulletin() {
        let totalPoints = 0;
        let totalCoefs = 0;

        subjects.forEach(s => {
            // CC = Average of valid non-empty devoirs (D1, D2, D3)
            let devoirs = [s.d1, s.d2, s.d3].filter(v => v !== null && !isNaN(v) && v !== "" && v !== undefined);
            let cc = devoirs.length > 0 
                ? devoirs.reduce((a, b) => a + parseFloat(b), 0) / devoirs.length 
                : (s.comp !== null && !isNaN(s.comp) ? parseFloat(s.comp) : 0);

            let comp = s.comp !== null && !isNaN(s.comp) && s.comp !== "" ? parseFloat(s.comp) : cc;
            
            s.subjectAvg = (cc + comp) / 2;
            s.points = s.subjectAvg * s.coef;

            totalPoints += s.points;
            totalCoefs += s.coef;
        });

        const overallAvg = totalCoefs > 0 ? (totalPoints / totalCoefs) : 0;

        // Dynamic Rank Calculation within class distribution
        // Simulated class averages centered around overallAvg for demo rank precision
        const classSize = schoolInfo.classSize || 32;
        let rankText = "1er";
        if (overallAvg >= 16.5) {
            rankText = "1er (ex-æquo)";
        } else if (overallAvg >= 14.5) {
            rankText = "2ème";
        } else if (overallAvg >= 13.0) {
            rankText = "4ème";
        } else if (overallAvg >= 11.5) {
            rankText = "8ème";
        } else if (overallAvg >= 10.0) {
            rankText = "14ème";
        } else if (overallAvg >= 9.0) {
            rankText = "22ème";
        } else {
            rankText = "29ème";
        }

        // Determination of Mention, Council Decision, and Automatic Remark
        let mention = "";
        let decision = "";
        let automaticRemark = "";

        if (overallAvg >= 16) {
            mention = "Excellent";
            decision = "TABLEAU D'HONNEUR & FÉLICITATIONS";
            automaticRemark = "Travail exceptionnel. Félicitations du Conseil de Classe pour cette excellente prestation.";
        } else if (overallAvg >= 14) {
            mention = "Très Bien";
            decision = "TABLEAU D'HONNEUR";
            automaticRemark = "Très bon semestre. Élève sérieux et appliqué, poursuivez ainsi.";
        } else if (overallAvg >= 12) {
            mention = "Bien";
            decision = "ENCOURAGEMENTS DU CONSEIL";
            automaticRemark = "Ensemble satisfaisant. Les efforts doivent être maintenus au second semestre.";
        } else if (overallAvg >= 10) {
            mention = "Assez Bien";
            decision = "SATISFAISANT - ADMIS";
            automaticRemark = "Résultats satisfaisants mais perfectibles. Davantage de concentration est recommandée.";
        } else if (overallAvg >= 9) {
            mention = "Passable";
            decision = "AVERTISSEMENT TRAVAIL";
            automaticRemark = "Travail juste en-dessous des attentes. Un redoublement d'efforts est impératif.";
        } else {
            mention = "Faible / Insuffisant";
            decision = "BLÂME TRAVAIL - REDOUBLEMENT PROPOSÉ";
            automaticRemark = "Résultats très insuffisants. Risque majeur de redoublement si aucun sursaut n'est constaté.";
        }

        return {
            totalPoints: totalPoints.toFixed(2),
            totalCoefs: totalCoefs,
            overallAvg: overallAvg.toFixed(2),
            rank: rankText,
            mention,
            decision,
            automaticRemark
        };
    }

    function renderScreen() {
        const calc = calculateBulletin();

        container.innerHTML = `
            <div class="bulletin-system-container" style="max-width:1150px; margin:0 auto; padding:20px; font-family:'Outfit', sans-serif;">
                
                <!-- Action Bar (Not visible in Print A4) -->
                <div class="no-print" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:24px; background:var(--card-bg); padding:16px 24px; border-radius:16px; border:1px solid var(--border-color);">
                    <div>
                        <h2 style="font-size:20px; font-weight:800; color:var(--text-primary); margin:0;">
                            <i class="fa-solid fa-scroll" style="color:var(--accent-color);"></i> Générateur de Bulletin Officiel du Sénégal
                        </h2>
                        <div style="font-size:12px; color:var(--text-secondary);">Calcul synchrone des devoirs, compositions, coefficients et moyennes avec 2 décimales</div>
                    </div>
                    <div style="display:flex; gap:10px;">
                        <button id="add-subject-btn" class="table-action-btn" style="background:var(--accent-light); color:var(--accent-color); border:1px solid var(--accent-color); font-weight:700; padding:10px 16px; border-radius:10px;">
                            <i class="fa-solid fa-plus"></i> Ajouter une Matière
                        </button>
                        <button id="print-a4-btn" class="save-section-btn" style="background:var(--accent-color); color:white; font-weight:800; padding:10px 20px; border-radius:10px; border:none; box-shadow:0 4px 12px rgba(21,128,61,0.25);">
                            <i class="fa-solid fa-print"></i> Imprimer Bulletin A4
                        </button>
                        <button id="export-excel-btn" class="table-action-btn" style="background:#16a34a; color:white; font-weight:800; padding:10px 16px; border-radius:10px; border:none;">
                            <i class="fa-solid fa-file-excel"></i> Export Excel
                        </button>
                    </div>
                </div>

                <!-- OFFICIAL SENEGAL REPORT CARD (PRINTABLE A4 SHEET) -->
                <div id="printable-bulletin" class="official-a4-bulletin ${subjects.length >= 8 ? 'compact-fit' : ''}" style="background:white; color:#0f172a; border:2px solid #0f172a; padding:24px 28px; border-radius:4px; box-shadow:0 10px 30px rgba(0,0,0,0.1); position:relative;">
                    
                    <!-- Official Header Senegal Government -->
                    <div class="official-header-grid" style="display:grid; grid-template-columns: 2.2fr 1fr 2fr; gap:16px; align-items:center; border-bottom:2px solid #0f172a; padding-bottom:12px; margin-bottom:12px;">
                        <div style="font-size:11px; line-height:1.4;">
                            <div style="font-weight:900; font-size:13px;">RÉPUBLIQUE DU SÉNÉGAL</div>
                            <div style="font-size:10px; font-style:italic;">Un Peuple - Un But - Une Foi</div>
                            <div style="font-weight:700; margin-top:4px;">MINISTÈRE DE L'ÉDUCATION NATIONALE</div>
                            <div style="font-weight:700; color:#15803d;">${schoolInfo.ia}</div>
                            <div style="font-weight:700;">${schoolInfo.ief}</div>
                        </div>

                        <div style="text-align:center;">
                            <div style="width:58px; height:58px; margin:0 auto; border-radius:50%; border:2px solid #15803d; display:flex; align-items:center; justify-content:center; background:#f0fdf4;">
                                <i class="fa-solid fa-graduation-cap" style="font-size:28px; color:#15803d;"></i>
                            </div>
                            <div style="font-size:9px; font-weight:900; margin-top:4px;">SCEAU OFFICIEL</div>
                        </div>

                        <div style="text-align:right; font-size:11px; line-height:1.4;">
                            <div style="font-weight:900; font-size:14px; color:#15803d;">${schoolInfo.name}</div>
                            <div>${schoolInfo.address}</div>
                            <div>Tél : ${schoolInfo.phone} | Email : ${schoolInfo.email}</div>
                            <div style="font-size:10px; font-style:italic; font-weight:700; margin-top:2px;">Devise : "${schoolInfo.motto}"</div>
                        </div>
                    </div>

                    <!-- Main Title Banner -->
                    <div class="main-title-banner" style="background:#0f172a; color:white; text-align:center; padding:8px 12px; font-weight:900; font-size:16px; letter-spacing:1px; margin-bottom:12px; border-radius:2px; display:flex; justify-content:space-between; align-items:center;">
                        <span>BULLETIN DE NOTES — ${schoolInfo.period.toUpperCase()}</span>
                        <span style="font-size:12px; font-weight:600; background:#15803d; padding:3px 10px; border-radius:4px;">ANNÉE SCOLAIRE ${schoolInfo.year}</span>
                    </div>

                    <!-- Student Metadata Box Grid -->
                    <div class="student-metadata-grid" style="display:grid; grid-template-columns: repeat(4, 1fr); gap:8px 12px; background:#f8fafc; border:1px solid #cbd5e1; padding:10px 14px; font-size:11.5px; margin-bottom:12px; border-radius:4px;">
                        <div><strong>ÉLÈVE :</strong> <span style="font-weight:800; color:#15803d;">${studentInfo.firstName} ${studentInfo.lastName.toUpperCase()}</span></div>
                        <div><strong>SEXE :</strong> <span>${studentInfo.gender === 'M' ? 'Masculin' : 'Féminin'}</span></div>
                        <div><strong>MATRICULE :</strong> <code>${studentInfo.matricule}</code></div>
                        <div><strong>CLASSE :</strong> <strong>${schoolInfo.className}</strong> (N° Table : ${studentInfo.tableNumber})</div>
                        <div><strong>NÉ(E) LE :</strong> <span>${studentInfo.birthDate} à ${studentInfo.birthPlace}</span></div>
                        <div><strong>EFFECTIF :</strong> <span>${schoolInfo.classSize} élèves</span></div>
                        <div><strong>PROF. PRINCIPAL :</strong> <span>${schoolInfo.teacher}</span></div>
                        <div><strong>ASSIDUITÉ :</strong> <span>${assiduite.totalAbsences} abs. (${assiduite.justifiedAbsences} justif.)</span></div>
                    </div>

                    <!-- Interactive Subjects Table -->
                    <div class="bulletin-table-wrapper" style="overflow-x:auto; margin-bottom:12px;">
                        <table style="width:100%; border-collapse:collapse; font-size:11.5px; text-align:left; border:1px solid #0f172a;">
                            <thead>
                                <tr style="background:#f1f5f9; text-align:center; font-weight:800;">
                                    <th style="border:1px solid #0f172a; padding:6px; text-align:left;">DISCIPLINES</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:45px;">COEF</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:60px;">DEV. 1</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:60px;">DEV. 2</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:60px;">DEV. 3</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:65px;">COMP.</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:70px;">MOYENNE</th>
                                    <th style="border:1px solid #0f172a; padding:6px; width:65px;">POINTS</th>
                                    <th style="border:1px solid #0f172a; padding:6px; text-align:left;">APPRÉCIATION PROFESSEUR</th>
                                    <th class="no-print" style="border:1px solid #0f172a; padding:6px; width:35px;">ACTION</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${subjects.map((s, idx) => `
                                    <tr style="border-bottom:1px solid #cbd5e1; background:${idx % 2 === 0 ? '#ffffff' : '#f8fafc'};">
                                        <td style="border:1px solid #cbd5e1; padding:5px 7px; font-weight:700;">${s.name}</td>
                                        <td style="border:1px solid #cbd5e1; padding:3px; text-align:center;">
                                            <input type="number" min="1" max="10" value="${s.coef}" data-id="${s.id}" data-field="coef" class="bulletin-input no-print-border" style="width:35px; text-align:center; font-weight:700;">
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:3px; text-align:center;">
                                            <input type="number" step="0.5" min="0" max="20" value="${s.d1 !== null ? s.d1 : ''}" placeholder="-" data-id="${s.id}" data-field="d1" class="bulletin-input no-print-border" style="width:48px; text-align:center;">
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:3px; text-align:center;">
                                            <input type="number" step="0.5" min="0" max="20" value="${s.d2 !== null ? s.d2 : ''}" placeholder="-" data-id="${s.id}" data-field="d2" class="bulletin-input no-print-border" style="width:48px; text-align:center;">
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:3px; text-align:center;">
                                            <input type="number" step="0.5" min="0" max="20" value="${s.d3 !== null ? s.d3 : ''}" placeholder="-" data-id="${s.id}" data-field="d3" class="bulletin-input no-print-border" style="width:48px; text-align:center;">
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:3px; text-align:center;">
                                            <input type="number" step="0.5" min="0" max="20" value="${s.comp !== null ? s.comp : ''}" placeholder="-" data-id="${s.id}" data-field="comp" class="bulletin-input no-print-border" style="width:48px; text-align:center; font-weight:700; color:#15803d;">
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:5px 7px; text-align:center; font-weight:900; font-size:12px; color:${s.subjectAvg >= 10 ? '#15803d' : '#dc2626'};">
                                            ${s.subjectAvg.toFixed(2)}
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:5px 7px; text-align:center; font-weight:800;">
                                            ${s.points.toFixed(2)}
                                        </td>
                                        <td style="border:1px solid #cbd5e1; padding:3px 7px; font-size:10.5px; font-style:italic;">
                                            <input type="text" value="${s.teacherComment}" data-id="${s.id}" data-field="teacherComment" class="bulletin-input no-print-border" style="width:100%;">
                                        </td>
                                        <td class="no-print" style="border:1px solid #cbd5e1; padding:3px; text-align:center;">
                                            <button class="delete-subj-btn" data-id="${s.id}" style="background:none; border:none; color:#dc2626; cursor:pointer;" title="Supprimer matière"><i class="fa-solid fa-trash-can"></i></button>
                                        </td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>

                    <!-- Summary & Class Statistics Grid -->
                    <div class="summary-stats-grid" style="display:grid; grid-template-columns: 1.8fr 1fr; gap:14px; margin-bottom:14px;">
                        
                        <!-- Left: Student Bilan -->
                        <div style="border:1.5px solid #0f172a; border-radius:4px; padding:10px 12px; background:#fafafa;">
                            <div style="font-size:11px; font-weight:900; color:#0f172a; margin-bottom:6px; text-transform:uppercase; border-bottom:1px solid #cbd5e1; padding-bottom:4px;">
                                Bilan des Résultats Individuels
                            </div>
                            <div style="display:grid; grid-template-columns: 1fr 1fr; gap:6px; font-size:11px;">
                                <div>TOTAL POINTS : <strong>${calc.totalPoints}</strong></div>
                                <div>TOTAL COEF : <strong>${calc.totalCoefs}</strong></div>
                                <div>MOYENNE GÉNÉRALE : <strong style="font-size:15px; color:#15803d;">${calc.overallAvg} / 20</strong></div>
                                <div>RANG DU SEMESTRE : <strong style="font-size:13px;">${calc.rank} / ${schoolInfo.classSize} élèves</strong></div>
                                <div>MENTION ACCORDÉE : <strong>${calc.mention}</strong></div>
                                <div>DISCIPLINE : <strong>${assiduite.discipline}</strong></div>
                            </div>
                            <div style="margin-top:8px; padding-top:6px; border-top:1px dashed #cbd5e1; font-size:11px;">
                                <strong>DÉCISION DU CONSEIL DE CLASSE :</strong>
                                <span style="font-weight:900; color:#15803d; margin-left:6px;">${calc.decision}</span>
                            </div>
                            <div style="margin-top:4px; font-size:10.5px; font-style:italic; color:#475569;">
                                Appréciation : "${calc.automaticRemark}"
                            </div>
                        </div>

                        <!-- Right: Class Statistics -->
                        <div style="border:1.5px solid #0f172a; border-radius:4px; padding:10px 12px; background:#f8fafc; font-size:10.5px; line-height:1.5;">
                            <div style="font-weight:900; font-size:11px; color:#15803d; border-bottom:1px solid #cbd5e1; padding-bottom:4px; margin-bottom:6px;">
                                STATISTIQUES DE LA CLASSE
                            </div>
                            <div>• Moyenne Générale Classe : <strong>11.85 / 20</strong></div>
                            <div>• Plus Forte Moyenne : <strong style="color:#16a34a;">17.40 / 20</strong></div>
                            <div>• Plus Faible Moyenne : <strong style="color:#dc2626;">06.20 / 20</strong></div>
                            <div>• Répartition : <strong>18 Garçons | 14 Filles</strong></div>
                            <div>• Taux de Réussite ($\ge 10$) : <strong>78.1%</strong> (25 Admis)</div>
                        </div>
                    </div>

                    <!-- Signatures & Seals Section -->
                    <div class="signatures-grid" style="display:grid; grid-template-columns: repeat(3, 1fr); gap:12px; text-align:center; font-size:10.5px; margin-top:16px; padding-top:12px; border-top:1px solid #cbd5e1;">
                        <div>
                            <div style="font-weight:800;">Le Professeur Principal</div>
                            <div class="signature-spacer" style="height:32px;"></div>
                            <div style="font-size:9.5px; font-style:italic; color:#64748b;">${schoolInfo.teacher}</div>
                        </div>

                        <div>
                            <div style="font-weight:800;">Le Censeur / Proviseur</div>
                            <div class="signature-spacer" style="height:32px;"></div>
                            <div style="font-size:9.5px; font-style:italic; color:#64748b;">Signature & Visa</div>
                        </div>

                        <div>
                            <div style="font-weight:800;">Le Cachet de l'Établissement</div>
                            <div class="official-seal-circle" style="width:60px; height:60px; border:2px dashed #15803d; border-radius:50%; margin:2px auto; display:flex; align-items:center; justify-content:center; color:#15803d; font-size:8.5px; font-weight:900; transform:rotate(-12deg);">
                                SCEAU OFFICIEL
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;

        // Event Handlers for Dynamic Recalculation
        container.querySelectorAll('.bulletin-input').forEach(input => {
            input.addEventListener('input', (e) => {
                const id = parseInt(e.target.dataset.id);
                const field = e.target.dataset.field;
                const val = e.target.value;

                const subj = subjects.find(s => s.id === id);
                if (subj) {
                    if (field === 'teacherComment') {
                        subj.teacherComment = val;
                    } else {
                        const num = val === '' ? null : parseFloat(val);
                        if (num !== null && (num < 0 || num > 20) && field !== 'coef') {
                            e.target.style.borderColor = '#dc2626';
                            return;
                        }
                        e.target.style.borderColor = '#cbd5e1';
                        subj[field] = num;
                    }
                    renderScreen();
                }
            });
        });

        // Delete subject
        container.querySelectorAll('.delete-subj-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const id = parseInt(btn.dataset.id);
                subjects = subjects.filter(s => s.id !== id);
                renderScreen();
            });
        });

        // Add subject
        const addBtn = document.getElementById('add-subject-btn');
        if (addBtn) {
            addBtn.addEventListener('click', () => {
                const newName = prompt("Nom de la nouvelle matière (ex: Philosophie, Informatique, Éduc Civique) :");
                if (newName) {
                    const newId = subjects.length > 0 ? Math.max(...subjects.map(s => s.id)) + 1 : 1;
                    subjects.push({
                        id: newId,
                        name: newName.trim(),
                        coef: 2,
                        d1: 12.0,
                        d2: 13.0,
                        d3: null,
                        comp: 13.5,
                        teacherComment: "Résultats satisfaisants."
                    });
                    renderScreen();
                }
            });
        }

        // Print A4
        const printBtn = document.getElementById('print-a4-btn');
        if (printBtn) {
            printBtn.addEventListener('click', () => {
                document.body.classList.add('is-printing-bulletin');
                window.print();
                setTimeout(() => {
                    document.body.classList.remove('is-printing-bulletin');
                }, 1000);
            });
        }

        // Export Excel / CSV
        const exportExcelBtn = document.getElementById('export-excel-btn');
        if (exportExcelBtn) {
            exportExcelBtn.addEventListener('click', () => {
                let csv = "Matiere,Coefficient,Devoir 1,Devoir 2,Devoir 3,Composition,Moyenne,Points,Appreciation\n";
                subjects.forEach(s => {
                    csv += `"${s.name}",${s.coef},${s.d1 || ''},${s.d2 || ''},${s.d3 || ''},${s.comp || ''},${s.subjectAvg.toFixed(2)},${s.points.toFixed(2)},"${s.teacherComment}"\n`;
                });
                csv += `\nTotal Points,${calc.totalPoints}\n`;
                csv += `Total Coefficients,${calc.totalCoefs}\n`;
                csv += `Moyenne Generale,${calc.overallAvg}\n`;
                csv += `Mention,${calc.mention}\n`;
                csv += `Decision Conseil,${calc.decision}\n`;

                const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Bulletin_Senegal_${studentInfo.firstName}_${studentInfo.lastName}.csv`;
                a.click();
                URL.revokeObjectURL(url);
            });
        }
    }

    renderScreen();
}
