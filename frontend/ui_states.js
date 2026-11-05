// Screen states shared by every screen: loading, empty, error — and how action errors are shown.
//
//   loadingHtml('Chargement des élèves…')
//   emptyHtml({ icon: 'fa-user-graduate', title: 'Aucun élève', text: '…', action: { id: 'x', label: 'Importer' } })
//   errorHtml(err)            -> card adapted to the error (offline, forbidden, server…) + retry button
//   notifyError(err, '…')     -> toast for a failed action (replaces alert())
//   await confirmDialog({…})  -> true / false, integrated window (replaces confirm())

import { escapeHtml, OFFLINE_MESSAGE } from './api.js';

/**
 * Redraws the screen after an action on it. Does nothing if the user has left it meanwhile:
 * an answer arriving late must neither overwrite nor reset the screen now on view.
 */
export function refreshView(container) {
    return container.isConnected ? window.renderCurrentView() : Promise.resolve();
}

export function loadingHtml(label = 'Chargement…') {
    return `<div class="state-card state-loading loader-container" role="status">
        <div class="loader" aria-hidden="true"></div>
        <p class="state-text">${escapeHtml(label)}</p>
    </div>`;
}

/** Empty list or screen: say why it is empty and, when possible, what to do. */
export function emptyHtml({ icon = 'fa-inbox', title, text = '', action = null, compact = false } = {}) {
    return `<div class="state-card state-empty${compact ? ' state-compact' : ''}">
        <i class="fa-solid ${icon} state-icon" aria-hidden="true"></i>
        <p class="state-title">${escapeHtml(title)}</p>
        ${text ? `<p class="state-text">${escapeHtml(text)}</p>` : ''}
        ${action ? `<button type="button" class="save-section-btn" id="${escapeHtml(action.id)}">${escapeHtml(action.label)}</button>` : ''}
    </div>`;
}

const ERROR_SCREENS = {
    offline: { icon: 'fa-wifi', title: 'Pas de connexion', retry: true },
    readonly: { icon: 'fa-lock', title: 'Établissement en lecture seule', retry: false },
    forbidden: { icon: 'fa-ban', title: 'Accès refusé', retry: false, home: true },
    notfound: { icon: 'fa-circle-question', title: 'Introuvable', retry: false, home: true },
    ratelimit: { icon: 'fa-hourglass-half', title: 'Trop de tentatives', retry: true },
    server: { icon: 'fa-triangle-exclamation', title: 'Le service a rencontré un problème', retry: true },
};

/** Error card for a screen that could not load. Buttons: #state-retry and/or #state-home. */
export function errorHtml(err) {
    const kind = err?.kind || 'server';
    const screen = ERROR_SCREENS[kind] || ERROR_SCREENS.server;
    const text = kind === 'offline' ? OFFLINE_MESSAGE
        : kind === 'notfound' ? "Cette page n'existe pas ou n'est plus disponible."
        : kind === 'forbidden' ? "Vous n'avez pas accès à ces données."
        : (err?.name === 'ApiError' && err.message) || 'Réessayez dans quelques instants.'; // never a JS stack message
    return `<div class="state-card state-error" role="alert">
        <i class="fa-solid ${screen.icon} state-icon" aria-hidden="true"></i>
        <p class="state-title">${escapeHtml(screen.title)}</p>
        <p class="state-text">${escapeHtml(text)}</p>
        <div class="state-actions">
            ${screen.retry !== false ? '<button type="button" class="save-section-btn" id="state-retry">Réessayer</button>' : ''}
            ${screen.home ? '<button type="button" class="table-action-btn" id="state-home">Retour à l\'accueil</button>' : ''}
        </div>
    </div>`;
}

/**
 * Shows why an action failed. `err` may be an ApiError (server message), a network error,
 * a plain Error or a string; `fallback` is used when the error carries no useful message.
 */
export function notifyError(err, fallback = "L'opération n'a pas abouti.") {
    let message;
    if (typeof err === 'string') message = err;
    else if (err?.name === 'ApiError') message = err.kind === 'offline' ? OFFLINE_MESSAGE : (err.message || fallback);
    else {
        // A bug in the page, not a refusal of the server: log it, show something useful
        console.error(err);
        message = fallback;
    }
    if (window.showToast) window.showToast(message, 'error');
    else console.error(message);
}
window.notifyError = notifyError;

/**
 * Asks before an action that matters. Resolves to true only on the confirm button: Cancel, Escape,
 * a click outside or leaving the screen all answer false. The focus starts on Cancel and the
 * keyboard handling comes from a11y.js. The texts are plain text, never HTML.
 * requireText: for irreversible actions, confirm stays disabled until this text is typed.
 */
export function confirmDialog({ title, message = '', confirmLabel = 'Confirmer', cancelLabel = 'Annuler', danger = false, requireText = null, requireLabel = '' }) {
    return new Promise((resolve) => {
        const dialog = document.createElement('div');
        dialog.className = 'confirm-dialog-backdrop';
        dialog.setAttribute('role', 'alertdialog');
        dialog.innerHTML = `
            <div class="confirm-dialog">
                <h2 class="confirm-dialog-title"></h2>
                <p class="confirm-dialog-text"></p>
                ${requireText ? '<label class="form-label u-mb-6" for="confirm-dialog-input"></label><input id="confirm-dialog-input" type="text" autocomplete="off" class="u-w-full u-mb-16 phone-text-field">' : ''}
                <div class="confirm-dialog-actions">
                    <button type="button" class="table-action-btn" data-dialog-close></button>
                    <button type="button" class="save-section-btn${danger ? ' confirm-dialog-danger' : ''}" data-dialog-confirm></button>
                </div>
            </div>`;
        dialog.querySelector('.confirm-dialog-title').textContent = title;
        dialog.querySelector('.confirm-dialog-text').textContent = message;
        dialog.querySelector('[data-dialog-close]').textContent = cancelLabel;
        dialog.querySelector('[data-dialog-confirm]').textContent = confirmLabel;
        if (requireText) {
            const input = dialog.querySelector('#confirm-dialog-input');
            const confirmBtn = dialog.querySelector('[data-dialog-confirm]');
            dialog.querySelector('label[for="confirm-dialog-input"]').textContent = requireLabel;
            confirmBtn.disabled = true;
            input.addEventListener('input', () => { confirmBtn.disabled = input.value.trim() !== requireText; });
            setTimeout(() => input.focus(), 0);
        }

        const answer = (value) => {
            window.removeEventListener('hashchange', cancel);
            dialog.remove();
            resolve(value);
        };
        const cancel = () => answer(false);
        dialog.querySelector('[data-dialog-close]').addEventListener('click', cancel);
        dialog.querySelector('[data-dialog-confirm]').addEventListener('click', () => answer(true));
        dialog.addEventListener('click', (e) => { if (e.target === dialog) cancel(); });
        window.addEventListener('hashchange', cancel);
        document.body.append(dialog);
    });
}
