export const API_BASE_URL = (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1' || window.location.hostname.startsWith('192.168.'))
    ? `${window.location.protocol}//${window.location.hostname}:8000/api`
    : `${window.location.origin}/api`;

export function getAuthHeaders() {
    const isDemo = localStorage.getItem('educsn_is_demo') !== 'false'; // Default to demo School 1
    const headers = {};
    const token = localStorage.getItem('educsn_token');
    
    if (token && !isDemo) {
        headers['Authorization'] = `Bearer ${token}`;
    } else {
        headers['X-School-ID'] = '1';
    }
    return headers;
}

export async function fetchSummary() {
    const res = await fetch(`${API_BASE_URL}/summary`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch summary');
    return res.json();
}

export async function fetchClasses() {
    const res = await fetch(`${API_BASE_URL}/classes`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch classes');
    return res.json();
}

export async function fetchStudents(filters = {}) {
    const params = new URLSearchParams();
    if (filters.query) params.append('query', filters.query);
    if (filters.class_id) params.append('class_id', filters.class_id);

    const res = await fetch(`${API_BASE_URL}/students?${params.toString()}`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch students');
    return res.json();
}

export async function fetchStudentDetail(id) {
    const res = await fetch(`${API_BASE_URL}/students/${id}`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch student details');
    return res.json();
}

export async function addGrade(gradeData) {
    const res = await fetch(`${API_BASE_URL}/grades`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(gradeData)
    });
    if (!res.ok) throw new Error('Failed to save grade');
    return res.json();
}

export async function addAttendance(attendanceData) {
    const res = await fetch(`${API_BASE_URL}/attendance`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(attendanceData)
    });
    if (!res.ok) throw new Error('Failed to save attendance');
    return res.json();
}

export async function processPayment(studentId, paymentData) {
    const res = await fetch(`${API_BASE_URL}/payments/${studentId}/pay`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(paymentData)
    });
    if (!res.ok) throw new Error('Failed to process payment');
    return res.json();
}

export async function fetchDropoutRisk() {
    const res = await fetch(`${API_BASE_URL}/ai/dropout-risk`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch dropout risk');
    return res.json();
}

export async function triggerAlert(alertData) {
    const res = await fetch(`${API_BASE_URL}/ai/trigger-alert`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(alertData)
    });
    if (!res.ok) throw new Error('Failed to send urgent alert');
    return res.json();
}

export async function fetchNotifications(phone) {
    const res = await fetch(`${API_BASE_URL}/notifications/${phone}`);
    if (!res.ok) throw new Error('Failed to fetch notifications');
    return res.json();
}

export async function clearNotifications(phone) {
    const res = await fetch(`${API_BASE_URL}/notifications/${phone}/clear`, {
        method: 'POST'
    });
    if (!res.ok) throw new Error('Failed to clear notifications');
    return res.json();
}

export async function triggerSync() {
    const res = await fetch(`${API_BASE_URL}/sync`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to reset database');
    return res.json();
}

export async function initiateMobileMoneyPayment(paymentData) {
    const res = await fetch(`${API_BASE_URL}/v1/payments/initiate`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            ...getAuthHeaders()
        },
        body: JSON.stringify(paymentData)
    });
    if (!res.ok) {
        const errorData = await res.json();
        throw new Error(errorData.detail || 'Paiement Mobile Money échoué');
    }
    return res.json();
}

export async function sendWhatsAppNotification(payload) {
    const res = await fetch(`${API_BASE_URL}/v1/whatsapp/send-notification`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            ...getAuthHeaders()
        },
        body: JSON.stringify(payload)
    });
    if (!res.ok) {
        const errorData = await res.json();
        throw new Error(errorData.detail || 'Envoi WhatsApp échoué');
    }
    return res.json();
}
