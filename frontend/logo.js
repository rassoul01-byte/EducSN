// School logo: read from the user's device as a small image file (see backend/services/logos.py).
// Never an address on another site: the page loads no image from outside EducSN.
export const MAX_LOGO_BYTES = 100_000;
const TYPES = ['image/png', 'image/jpeg', 'image/webp'];

/** The chosen file as a data URL, or '' when none; rejects (French message) a wrong type or size. */
export function readLogo(file) {
    if (!file) return Promise.resolve('');
    if (!TYPES.includes(file.type)) return Promise.reject(new Error('Le logo doit être une image PNG, JPEG ou WebP.'));
    if (file.size > MAX_LOGO_BYTES) return Promise.reject(new Error('Le logo dépasse 100 Ko : choisissez une image plus légère.'));
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = () => reject(new Error('Impossible de lire cette image.'));
        reader.readAsDataURL(file);
    });
}

/** Only a stored image is ever displayed. */
export const isStoredLogo = (value) => typeof value === 'string' && /^data:image\/(png|jpeg|webp);base64,/.test(value);
