// Design system guard: the number of inline style="..." attributes in the frontend may
// only go down. New screens use the classes of style.css (see "Design system" there);
// lower MAX when you remove inline styles.
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const MAX = 370;

const root = fileURLToPath(new URL('../frontend/', import.meta.url));
const files = ['index.html', 'app.js', ...readdirSync(join(root, 'components')).filter(f => f.endsWith('.js')).map(f => `components/${f}`)];
const counts = files.map(f => [f, (readFileSync(join(root, f), 'utf8').match(/\sstyle="/g) || []).length]);
const total = counts.reduce((sum, [, n]) => sum + n, 0);

if (total > MAX) {
    console.error(`Styles inline : ${total} (maximum ${MAX}). Utilisez les classes du design system (frontend/style.css).`);
    counts.filter(([, n]) => n).sort((a, b) => b[1] - a[1]).slice(0, 5).forEach(([f, n]) => console.error(`  ${f}: ${n}`));
    process.exit(1);
}
console.log(`Styles inline : ${total} / ${MAX} maximum.`);
