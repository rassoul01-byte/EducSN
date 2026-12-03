export const API_BASE_URL = (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1' || window.location.hostname.startsWith('192.168.'))
    ? `${window.location.protocol}//${window.location.hostname}:8000/api`
    : `${window.location.origin}/api`;

/**
 * Escapes the characters that can open a tag or close a double-quoted attribute.
 * The UI builds most screens with innerHTML templates, so every string coming
 * from the server is passed through this before being rendered.
 * ('&' is intentionally left alone: entities inside text/attributes cannot inject markup.)
 */
export function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function sanitizeDeep(data) {
    if (typeof data === 'string') return data.replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    if (Array.isArray(data)) return data.map(sanitizeDeep);
    if (data && typeof data === 'object') {
        const out = {};
        for (const [k, v] of Object.entries(data)) out[k] = sanitizeDeep(v);
        return out;
    }
    return data;
}

// The access token (1 hour) lives in memory only: never written to the device, so it cannot be
// read back from storage. After a reload the first API call gets a 401 and the session is renewed
// silently through the HttpOnly refresh cookie (see apiFetch). localStorage only keeps a marker
// saying that a session may exist, which grants nothing on its own.
let accessToken = null;
const SESSION_MARKER = 'educsn_session';

/** True when this device may hold a session (marker set at login, removed at logout). */
export function hasSession() {
    try { return !!accessToken || localStorage.getItem(SESSION_MARKER) === '1'; } catch (_) { return !!accessToken; }
}

export function getAuthHeaders() {
    return accessToken ? { 'Authorization': `Bearer ${accessToken}` } : {};
}

/** Stores the tokens returned by login / activation / refresh / password change. */
export function saveTokens(data) {
    if (data?.access_token) {
        accessToken = data.access_token;
        try { localStorage.setItem(SESSION_MARKER, '1'); } catch (_) { /* private mode: this tab only */ }
    }
    // Neither token is kept on the device: the refresh token stays in an HttpOnly cookie
    try {
        localStorage.removeItem('educsn_token');          // left by earlier versions
        localStorage.removeItem('educsn_refresh_token');
    } catch (_) { /* storage unavailable */ }
}

/** Ends the session on the server: its tokens stop working everywhere, even if a copy was taken. */
export async function endSession() {
    try {
        await apiFetch(`${API_BASE_URL}/v1/auth/logout`, { method: 'POST' });
    } catch (_) { /* offline: the tokens are still removed from this device */ }
}

export function clearTokens() {
    accessToken = null;
    try {
        localStorage.removeItem(SESSION_MARKER);
        localStorage.removeItem('educsn_token');
        localStorage.removeItem('educsn_refresh_token');
    } catch (_) { /* storage unavailable */ }
}

/**
 * Error of an API call, with what the screen needs to react:
 *   kind: offline | auth | readonly | forbidden | notfound | conflict | validation | ratelimit | server
 *   message: the server's explanation when it gives one (in French), else a generic one.
 */
export class ApiError extends Error {
    constructor(status, message) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.kind = status === 0 ? 'offline'
            : status === 401 ? 'auth'
            : status === 402 ? 'readonly'
            : status === 403 ? 'forbidden'
            : status === 404 ? 'notfound'
            : status === 409 ? 'conflict'
            : status === 400 || status === 422 ? 'validation'
            : status === 429 ? 'ratelimit'
            : 'server';
    }
}

export const OFFLINE_MESSAGE = "Impossible de joindre EducSN. Vérifiez votre connexion Internet puis réessayez.";

/** Builds the ApiError of a failed response, using the server's "detail" when present. */
export async function errorFromResponse(res, fallback) {
    let message = fallback;
    try {
        const body = await res.clone().json();
        if (typeof body.detail === 'string') message = body.detail;
        else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
    } catch (_) { /* non-JSON body */ }
    if (res.status >= 500) message = fallback || 'Le service a rencontré un problème. Réessayez dans quelques instants.';
    return new ApiError(res.status, message || 'La requête a échoué.');
}

// Endpoints whose 401 means "wrong credentials", not "session expired".
const NO_REFRESH_PATHS = ['/v1/auth/login', '/v1/auth/activate', '/v1/auth/refresh', '/v1/auth/register-school'];
let refreshInFlight = null;

/** Exchanges the refresh token for new tokens (one request even if several calls expire at once).
 *  Resolves to 'ok', 'expired' (sign in again) or 'offline'. */
async function refreshSession() {
    if (!refreshInFlight) {
        refreshInFlight = (async () => {
            try {
                const res = await fetch(`${API_BASE_URL}/v1/auth/refresh`, {
                    method: 'POST',
                    credentials: 'include', // the HttpOnly refresh cookie
                });
                if (!res.ok) return res.status === 401 ? 'expired' : 'offline';
                saveTokens(await res.json());
                return 'ok';
            } catch (_) {
                return 'offline';
            } finally {
                setTimeout(() => { refreshInFlight = null; }, 0);
            }
        })();
    }
    return refreshInFlight;
}

/**
 * After a reload the access token is gone (memory only): get a new one through the refresh
 * cookie before the first screen loads. Returns 'ok', 'expired' (sign in again) or 'offline'.
 */
export async function resumeSession() {
    return accessToken ? 'ok' : refreshSession(); // shared with apiFetch: never two renewals at once
}

/**
 * Single entry point for every API call:
 *  - attaches the Bearer token,
 *  - on 401 renews the session once with the refresh token and replays the call;
 *    if that fails, asks the app to show the login page,
 *  - returns a Response whose .json() yields HTML-escaped data (stored XSS protection).
 */
export async function apiFetch(url, options = {}) {
    const send = async () => {
        try {
            return await fetch(url, { credentials: 'include', ...options, headers: { ...(options.headers || {}), ...getAuthHeaders() } });
        } catch (_) {
            // Network down, server unreachable, DNS...: fetch itself rejects
            throw new ApiError(0, OFFLINE_MESSAGE);
        }
    };
    let res = await send();

    const isAuthCall = NO_REFRESH_PATHS.some(p => url.includes(p));
    if (res.status === 401 && !isAuthCall && hasSession()) {
        if (await refreshSession() === 'ok') {
            res = await send();
        }
        if (res.status === 401) {
            window.dispatchEvent(new CustomEvent('educsn:unauthorized'));
        }
    }

    const rawJson = res.json.bind(res);
    res.json = async () => sanitizeDeep(await rawJson());
    return res;
}

/** timeoutMs: on a weak network, give up instead of waiting for ever (seen as "offline"). */
const withTimeout = (timeoutMs) => (timeoutMs ? { signal: AbortSignal.timeout(timeoutMs) } : {});

async function getJson(path, errorMessage, timeoutMs) {
    const res = await apiFetch(`${API_BASE_URL}${path}`, withTimeout(timeoutMs));
    if (!res.ok) throw await errorFromResponse(res, errorMessage);
    return res.json();
}

async function postJson(path, body, errorMessage, timeoutMs) {
    const res = await apiFetch(`${API_BASE_URL}${path}`, {
        ...withTimeout(timeoutMs),
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body)
    });
    if (!res.ok) throw await errorFromResponse(res, errorMessage);
    return res.json();
}

export const fetchSummary = () => getJson('/summary', 'Failed to fetch summary');
export const fetchClasses = (timeoutMs) => getJson('/classes', 'Failed to fetch classes', timeoutMs);

export function fetchStudents(filters = {}, timeoutMs) {
    const params = new URLSearchParams();
    if (filters.query) params.append('query', filters.query);
    if (filters.class_id) params.append('class_id', filters.class_id);
    return getJson(`/students?${params.toString()}`, 'Failed to fetch students', timeoutMs);
}

/** One page of students, and how many match in total. */
export async function fetchStudentsPage({ query, classId, limit, offset }) {
    const params = new URLSearchParams({ limit, offset });
    if (query) params.append('query', query);
    if (classId) params.append('class_id', classId);
    const res = await apiFetch(`${API_BASE_URL}/students?${params.toString()}`);
    if (!res.ok) throw await errorFromResponse(res, 'Impossible de charger les élèves.');
    return { students: await res.json(), total: parseInt(res.headers.get('X-Total-Count'), 10) || 0 };
}

export const saveSchoolLogo = (logo) => postJson('/school/logo', { logo }, "Le logo n'a pas pu être enregistré.");
export const createDirectorCode = (schoolId) => postJson(`/saas/schools/${encodeURIComponent(schoolId)}/director-code`, undefined, 'Code impossible à générer.');
export const fetchStudentDetail = (id) => getJson(`/students/${encodeURIComponent(id)}`, 'Failed to fetch student details');
export const fetchMyStudents = () => getJson('/me/students', 'Failed to fetch linked students');
export const addGrade = (gradeData) => postJson('/grades', gradeData, "Échec de l'enregistrement de la note");
export const addAttendance = (attendanceData) => postJson('/attendance', attendanceData, "Échec de l'enregistrement de la présence");
export const processPayment = (studentId, paymentData) => postJson(`/payments/${encodeURIComponent(studentId)}/pay`, paymentData, 'Échec de la demande de paiement');
export const fetchDropoutRisk = () => getJson('/risk/students', 'Impossible de charger les élèves à risque.');
export const fetchRiskMethod = () => getJson('/risk/method', 'Impossible de charger le mode de calcul.');
export const triggerAlert = (alertData) => postJson('/risk/alert', alertData, "Échec de l'envoi de l'alerte");
export const fetchNotifications = (phone) => postJson('/notifications/inbox', { phone }, 'Failed to fetch notifications');
export const fetchMyNotifications = () => getJson('/notifications/me', 'Failed to fetch notifications');
export const clearNotifications = (phone) => postJson('/notifications/clear', { phone }, 'Failed to clear notifications');
export const deleteStudent = (id, studentNumber) => postJson(`/students/${encodeURIComponent(id)}/delete`, { student_number: studentNumber }, 'La suppression a échoué.');
export const initiateMobileMoneyPayment = (paymentData) => postJson('/v1/payments/initiate', paymentData, 'Paiement Mobile Money échoué');
export const saveAttendanceSheet = (sheet) => postJson('/attendance/sheet', sheet, "La feuille d'appel n'a pas pu être enregistrée.", 20000);
export const fetchPaymentAccounts = () => getJson('/finance/payment-accounts', 'Impossible de charger les numéros de paiement');
export const savePaymentAccounts = (accounts) => postJson('/finance/payment-accounts', accounts, 'Enregistrement impossible');
export const fetchPendingPayments = () => getJson('/v1/payments/pending', 'Failed to fetch pending payments');
// SMS
export const fetchSmsOverview = () => getJson('/sms/overview', 'Impossible de charger le suivi des SMS');
export const saveSmsSettings = (smsEnabled) => postJson('/sms/settings', { sms_enabled: smsEnabled }, 'Enregistrement impossible');
export const dispatchSms = () => postJson('/sms/dispatch', undefined, "Envoi des SMS impossible");
export const retrySms = (id) => postJson(`/sms/${encodeURIComponent(id)}/retry`, undefined, 'Nouvel envoi impossible');
export const fetchSmsPreference = () => getJson('/me/sms-preference', 'Impossible de charger la préférence');
export const saveSmsPreference = (optOut) => postJson('/me/sms-preference', { sms_opt_out: optOut }, 'Enregistrement impossible');
export const syncPayment = (reference) => postJson(`/v1/payments/${encodeURIComponent(reference)}/sync`, undefined, 'Vérification du paiement impossible');
export const reconcilePayments = () => postJson('/v1/payments/reconcile', undefined, 'Vérification auprès de l\'opérateur impossible');
export const confirmPayment = (reference, approved) => postJson(`/v1/payments/${encodeURIComponent(reference)}/confirm`, { approved }, 'Échec de la confirmation');
export const sendWhatsAppNotification = (payload) => postJson('/v1/whatsapp/send-notification', payload, 'Envoi WhatsApp échoué');

// Accounts (director "Équipe & Comptes" screen, activation, password)
export const fetchTeam = () => getJson('/team', "Impossible de charger l'équipe");
export const createStaffAccount = (payload) => postJson('/team/staff', payload, 'Création du compte impossible');
export const createParentAccount = (studentId, payload = {}) => postJson(`/team/students/${encodeURIComponent(studentId)}/parent-account`, payload, 'Création du compte parent impossible');
export const createStudentAccount = (studentId, payload = {}) => postJson(`/team/students/${encodeURIComponent(studentId)}/student-account`, payload, 'Création du compte élève impossible');
export const regenerateActivationCode = (userId) => postJson(`/team/users/${encodeURIComponent(userId)}/activation-code`, undefined, 'Génération du code impossible');
export const setAccountStatus = (userId, active) => postJson(`/team/users/${encodeURIComponent(userId)}/status`, { active }, 'Modification impossible');
export const activateAccount = (payload) => postJson('/v1/auth/activate', payload, 'Activation impossible');
export const changePassword = (payload) => postJson('/v1/auth/change-password', payload, 'Changement de mot de passe impossible');

// Periods accepted by the API (backend services/grading.py)
export const TERMS = ['Trimestre 1', 'Trimestre 2', 'Trimestre 3', 'Semestre 1', 'Semestre 2'];

// Report cards (bulletins)
export const fetchSchoolSettings = () => getJson('/school/settings', "Impossible de charger les informations de l'établissement");
export const saveSchoolSettings = (payload) => postJson('/school/settings', payload, 'Enregistrement impossible');
export const fetchClassReportCards = (classId, term) => getJson(`/classes/${encodeURIComponent(classId)}/report-cards?term=${encodeURIComponent(term)}`, 'Impossible de charger les bulletins');
export const publishReportCards = (classId, term) => postJson(`/classes/${encodeURIComponent(classId)}/report-cards/publish`, { term }, 'Publication impossible');
export const fetchStudentReportCards = (studentId) => getJson(`/students/${encodeURIComponent(studentId)}/report-cards`, 'Impossible de charger les bulletins');

/**
 * Opens a PDF served by the API (the Bearer token cannot be sent by a plain link):
 * downloads it with apiFetch then opens it in a new tab, or saves it if pop-ups are blocked.
 */
export async function openPdf(path, filename = 'bulletin.pdf') {
    const tab = window.open('', '_blank');  // opened synchronously to avoid the pop-up blocker
    let res;
    try {
        res = await apiFetch(`${API_BASE_URL}${path}`);
        if (!res.ok) throw await errorFromResponse(res, 'Document introuvable ou accès refusé.');
    } catch (err) {
        tab?.close(); // do not leave an empty tab behind
        throw err;
    }
    const url = URL.createObjectURL(await res.blob());
    if (tab) {
        tab.location.href = url;
    } else {
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        a.click();
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// Finances (fee plans, accounts, cash, exports)
export const fetchFeePlans = () => getJson('/fees/plans', 'Impossible de charger les grilles de frais');
export const saveFeePlan = (payload) => postJson('/fees/plans', payload, 'Enregistrement de la grille impossible');
export const resetFeePlan = (classId) => postJson(`/fees/plans/${encodeURIComponent(classId)}/reset`, undefined, 'Réinitialisation impossible');
export const fetchStudentAccount = (studentId) => getJson(`/students/${encodeURIComponent(studentId)}/account`, 'Impossible de charger le compte');
export const payCash = (payload) => postJson('/payments/cash', payload, "Échec de l'encaissement");

/** Downloads a file served by the API (CSV exports) with the Bearer token. */
export async function downloadFile(path, filename) {
    const res = await apiFetch(`${API_BASE_URL}${path}`);
    if (!res.ok) throw await errorFromResponse(res, 'Téléchargement impossible.');
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
}

// --------------------------------------------------------------------------- //
// Pedagogy: teaching assignments, timetable, homework
// --------------------------------------------------------------------------- //
export const WEEK_DAYS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi'];

export const fetchAssignments = () => getJson('/pedagogy/assignments', 'Impossible de charger les affectations.');
export const createAssignment = (body) => postJson('/pedagogy/assignments', body, "Impossible d'enregistrer l'affectation.");
export const deleteAssignment = (id) => postJson(`/pedagogy/assignments/${id}/delete`, undefined, "Impossible de retirer l'affectation.");

export const fetchTimetable = (classId) => getJson(`/timetable/${classId}`, "Impossible de charger l'emploi du temps.");
export const fetchMyTimetable = () => getJson('/timetable/teacher/me', "Impossible de charger votre emploi du temps.");
export const addTimetableSlot = (classId, body) => postJson(`/timetable/${classId}/slots`, body, "Impossible d'ajouter le créneau.");
export const deleteTimetableSlot = (id) => postJson(`/timetable/slots/${id}/delete`, undefined, 'Impossible de supprimer le créneau.');

export const fetchHomework = (classId) => getJson(`/homework/${classId}`, 'Impossible de charger les devoirs.');
export const addHomework = (body) => postJson('/homework', body, "Impossible d'enregistrer le devoir.");
export const deleteHomework = (id) => postJson(`/homework/${id}/delete`, undefined, 'Impossible de supprimer le devoir.');

export function formatDateFr(iso) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso || '';
    const d = new Date(`${iso}T12:00:00`);
    return d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
}

// --------------------------------------------------------------------------- //
// SaaS plans and subscription
// --------------------------------------------------------------------------- //
export const fetchPlans = () => getJson('/plans', 'Impossible de charger les forfaits.');
export const fetchSubscription = () => getJson('/subscription', "Impossible de charger l'abonnement.");
export const subscriptionCheckout = (body) => postJson('/subscription/checkout', body, 'Demande de paiement impossible.');
export const fetchSaasInvoices = (status) => getJson(`/saas/invoices${status ? `?status=${encodeURIComponent(status)}` : ''}`, 'Impossible de charger les paiements.');
export const decideSaasInvoice = (id, approved) => postJson(`/saas/invoices/${id}/confirm`, { approved }, 'Traitement du paiement impossible.');
export const deleteSaasSchool = (id, confirmName) => postJson(`/saas/schools/${encodeURIComponent(id)}/delete`, { confirm_name: confirmName }, "Suppression de l'établissement impossible.");
export const updateSchoolStatus = (id, body) => postJson(`/saas/schools/${encodeURIComponent(id)}/update-status`, body, 'Mise à jour impossible.');
