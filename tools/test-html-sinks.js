// Proves that tools/check-html-sinks.js catches the ways a decoded value reaches HTML,
// including the cash-desk XSS that was fixed (a name read from data-name, passed to a function
// that put it in innerHTML). Run: npm run test:html
import assert from 'node:assert/strict';
import { checkSource } from './check-html-sinks.js';

const found = (code) => checkSource(code, 'exemple.js').length;

// The fixed vulnerability, as it was: decoded name passed to a function that builds HTML
assert.equal(found("btn.addEventListener('click', () => showAccount({ name: btn.dataset.name }));"), 1);
// Directly in a template that builds HTML
assert.equal(found("el.innerHTML = `<h2>${btn.dataset.name}</h2>`;"), 1);
assert.equal(found("el.innerHTML = `<p>${input.value}</p>`;"), 1);
assert.equal(found("el.innerHTML = `<p>${other.textContent}</p>`;"), 1);
assert.equal(found("el.innerHTML = `<a>${new URLSearchParams(location.search).get('q')}</a>`;"), 1);
assert.equal(found("el.innerHTML = `<p>${localStorage.getItem('name')}</p>`;"), 1);

// Accepted: escaped, numeric, URL component, plain text template, safe callee
assert.equal(found("el.innerHTML = `<h2>${escapeHtml(btn.dataset.name)}</h2>`;"), 0);
assert.equal(found("el.innerHTML = `<p>${parseInt(input.value, 10)}</p>`;"), 0);
assert.equal(found("openPdf(`/payments/${btn.dataset.id}/receipt.pdf`);"), 0);
assert.equal(found("const label = `Reste ${input.value}`;"), 0);
assert.equal(found("notifyError(btn.dataset.name);"), 0);
assert.equal(found("deletePayment(btn.dataset.id);"), 0);
assert.equal(found("el.innerHTML = `<p>${student.name}</p>`;"), 0); // server data: escaped on arrival

console.log('ALL HTML SINK CHECKS PASSED');
