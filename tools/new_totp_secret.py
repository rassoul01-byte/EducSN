"""
Generates the secret of the EducSN console account's two-step login.

    python tools/new_totp_secret.py admin@educsn.sn

1. Put the printed secret in SUPERADMIN_TOTP_SECRET (Vercel, or backend/.env).
2. In an authenticator app (Google Authenticator, Aegis, 2FAS...), add an account by scanning a QR
   code made from the printed otpauth:// address, or by typing the secret by hand.
3. Keep a copy of the secret in a password manager: without it the console cannot be opened.
The secret is printed once and stored nowhere by this script.
"""
import base64
import secrets
import sys
import urllib.parse


def main() -> None:
    account = sys.argv[1] if len(sys.argv) > 1 else "console"
    secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
    label = urllib.parse.quote(f"EducSN:{account}")
    uri = f"otpauth://totp/{label}?secret={secret}&issuer=EducSN&algorithm=SHA1&digits=6&period=30"
    print(f"SUPERADMIN_TOTP_SECRET={secret}")
    print(uri)


if __name__ == "__main__":
    main()
