// XSS guard: a value read back from the page must be escaped again before it goes into HTML.
//
// Server data is escaped when it arrives (api.js, sanitizeDeep), but the browser DECODES it as soon
// as it sits in the page: el.dataset.name, input.value, el.textContent, URL parameters... hold the
// raw text again. Put back into an HTML template string, it becomes code (this is how a student's
// name could run a script on the cash-desk screen). This check parses every frontend file and fails
// when such a value is interpolated in a template that builds HTML without escapeHtml(...).
// Run: npm run check:html
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as espree from 'espree';

const root = fileURLToPath(new URL('../frontend/', import.meta.url));
const files = [...readdirSync(root).filter(f => f.endsWith('.js')).map(f => f),
    ...readdirSync(join(root, 'components')).filter(f => f.endsWith('.js')).map(f => `components/${f}`)];

// Reads that return decoded text: unsafe in HTML until escaped again
const DECODED = /(\.dataset\b|\.value\b|\.textContent\b|\.innerText\b|getAttribute\s*\(|localStorage|sessionStorage|location\.(hash|search|href)|URLSearchParams|\.get\s*\()/;
// Wrappers that make the value safe for HTML (or turn it into a number / a URL component)
const SAFE = /^(escapeHtml|encodeURIComponent|Number|parseInt|parseFloat|fcfa|Math\.\w+)\s*\(/;

function walk(node, visit) {
    if (!node || typeof node.type !== 'string') return;
    visit(node);
    for (const key of Object.keys(node)) {
        if (key === 'parent') continue;
        const child = node[key];
        if (Array.isArray(child)) child.forEach(c => walk(c, visit));
        else if (child && typeof child.type === 'string') walk(child, visit);
    }
}

// Functions known to treat their arguments as text, numbers or URLs, never as HTML. A decoded value
// passed to any OTHER function could end up in a template further away (accountModal({ name })).
const SAFE_CALLEES = new Set([
    'escapeHtml', 'encodeURIComponent', 'Number', 'parseInt', 'parseFloat', 'fcfa', 'String', 'Boolean',
    'openPdf', 'downloadFile', 'notifyError', 'confirmDialog', 'showToast', 'announce', 'setView', 'onViewProfile',
    'goTo', 'onBack', 'refreshView', 'loadPage', 'filterStudents', 'renderStudentsList',
    'setItem', 'getItem', 'removeItem', 'get', 'has', 'append', 'set', 'add', 'remove', 'toggle', 'includes',
    'startsWith', 'endsWith', 'replace', 'trim', 'split', 'toLowerCase', 'toUpperCase', 'slice', 'test', 'match',
    'querySelector', 'querySelectorAll', 'getElementById', 'closest', 'focus', 'click', 'scrollIntoView',
    'isNaN', 'max', 'min', 'round', 'floor', 'ceil', 'abs', 'push', 'filter', 'find', 'some', 'map', 'forEach',
    'writeText', 'open', 'assign', 'replaceState', 'pushState', 'log', 'warn', 'error',
    // Checked by hand: route parsing (whitelisted views, integers), JSON, amounts, plan code sent to the API,
    // account window (writes the name with textContent)
    'parse', 'parseRoute', 'routeFor', 'money', 'onNavigateRegister', 'accountModal',
]);
// API calls: the server validates and re-escapes what it stores
const SAFE_CALLEE_PREFIX = /^(fetch|save|create|update|delete|subscription|add|confirm|pay|process|trigger|send|set|reset|publish|validate|regenerate|import|activate|change|clear|dispatch|retry|sync|reconcile|decide|post|get|apiFetch|postJson|getJson)/;

function calleeName(callee) {
    if (callee.type === 'Identifier') return callee.name;
    if (callee.type === 'MemberExpression' && !callee.computed) return callee.property.name;
    return null;
}

/** Problems found in one file's source (exported for tools/test-html-sinks.js). */
export function checkSource(source, file) {
    const problems = [];
    const ast = espree.parse(source, { ecmaVersion: 2022, sourceType: 'module', loc: true, range: true });
    walk(ast, (node) => {
        if (node.type === 'CallExpression') {
            const name = calleeName(node.callee);
            if (!name || SAFE_CALLEES.has(name) || SAFE_CALLEE_PREFIX.test(name)) return;
            for (const arg of node.arguments) {
                const text = source.slice(arg.range[0], arg.range[1]).trim();
                if (arg.type !== 'ArrowFunctionExpression' && arg.type !== 'FunctionExpression'
                    && DECODED.test(text) && !SAFE.test(text)) {
                    problems.push(`${file}:${arg.loc.start.line}  ${name}(${text.slice(0, 80)}) : valeur décodée passée à une fonction qui pourrait l'insérer en HTML`);
                }
            }
            return;
        }
        if (node.type !== 'TemplateLiteral') return;
        const html = node.quasis.map(q => q.value.raw).join('');
        if (!/<[a-zA-Z!/]/.test(html)) return; // not HTML
        for (const expr of node.expressions) {
            const text = source.slice(expr.range[0], expr.range[1]).trim();
            if (DECODED.test(text) && !SAFE.test(text)) {
                problems.push(`${file}:${expr.loc.start.line}  \${${text}}`);
            }
        }
    });
    return problems;
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1];
const problems = isMain ? files.flatMap(file => checkSource(readFileSync(join(root, file), 'utf8'), file)) : [];

if (problems.length) {
    console.error('Valeurs relues depuis la page et réinjectées dans du HTML sans escapeHtml() :');
    problems.forEach(p => console.error(`  ${p}`));
    process.exit(1);
}
if (isMain) console.log(`HTML : aucune valeur décodée réinjectée sans échappement (${files.length} fichiers).`);
