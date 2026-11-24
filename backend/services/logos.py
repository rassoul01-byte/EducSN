"""
School logo: a small image file kept with the school, never an address on another site.

A logo pointing to an outside host made every visitor's browser call that host (who saw their
IP address and when they used EducSN), and the page had to allow images from anywhere. The logo
is now stored as a data URL, checked here: PNG, JPEG or WebP only (SVG can carry scripts), the
declared type must match the file's actual bytes, and it must stay small.
"""
import base64
import binascii
import re
from typing import Optional

MAX_LOGO_BYTES = 100_000
_DATA_URL = re.compile(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})$")
_SIGNATURES = {
    "png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}
# Base64 of MAX_LOGO_BYTES, plus the "data:image/...;base64," prefix
MAX_LOGO_LENGTH = 4 * (MAX_LOGO_BYTES // 3 + 1) + 40


def validate_logo(value: Optional[str]) -> Optional[str]:
    """Returns the data URL to store (None to remove the logo), or raises ValueError (in French)."""
    if not value:
        return None
    match = _DATA_URL.match(value.strip())
    if not match:
        raise ValueError("Le logo doit être une image PNG, JPEG ou WebP envoyée depuis votre appareil.")
    kind, payload = match.groups()
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Image du logo illisible.") from exc
    if len(data) > MAX_LOGO_BYTES:
        raise ValueError(f"Le logo dépasse {MAX_LOGO_BYTES // 1000} Ko : choisissez une image plus légère.")
    if not _SIGNATURES[kind](data):
        raise ValueError("Le fichier du logo ne correspond pas à son type d'image.")
    return f"data:image/{kind};base64,{payload}"
