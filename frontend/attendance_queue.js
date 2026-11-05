// Attendance taken without network: the sheet is kept on the phone and sent when the network
// is back. Every sheet goes through this queue, online or not, so a save is never lost.
//
// Also keeps the teacher's class lists (names and matricules only), so that the attendance
// screen opens without network. Nothing else is stored; the API itself is never cached (sw.js).
// Everything is removed at logout (see app.js). No DOM here: tested by tools/test-attendance-queue.js.

const QUEUE_KEY = 'educsn_attendance_queue';
const ROSTER_KEY = 'educsn_teacher_roster';

// Worth retrying later: the server did not refuse the content of the sheet
const RETRY_LATER = new Set(['offline', 'server', 'auth', 'ratelimit']);

/** Today in the phone's own calendar (toISOString would give the UTC day). */
export function localDate(now = new Date()) {
    const pad = (n) => String(n).padStart(2, '0');
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function createAttendanceStore(storage) {
    const read = (key, fallback) => {
        try { return JSON.parse(storage.getItem(key)) ?? fallback; } catch (_) { return fallback; }
    };
    const readSheets = () => read(QUEUE_KEY, []);
    const writeSheets = (sheets) => {
        if (sheets.length) storage.setItem(QUEUE_KEY, JSON.stringify(sheets));
        else storage.removeItem(QUEUE_KEY);
    };
    let running = Promise.resolve(); // flushes run one after the other

    async function runFlush(userId, send, retryRejected) {
        const result = { sent: 0, rejected: [], remaining: 0 };
        for (const sheet of readSheets().filter(s => s.userId === userId && (retryRejected || !s.error))) {
            try {
                await send({ date: sheet.date, entries: sheet.entries });
                writeSheets(readSheets().filter(s => s.id !== sheet.id));
                result.sent += 1;
            } catch (err) {
                if (RETRY_LATER.has(err?.kind) || !err?.kind) break; // network still bad: keep the order, stop here
                sheet.error = err.message;
                writeSheets(readSheets().map(s => (s.id === sheet.id ? { ...s, error: err.message } : s)));
                result.rejected.push(sheet);
            }
        }
        result.remaining = readSheets().filter(s => s.userId === userId && !s.error).length;
        return result;
    }

    return {
        pending: (userId) => readSheets().filter(s => s.userId === userId),

        sheetFor: (userId, classId, date) =>
            readSheets().find(s => s.userId === userId && s.classId === classId && s.date === date) || null,

        /** Keeps a sheet; a new save of the same class and day replaces the previous one. */
        save(userId, { classId, className, date, entries }) {
            const sheet = { id: `${classId}-${date}-${Date.now()}`, userId, classId, className, date, entries };
            writeSheets([...readSheets().filter(s => !(s.userId === userId && s.classId === classId && s.date === date)), sheet]);
            return sheet;
        },

        remove: (id) => writeSheets(readSheets().filter(s => s.id !== id)),

        /**
         * Sends the waiting sheets with send({date, entries}). A sheet refused by the server stays,
         * with its error, until the user retries or removes it: it is not retried on its own.
         */
        flush(userId, send, { retryRejected = false } = {}) {
            running = running.then(() => runFlush(userId, send, retryRejected), () => runFlush(userId, send, retryRejected));
            return running;
        },

        // ---- Class lists available without network ------------------------------------------
        rememberClasses(userId, classes) {
            const previous = read(ROSTER_KEY, null);
            const students = previous?.userId === userId ? previous.students : {};
            const kept = Object.fromEntries(Object.entries(students).filter(([id]) => classes.some(c => String(c.id) === id)));
            storage.setItem(ROSTER_KEY, JSON.stringify({ userId, classes, students: kept }));
        },

        rememberStudents(userId, classId, students) {
            const roster = read(ROSTER_KEY, null);
            if (roster?.userId !== userId) return;
            roster.students[classId] = students.map(s => ({ id: s.id, name: s.name, student_number: s.student_number }));
            storage.setItem(ROSTER_KEY, JSON.stringify(roster));
        },

        rosterClasses(userId) {
            const roster = read(ROSTER_KEY, null);
            return roster?.userId === userId ? roster.classes : null;
        },

        rosterStudents(userId, classId) {
            const roster = read(ROSTER_KEY, null);
            return roster?.userId === userId ? (roster.students[classId] || null) : null;
        },

        /** Another account logs in on this phone: it must not find the previous one's lists. */
        forgetRosterExcept(userId) {
            if (read(ROSTER_KEY, null)?.userId !== userId) storage.removeItem(ROSTER_KEY);
        },

        /** Explicit logout: nothing stays on the phone for this account. */
        clear(userId) {
            writeSheets(readSheets().filter(s => s.userId !== userId));
            storage.removeItem(ROSTER_KEY);
        },
    };
}

export const attendanceStore = typeof localStorage === 'undefined' ? null : createAttendanceStore(localStorage);
