"""
Simulated SMS inbox (in memory).

Limits: content is lost on restart and not shared between several workers.
Replace with a real SMS provider + a DB table before production.
"""
import os
import datetime
import secrets

# Merchant / super-admin phone number (configurable instead of hard-coded).
SAAS_ADMIN_PHONE = os.getenv("SAAS_ADMIN_PHONE", "782373942")

MAX_PER_PHONE = 200

# Key: phone number, value: list of notifications (most recent first)
notifications_db: dict = {}


def add_notification(phone: str, text: str) -> None:
    if not phone:
        return
    inbox = notifications_db.setdefault(phone, [])
    inbox.insert(0, {
        "id": secrets.randbelow(10**9),
        "text": text,
        "date": datetime.datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "read": False,
    })
    del inbox[MAX_PER_PHONE:]
