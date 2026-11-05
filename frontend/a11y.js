// Accessibility layer applied to every screen.
//
// Screens are rendered as HTML strings by many components; instead of repeating the same
// attributes everywhere, this module watches the DOM and fixes what a keyboard or screen
// reader user needs:
//   * labels tied to their field (a <label> followed by its input/select/textarea);
//   * clickable elements that are not buttons/links: focusable and usable with Enter/Space;
//   * horizontally scrollable tables: focusable so they can be scrolled with the keyboard;
//   * loaders announced as "Chargement…";
//   * dialogs: focus moved inside, kept inside (Tab), Escape closes, focus restored;
//   * announce(): polite live region used by the toasts.

const CLICKABLE = '.student-profile-link, .plan-card, #brand-logo-btn, .logo-container, .payment-brand-btn';
const SCROLLERS = '.u-scroll-x, .data-table-card, #bul-table';
const FIELDS = 'input:not([type=hidden]), select, textarea';
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
const DIALOGS = '[role="dialog"], [role="alertdialog"], .modal-backdrop';

let uid = 0;
let liveRegion = null;
let alertRegion = null;

/** Reads a message to screen-reader users: polite (after what they are hearing) or, for
 *  errors, assertive (right away). */
export function announce(message, { assertive = false } = {}) {
    const region = assertive ? alertRegion : liveRegion;
    if (!region) return;
    region.textContent = '';
    // A new text node is announced even when the same message comes twice
    setTimeout(() => { region.textContent = String(message ?? ''); }, 50);
}

function linkLabels(root) {
    root.querySelectorAll('label:not([for])').forEach(label => {
        if (label.querySelector(FIELDS)) return; // the field is inside the label: already tied
        let field = label.nextElementSibling;
        if (field && !field.matches(FIELDS)) {
            // <label>…</label><div><input></div>: only when the wrapper holds a single field
            const inner = field.querySelectorAll?.(FIELDS);
            field = inner && inner.length === 1 ? inner[0] : null;
        }
        if (!field || !field.matches(FIELDS)) return;
        if (!field.id) field.id = `fld-${++uid}`;
        label.htmlFor = field.id;
    });
}

function makeClickablesUsable(root) {
    root.querySelectorAll(CLICKABLE).forEach(el => {
        if (el.matches('a[href], button')) return;
        if (!el.hasAttribute('role')) el.setAttribute('role', 'button');
        if (!el.hasAttribute('tabindex')) el.tabIndex = 0;
    });
}

/** Toggle buttons whose state is only shown by the "active" class: tell it to screen readers. */
const TOGGLES = '.attendance-btn, .payment-brand-btn, .plan-card';
function syncPressed(root) {
    root.querySelectorAll(TOGGLES).forEach(el => {
        const pressed = String(el.classList.contains('active'));
        if (el.getAttribute('aria-pressed') !== pressed) el.setAttribute('aria-pressed', pressed);
    });
}

function makeScrollersFocusable(root) {
    root.querySelectorAll(SCROLLERS).forEach(el => {
        if (el.hasAttribute('tabindex') || el.scrollWidth <= el.clientWidth + 1) return;
        el.tabIndex = 0;
        el.setAttribute('role', 'region');
        const heading = el.closest('section, .profile-section-card, .data-table-card, .chart-card')
            ?.querySelector('h1, h2, h3, .section-card-title, .chart-title');
        el.setAttribute('aria-label', heading?.textContent.trim().slice(0, 80) || 'Tableau défilant');
    });
}

function announceLoaders(root) {
    root.querySelectorAll('.loader-container:not([role])').forEach(el => {
        el.setAttribute('role', 'status');
        const text = document.createElement('span');
        text.className = 'sr-only';
        text.textContent = 'Chargement…';
        el.append(text);
    });
}

// ---- Dialogs -----------------------------------------------------------------------------
const openDialogs = []; // [{ el, returnFocus }]
// Components often focus a field of their dialog right away: remember the last focus
// OUTSIDE any dialog, to give it back when the dialog closes.
let lastFocusOutside = null;
const rememberOpener = (el) => {
    if (el && el !== document.body && !el.closest?.(DIALOGS)) lastFocusOutside = el;
};
document.addEventListener('focusin', (e) => rememberOpener(e.target));
// Also on the user's action itself (captured before the handler opens the dialog):
// focus events are not always fired, e.g. when the window is not focused.
document.addEventListener('keydown', () => rememberOpener(document.activeElement), true);
document.addEventListener('pointerdown', (e) => rememberOpener(e.target.closest?.(FOCUSABLE)), true);

function topDialog() {
    while (openDialogs.length && !openDialogs[openDialogs.length - 1].el.isConnected) {
        const { returnFocus } = openDialogs.pop();
        if (returnFocus?.isConnected) returnFocus.focus();
    }
    return openDialogs[openDialogs.length - 1]?.el || null;
}

function trackDialogs(root) {
    root.querySelectorAll(DIALOGS).forEach(el => {
        if (el.dataset.a11yDialog) return;
        el.dataset.a11yDialog = '1';
        if (!el.hasAttribute('role')) el.setAttribute('role', 'dialog');
        el.setAttribute('aria-modal', 'true');
        if (!el.hasAttribute('aria-label') && !el.hasAttribute('aria-labelledby')) {
            const title = el.querySelector('h1, h2, h3');
            if (title) {
                if (!title.id) title.id = `dlg-title-${++uid}`;
                el.setAttribute('aria-labelledby', title.id);
            }
        }
        const text = el.querySelector('.confirm-dialog-text');
        if (text) {
            text.id = `dlg-text-${++uid}`;
            el.setAttribute('aria-describedby', text.id);
        }
        openDialogs.push({ el, returnFocus: lastFocusOutside });
        // Let the component focus a field itself first; otherwise take the first control
        setTimeout(() => {
            if (!el.contains(document.activeElement)) el.querySelector(FOCUSABLE)?.focus();
        }, 0);
    });
}

function closeDialog(dialog) {
    const closer = dialog.querySelector('[id*="close"], [id*="cancel"], [data-dialog-close]');
    if (closer) closer.click();
    else dialog.remove();
}

function onKeydown(e) {
    const dialog = topDialog();
    if (dialog && e.key === 'Escape') {
        e.preventDefault();
        closeDialog(dialog);
        setTimeout(topDialog, 0); // restore the focus
        return;
    }
    if (dialog && e.key === 'Tab') { // keep the focus inside the dialog
        const items = [...dialog.querySelectorAll(FOCUSABLE)].filter(x => x.offsetParent !== null);
        if (!items.length) return;
        const first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
        else if (!dialog.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
        return;
    }
    // Enter / Space on an element made clickable above
    const target = e.target;
    if ((e.key === 'Enter' || e.key === ' ') && target?.getAttribute?.('role') === 'button' && !target.matches('button, a[href], input, select, textarea')) {
        e.preventDefault();
        target.click();
    }
}

function enhance(root = document.body) {
    linkLabels(root);
    makeClickablesUsable(root);
    syncPressed(root);
    makeScrollersFocusable(root);
    announceLoaders(root);
    trackDialogs(root);
    topDialog(); // focus back to the opener when a dialog was removed
}

export function initA11y() {
    liveRegion = document.createElement('div');
    liveRegion.id = 'a11y-live';
    liveRegion.className = 'sr-only';
    liveRegion.setAttribute('role', 'status');
    liveRegion.setAttribute('aria-live', 'polite');
    document.body.append(liveRegion);
    alertRegion = document.createElement('div');
    alertRegion.id = 'a11y-alert';
    alertRegion.className = 'sr-only';
    alertRegion.setAttribute('role', 'alert');
    document.body.append(alertRegion);

    document.addEventListener('keydown', onKeydown);
    let scheduled = false;
    new MutationObserver(() => {
        if (scheduled) return;
        scheduled = true;
        // setTimeout rather than requestAnimationFrame: also runs in a background tab
        setTimeout(() => { scheduled = false; enhance(); }, 0);
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
    window.addEventListener('resize', () => makeScrollersFocusable(document.body));
    enhance();
}
