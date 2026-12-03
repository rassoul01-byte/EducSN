// The life of a school, screen by screen, as its users live it. The steps depend on each other
// (the parent reads the absence the teacher recorded), so they run in order on one school.
import { readFile } from 'node:fs/promises';
import { test as base, expect } from '@playwright/test';

const API = 'http://localhost:8000/api';
const PASSWORD = 'MotDePasse-E2e-1';
const run = String(Date.now()).slice(-6); // the tests can run again on the same database
const phone = (suffix) => `77${run}${suffix}`;

const school = {
    director: `directeur.${run}@test.sn`,
    teacher: `prof.${run}@test.sn`,
    accountant: `compta.${run}@test.sn`,
    parentAwa: phone('1'),
    parentIbou: phone('2'),
    momoNumber: phone('9'),
    codes: {},
    ids: {},
    receipt: null,
};

// A JavaScript crash fails the step even when the screen still looks fine
const test = base.extend({
    page: async ({ page }, use) => {
        const crashes = [];
        page.on('pageerror', (err) => crashes.push(err.message));
        await use(page);
        expect(crashes, 'erreurs JavaScript dans la page').toEqual([]);
    },
});

test.describe.configure({ mode: 'serial' });

async function login(page, identifier, password = PASSWORD) {
    await page.goto('/#/connexion');
    await page.locator('#login-email').fill(identifier);
    await page.locator('#login-password').fill(password);
    await page.locator('#login-submit-btn').click();
    await expect(page.locator('#header-logout-btn')).toBeVisible();
}

async function activate(page, identifier, code) {
    await page.goto('/#/activation');
    await page.locator('#activate-identifier').fill(identifier);
    await page.locator('#activate-code').fill(code);
    await page.locator('#activate-password').fill(PASSWORD);
    await page.locator('#activate-password2').fill(PASSWORD);
    await page.locator('#activate-submit-btn').click();
    await expect(page.locator('#header-logout-btn')).toBeVisible();
}

/** Same request as the page, with its session: for what a screen does not show directly. */
function callApi(page, path, { method = 'GET', body } = {}) {
    return page.evaluate(async ({ url, method, body }) => {
        // The page's own API client: the access token lives in its memory only
        const { apiFetch } = await import('/api.js');
        const res = await apiFetch(url, {
            method,
            headers: { 'Content-Type': 'application/json' },
            body: body ? JSON.stringify(body) : undefined,
        });
        const text = await res.text();
        let json = null;
        try { json = JSON.parse(text); } catch { /* CSV */ }
        return { status: res.status, json, text };
    }, { url: `${API}${path}`, method, body });
}

const toast = (page, text) => expect(page.locator('.toast-alert', { hasText: text }).first()).toBeVisible();

async function createStaff(page, name, role, email) {
    await page.locator('#staff-name').fill(name);
    await page.locator('#staff-role').selectOption(role);
    await page.locator('#staff-email').fill(email);
    await page.locator('#team-staff-form button[type=submit]').click();
    const code = await page.locator('#team-code').innerText();
    await page.locator('#team-close-btn').click();
    return code.trim();
}

test('l\'accueil ne présente plus de démo et mène à la politique de confidentialité', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toContainText('EDUCSN');
    await expect(page.getByText(/démo|hackathon|pitch/i)).toHaveCount(0);
    await page.locator('.landing-footer-link').click();
    await expect(page.getByRole('heading', { name: 'Politique de confidentialité' })).toBeVisible();
    await expect(page.getByText('Projet en cours de validation juridique')).toBeVisible();
});

test('un directeur inscrit son école, sous réserve d\'accepter la politique', async ({ page }) => {
    await page.goto('/#/inscription');
    await page.locator('#reg-school-name').fill(`Ecole E2E ${run}`);
    await page.locator('#reg-school-phone').fill(phone('0'));
    await page.locator('#reg-school-address').fill('Dakar');
    await page.locator('#wizard-next-btn').click();
    await page.locator('#reg-director-name').fill('Directrice Test');
    await page.locator('#reg-director-email').fill(school.director);
    await page.locator('#reg-director-pwd').fill(PASSWORD);
    await page.locator('#reg-director-phone').fill(phone('3'));
    await page.locator('#wizard-next-btn').click();

    await page.locator('#wizard-submit-btn').click();
    await toast(page, 'accepter la politique');
    await expect(page.locator('#header-logout-btn')).toBeHidden();

    await page.locator('#reg-privacy').check();
    await page.locator('#wizard-submit-btn').click();
    await expect(page.getByRole('heading', { name: 'Tableau de Bord Directeur' })).toBeVisible();
});

test('le directeur importe ses élèves et crée les accès', async ({ page }) => {
    await login(page, school.director);
    await page.locator('#director-import-students-btn').click();
    await page.locator('#csv-paste-textarea').fill(
        `Prenom,Nom,Classe,Sexe,DateNaissance,NomParent,TelephoneParent\n`
        + `Awa,Ndiaye,5ème A,F,2012-02-15,Fatou Ndiaye,${school.parentAwa}\n`
        + `Ibou,Fall,5ème A,M,2012-05-20,Modou Fall,${school.parentIbou}`);
    await expect(page.locator('#preview-count')).toHaveText('2');
    await page.locator('#execute-import-btn').click();
    await toast(page, '2 élèves importés');

    await page.goto('/#/equipe');
    school.codes.teacher = await createStaff(page, 'Professeur Test', 'teacher', school.teacher);
    school.codes.accountant = await createStaff(page, 'Comptable Test', 'accountant', school.accountant);

    for (const [name, key] of [['Awa', 'parentAwa'], ['Ibou', 'parentIbou']]) {
        await page.locator('#team-family-rows tr', { hasText: name }).locator('.team-create-parent').click();
        school.codes[key] = (await page.locator('#team-code').innerText()).trim();
        await page.locator('#team-close-btn').click();
        await expect(page.locator('#team-code')).toHaveCount(0);
    }

    // The direction assigns the class and subject (a screen of its own, tested by the API suite)
    const team = (await callApi(page, '/team')).json;
    const teacher = team.staff.find(u => u.role === 'teacher');
    const classes = (await callApi(page, '/classes')).json;
    const classId = classes.find(c => c.name === '5ème A').id;
    const assigned = await callApi(page, '/pedagogy/assignments', { method: 'POST', body: { teacher_user_id: teacher.id, class_id: classId, subject: 'Mathématiques' } });
    expect(assigned.status).toBe(200);

    const students = (await callApi(page, '/students')).json;
    school.ids = Object.fromEntries(students.map(s => [s.name.split(' ')[0], s.id]));
    school.ids.matriculeAwa = students.find(s => s.name.startsWith('Awa')).student_number;

    await page.goto('/#/caisse');
    await page.locator('#account-wave').fill(school.momoNumber);
    await page.locator('#payment-accounts-form button[type=submit]').click();
    await toast(page, 'Numéros de paiement enregistrés');
});

test('la liste des élèves se cherche et se filtre sur le serveur', async ({ page }) => {
    await login(page, school.director);
    await page.goto('/#/eleves');
    await expect(page.locator('#students-table-body tr')).toHaveCount(2);
    await expect(page.locator('#students-pager')).toContainText('2 élève(s)');

    const searched = page.waitForResponse(r => r.url().includes('query=awa'));
    await page.locator('#students-search').fill('awa');
    await searched;
    await expect(page.locator('#students-table-body tr')).toHaveCount(1);
    await expect(page.locator('#students-table-body')).toContainText('Awa Ndiaye');

    await page.locator('#students-search').fill('');
    await expect(page.locator('#students-table-body tr')).toHaveCount(2);
    await page.locator('#class-filter-dropdown').selectOption({ label: '3ème A' });
    await expect(page.locator('#students-table-body')).toContainText('Aucun élève');
});

test('une réponse lente n\'écrase pas l\'écran affiché ensuite', async ({ page }) => {
    await login(page, school.director);
    await page.goto('/#/eleves');
    await expect(page.getByRole('heading', { name: 'Classes & Élèves' })).toBeVisible();

    let release;
    const held = new Promise((resolve) => { release = resolve; });
    await page.route('**/api/summary', async (route) => { await held; await route.continue(); });

    await page.goto('/#/tableau-de-bord');      // waits for its figures, connection slow
    await page.goto('/#/equipe');               // the user does not wait
    await expect(page.locator('#staff-name')).toBeVisible();
    await page.locator('#staff-name').fill('Saisie en cours');

    const answered = page.waitForResponse('**/api/summary');
    release();
    await answered;
    await page.waitForTimeout(500);
    await expect(page.locator('#staff-name')).toHaveValue('Saisie en cours');
    await expect(page.getByRole('heading', { name: 'Équipe & Comptes' })).toBeVisible();
    await page.unroute('**/api/summary');
});

test('l\'enseignant active son compte, fait l\'appel et saisit les notes', async ({ page }) => {
    await activate(page, school.teacher, school.codes.teacher);
    await page.goto('/#/classe');
    await expect(page.locator('.summary-card')).toHaveCount(1); // only the class assigned to them

    const card = page.locator('.summary-card', { hasText: '5ème A' });
    await expect(card).toContainText('2 élève(s)');
    await card.locator('[data-go="teacher-attendance"]').click();

    const awa = page.locator(`#attendance-row-${school.ids.Awa}`);
    await awa.locator('.attendance-btn.absent').click();
    await page.locator(`#reason-input-${school.ids.Awa}`).fill('Maladie');
    await page.locator('#save-attendance-btn').click();
    await toast(page, "Feuille d'appel enregistrée");

    await page.goto('/#/notes');
    await expect(page.locator('#grade-subject')).toHaveValue('Mathématiques');
    await page.locator(`#grade-input-${school.ids.Awa}`).fill('14');
    await page.locator(`#grade-input-${school.ids.Ibou}`).fill('9.5');
    await page.locator('#save-grades-btn').click();
    await toast(page, '2 note(s) enregistrée(s)');

    // Nothing beyond their role, by URL or by API
    await page.goto('/#/caisse');
    await expect(page.getByRole('heading', { name: /Caisse/ })).toHaveCount(0);
    expect((await callApi(page, '/finance/payment-accounts')).status).toBe(403);
});

test('sans réseau, l\'application rouvre et l\'appel attend le retour du réseau', async ({ page, context }) => {
    await login(page, school.teacher);
    await page.goto('/#/classe');
    await expect(page.locator('.summary-card')).toHaveCount(1);
    // The service worker has the files, and the phone has the class lists
    await page.evaluate(() => navigator.serviceWorker.ready);
    await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
    await expect.poll(() => page.evaluate(() => {
        const roster = JSON.parse(localStorage.getItem('educsn_teacher_roster') || 'null');
        return Object.values(roster?.students || {}).flat().length;
    })).toBe(2);

    await context.setOffline(true);
    await page.reload();                       // closed and reopened without any network
    await page.goto('/#/appel');
    await expect(page.getByText("Hors connexion : l'appel sera gardé sur ce téléphone")).toBeVisible();

    for (const id of [school.ids.Awa, school.ids.Ibou]) {
        await page.locator(`#attendance-row-${id} .attendance-btn.absent`).click();
    }
    await page.locator(`#reason-input-${school.ids.Awa}`).fill('Maladie');
    await page.locator('#save-attendance-btn').click();
    await toast(page, "l'appel est gardé sur ce téléphone");
    await expect(page.locator('#attendance-queue-banner')).toContainText('1 appel(s) gardé(s)');

    await page.reload();                       // the sheet survives another restart
    await expect(page.locator('#attendance-queue-banner')).toContainText('1 appel(s) gardé(s)');
    await expect(page.locator(`#attendance-row-${school.ids.Ibou} .attendance-btn.absent`)).toHaveClass(/active/);
    await expect(page.locator(`#reason-input-${school.ids.Awa}`)).toHaveValue('Maladie');

    await context.setOffline(false);           // sent on its own: nothing to click
    await toast(page, "1 appel(s) envoyé(s)");
    await expect(page.locator('#attendance-queue-banner')).toBeEmpty();
    expect(await page.evaluate(() => localStorage.getItem('educsn_attendance_queue'))).toBeNull();
});

test('la direction publie les bulletins après confirmation', async ({ page }) => {
    await login(page, school.director);
    await page.goto('/#/bulletins');
    await page.locator('#bul-class').selectOption({ label: '5ème A' });
    await expect(page.locator('#bul-table tr', { hasText: 'Awa' })).toContainText('14.00 / 20');

    await page.locator('#bul-publish-btn').click();
    const dialog = page.getByRole('alertdialog');
    await expect(dialog).toContainText('Publier les bulletins');
    await expect(page.locator('[data-dialog-close]')).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await expect(page.locator('#bul-table tr', { hasText: 'Awa' })).toContainText('Non publié');

    await page.locator('#bul-publish-btn').click();
    await page.locator('[data-dialog-confirm]').click();
    await expect(page.locator('#bul-table tr', { hasText: 'Awa' })).toContainText('Version 1');
});

test('le parent suit son enfant et ne reçoit qu\'une alerte malgré l\'envoi hors ligne', async ({ page }) => {
    await activate(page, school.parentAwa, school.codes.parentAwa);
    await expect(page.getByRole('heading', { name: /Suivi de l'Enfant : Awa Ndiaye/ })).toBeVisible();
    await expect(page.getByText('Ibou')).toHaveCount(0);
    await expect(page.locator('.parent-bulletin-pdf').first()).toBeVisible();

    const requests = [];
    page.on('request', (r) => requests.push(r.url()));
    await page.goto('/#/messages');
    const alerts = page.locator('.sms-text', { hasText: 'signalé absent' });
    await expect(alerts).toHaveCount(1);
    expect(requests.filter(u => u.includes(school.parentAwa)), 'pas de téléphone dans les URL').toEqual([]);

    // Their own child only
    expect((await callApi(page, `/students/${school.ids.Ibou}`)).status).toBeGreaterThanOrEqual(403);
});

test('le parent paie sur le numéro de l\'école, déclare l\'ID du SMS et ne peut pas créer de doublon', async ({ page }) => {
    await login(page, school.parentAwa);
    await page.goto('/#/scolarite');
    // The school's own number, in large type, with the steps
    await expect(page.locator('.direct-pay__number')).toHaveText(school.momoNumber);
    await page.locator('#pay-amount').fill('30000');
    await expect(page.locator('#pay-instructions')).toContainText('30 000 FCFA');

    // Without the transaction ID of the SMS, nothing is sent
    await page.locator('#pay-submit-btn').click();
    await expect(page.locator('#pay-done-stage')).toBeHidden();

    await page.locator('#pay-operator-ref').fill('MP231203.1010.E2E001');
    await page.locator('#pay-submit-btn').click();
    const done = page.locator('#pay-done-text');
    await expect(done).toContainText('MP231203.1010.E2E001');

    // Back on the screen: the declaration is listed, and declaring the same SMS again changes nothing
    await page.goto('/#/suivi');
    await page.locator('#open-pay-modal-btn').click();
    await expect(page.getByText('ID de transaction : MP231203.1010.E2E001')).toBeVisible();
    await page.locator('#pay-amount').fill('30000');
    await page.locator('#pay-operator-ref').fill('mp231203.1010.e2e001');
    await page.locator('#pay-submit-btn').click();
    await expect(done).toContainText('MP231203.1010.E2E001');
    const pending = await callApi(page, `/students/${school.ids.Awa}/account`);
    expect(pending.json.transactions.filter(t => t.status === 'En attente')).toHaveLength(1);
});

test('le comptable confirme la réception et le parent obtient son reçu', async ({ page, browser }) => {
    await activate(page, school.accountant, school.codes.accountant);
    await page.goto('/#/caisse');
    await expect(page.locator('#payment-accounts-form')).toHaveCount(0); // the receiving numbers are for the director

    // The accountant sees the payer's transaction ID, to compare with the school's SMS
    await expect(page.getByText('MP231203.1010.E2E001')).toBeVisible();
    await page.locator('.confirm-payment-btn[data-approved="true"]').click();
    await expect(page.getByRole('alertdialog')).toContainText('Avez-vous reçu ces fonds');
    await page.locator('[data-dialog-confirm]').click();
    await expect(page.getByText('Aucune demande en attente.')).toBeVisible();

    const familyContext = await browser.newContext({ baseURL: 'http://localhost:3000' });
    const family = await familyContext.newPage();
    await login(family, school.parentAwa);
    await family.goto('/#/scolarite');
    const receipt = family.locator('.receipt-pdf-btn').first();
    await expect(receipt).toContainText('30');
    school.receipt = await receipt.getAttribute('data-receipt');
    expect(school.receipt).toMatch(/^REC-/);
    await familyContext.close();
});

test('le parent télécharge les données de son enfant', async ({ page }) => {
    await login(page, school.parentAwa);
    await page.goto('/#/suivi');
    const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#child-export-btn').click()]);
    const data = JSON.parse(await readFile(await download.path(), 'utf8'));
    expect(data.student.first_name).toBe('Awa');
    expect(data.student.grades[0].score).toBe(14);
    expect(JSON.stringify(data)).not.toContain('password');
    expect(JSON.stringify(data)).not.toContain('Ibou');
});

test('la suppression d\'un élève exige son matricule, efface son identité et garde la comptabilité', async ({ page, browser }) => {
    await login(page, school.director);
    const before = (await callApi(page, '/summary')).json.total_collected;
    expect(before).toBe(30000);

    await page.goto(`/#/eleves/${school.ids.Awa}`);
    const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#student-export-btn').click()]);
    expect(download.suggestedFilename()).toBe(`eleve_${school.ids.Awa}.json`);

    await page.locator('#student-delete-btn').click();
    const confirmBtn = page.locator('[data-dialog-confirm]');
    await expect(confirmBtn).toBeDisabled();
    await page.locator('#confirm-dialog-input').fill('MAUVAIS-MATRICULE');
    await expect(confirmBtn).toBeDisabled();
    await page.locator('#confirm-dialog-input').fill(school.ids.matriculeAwa);
    await expect(confirmBtn).toBeEnabled();
    await confirmBtn.click();
    await toast(page, "Dossier de l'élève supprimé");

    await expect(page.getByRole('heading', { name: 'Classes & Élèves' })).toBeVisible();
    await expect(page.getByText('Awa Ndiaye')).toHaveCount(0);
    expect((await callApi(page, `/students/${school.ids.Awa}`)).status).toBe(404);
    expect((await callApi(page, '/summary')).json.total_collected).toBe(before);

    const journal = await callApi(page, '/finance/export/transactions.csv');
    expect(journal.text).toContain(school.receipt);
    expect(journal.text).toContain('Élève supprimé');
    expect(journal.text).not.toContain('Ndiaye');
    const exported = await callApi(page, '/school/export');
    expect(exported.text).not.toContain('Awa');
    expect(exported.text).toContain('Ibou');

    // The parent's account went with their only child
    const familyContext = await browser.newContext({ baseURL: 'http://localhost:3000' });
    const family = await familyContext.newPage();
    await family.goto('/#/connexion');
    await family.locator('#login-email').fill(school.parentAwa);
    await family.locator('#login-password').fill(PASSWORD);
    await family.locator('#login-submit-btn').click();
    await expect(family.locator('.toast-alert', { hasText: 'incorrect' })).toBeVisible();
    await familyContext.close();
});

test('la session se renouvelle par un cookie que la page ne peut pas lire, et la déconnexion la coupe', async ({ page, context }) => {
    await login(page, school.director);
    // The long-lived token is nowhere the page's scripts can reach
    expect(await page.evaluate(() => localStorage.getItem('educsn_refresh_token'))).toBeNull();
    expect(await page.evaluate(() => document.cookie)).not.toContain('educsn_refresh');
    const cookie = (await context.cookies()).find(c => c.name === 'educsn_refresh');
    expect(cookie?.httpOnly).toBe(true);
    expect(cookie?.sameSite).toBe('Strict');

    // Neither token is written on the device: a reload loses the access token (kept in memory
    // only) and the session renews itself through the cookie, silently
    expect(await page.evaluate(() => Object.keys(localStorage).filter(k => /token/i.test(k)))).toEqual([]);
    await page.reload();
    await page.goto('/#/eleves');
    await expect(page.getByRole('heading', { name: 'Classes & Élèves' })).toBeVisible();

    // Logout ends the session on the server: the cookie no longer renews anything
    await page.locator('#header-logout-btn').click();
    await expect(page.locator('#login-email')).toBeVisible();
    const renewed = await page.evaluate(async () => (await fetch('http://localhost:8000/api/v1/auth/refresh',
        { method: 'POST', credentials: 'include' })).status);
    expect(renewed).toBe(401);
});

test('le mode sombre reste choisi et la barre mobile suit le rôle', async ({ page }) => {
    await login(page, school.teacher);
    await page.locator('#theme-toggle-btn').click();
    await expect(page.locator('body')).toHaveClass(/dark-theme/);
    await page.reload();
    await expect(page.locator('body')).toHaveClass(/dark-theme/);
    await expect(page.locator('#theme-toggle-btn')).toHaveAttribute('aria-label', 'Passer en mode clair');

    await page.setViewportSize({ width: 375, height: 812 });
    await expect(page.locator('.mobile-nav-item', { hasText: 'Mes classes' })).toBeVisible();
    await expect(page.locator('.mobile-nav-item', { hasText: 'Caisse' })).toHaveCount(0);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
});
