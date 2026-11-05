// Applies the saved theme before the first paint (no white flash in dark mode).
// Separate classic script: the page's CSP forbids inline scripts, and app.js runs after the paint.
try {
    if (localStorage.getItem('educsn_theme') === 'dark') {
        document.body.classList.add('dark-theme');
        document.querySelector('meta[name="theme-color"]')?.setAttribute('content', '#0b0f19');
    }
} catch (_) { /* storage unavailable: the default theme applies */ }
