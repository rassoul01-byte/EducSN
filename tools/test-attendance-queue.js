// Checks the offline attendance queue of frontend/attendance_queue.js: nothing lost when the
// network fails, sheets refused by the server kept aside, data separated between accounts.
// Run: npm run test:attendance
import assert from 'node:assert/strict';
import { createAttendanceStore, localDate } from '../frontend/attendance_queue.js';

function memoryStorage() {
    const m = new Map();
    return {
        getItem: (k) => (m.has(k) ? m.get(k) : null),
        setItem: (k, v) => m.set(k, String(v)),
        removeItem: (k) => m.delete(k),
        size: () => m.size,
    };
}
const apiError = (kind, message = kind) => Object.assign(new Error(message), { kind });
const sheet = (classId, date = '2026-11-05', status = 'Absent') => ({
    classId, className: `Classe ${classId}`, date, entries: [{ student_id: 1, status, reason: 'Maladie' }],
});

async function check(name, fn) {
    await fn();
    console.log(`${name}: ok`);
}

await check('network down: the sheet stays', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1));
    const r = await store.flush('u1', async () => { throw apiError('offline'); });
    assert.deepEqual([r.sent, r.remaining, r.rejected.length], [0, 1, 0]);
    assert.equal(store.pending('u1').length, 1);
});

await check('network back: sent once then removed', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1));
    const calls = [];
    const r = await store.flush('u1', async (body) => { calls.push(body); });
    assert.equal(r.sent, 1);
    assert.equal(store.pending('u1').length, 0);
    assert.deepEqual(calls, [{ date: '2026-11-05', entries: sheet(1).entries }]);
    assert.equal((await store.flush('u1', async () => { throw new Error('must not be called'); })).sent, 0);
});

await check('failure midway: what was sent is not sent again', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1));
    store.save('u1', sheet(2));
    let n = 0;
    const r = await store.flush('u1', async () => { if (++n === 2) throw apiError('server'); });
    assert.deepEqual([r.sent, r.remaining], [1, 1]);
    assert.equal(store.pending('u1')[0].classId, 2);
});

await check('same class and day: the last save replaces the previous one', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1, '2026-11-05', 'Absent'));
    store.save('u1', sheet(1, '2026-11-05', 'Présent'));
    store.save('u1', sheet(1, '2026-11-06', 'Absent'));
    assert.equal(store.pending('u1').length, 2);
    assert.equal(store.sheetFor('u1', 1, '2026-11-05').entries[0].status, 'Présent');
});

await check('refused by the server: kept with its error, not retried alone, others still sent', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1));
    store.save('u1', sheet(2));
    const sent = [];
    const r = await store.flush('u1', async ({ entries }) => {
        if (sent.length === 0 && !sent.tried) { sent.tried = true; throw apiError('forbidden', 'Classe retirée'); }
        sent.push(entries);
    });
    assert.deepEqual([r.sent, r.rejected.length, r.remaining], [1, 1, 0]);
    assert.equal(store.pending('u1')[0].error, 'Classe retirée');

    assert.equal((await store.flush('u1', async () => { throw new Error('must not be called'); })).sent, 0);
    assert.equal((await store.flush('u1', async () => {}, { retryRejected: true })).sent, 1);
    assert.equal(store.pending('u1').length, 0);
});

await check('concurrent flushes never send a sheet twice', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1));
    let calls = 0;
    const send = async () => { calls += 1; await new Promise(r => setTimeout(r, 5)); };
    await Promise.all([store.flush('u1', send), store.flush('u1', send)]);
    assert.equal(calls, 1);
});

await check('accounts are separated', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.save('u1', sheet(1));
    assert.equal((await store.flush('u2', async () => { throw new Error('must not be called'); })).sent, 0);
    assert.equal(store.pending('u2').length, 0);

    store.rememberClasses('u1', [{ id: 1, name: '6ème A' }]);
    store.rememberStudents('u1', 1, [{ id: 7, name: 'Awa', student_number: 'M1', parent: { phone: '77' } }]);
    assert.deepEqual(store.rosterStudents('u1', 1), [{ id: 7, name: 'Awa', student_number: 'M1' }]); // only what the sheet shows
    assert.equal(store.rosterClasses('u2'), null);
    store.forgetRosterExcept('u2');
    assert.equal(store.rosterClasses('u1'), null);
});

await check('a class no longer assigned leaves the phone', async () => {
    const store = createAttendanceStore(memoryStorage());
    store.rememberClasses('u1', [{ id: 1 }, { id: 2 }]);
    store.rememberStudents('u1', 1, [{ id: 7, name: 'Awa', student_number: 'M1' }]);
    store.rememberStudents('u1', 2, [{ id: 8, name: 'Ali', student_number: 'M2' }]);
    store.rememberClasses('u1', [{ id: 2 }]);
    assert.equal(store.rosterStudents('u1', 1), null);
    assert.equal(store.rosterStudents('u1', 2).length, 1);
});

await check('logout leaves nothing of the account on the phone', async () => {
    const storage = memoryStorage();
    const store = createAttendanceStore(storage);
    store.save('u1', sheet(1));
    store.rememberClasses('u1', [{ id: 1 }]);
    store.clear('u1');
    assert.equal(storage.size(), 0);
});

await check('the date is the local day', () => {
    assert.equal(localDate(new Date(2026, 0, 5, 23, 59)), '2026-01-05');
});

console.log('ALL ATTENDANCE QUEUE CHECKS PASSED');
