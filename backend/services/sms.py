"""
SMS providers.

  * OrangeSmsProvider - Orange "SMS Senegal" API (https://developer.orange.com/apis/sms-sn):
      token: POST https://api.orange.com/oauth/v3/token (Basic auth, grant_type=client_credentials),
             valid 3600 s (cached per instance)
      send:  POST https://api.orange.com/smsmessaging/v1/outbound/tel%3A%2B2210000/requests
             {"outboundSMSMessageRequest": {"address": "tel:+221...", "senderAddress": "tel:+2210000",
              "senderName": <name approved by Orange>, "outboundSMSTextMessage": {"message": ...}}}
             -> 201 Created
  * SimulatorSmsProvider - development / tests: keeps the messages in memory.
"""
import base64
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from config import settings

MAX_SMS_LENGTH = 459  # 3 concatenated SMS


class SmsError(Exception):
    pass


def to_msisdn(phone: str) -> Optional[str]:
    """'77 123 45 67' -> '+221771234567' (Senegalese numbers have 9 digits)."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 9:
        digits = "221" + digits
    return f"+{digits}" if len(digits) >= 11 else None


def sms_text(text: str) -> str:
    """Plain SMS text: no emoji (they double the cost), single spaces, bounded length."""
    text = "".join(ch for ch in text if ord(ch) < 0x2190 or ch in "€")  # drops pictographs/symbols
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= MAX_SMS_LENGTH else text[:MAX_SMS_LENGTH - 1] + "…"


class OrangeSmsProvider:
    name = "orange"
    TOKEN_URL = "https://api.orange.com/oauth/v3/token"
    TIMEOUT = 10
    _token: Optional[str] = None
    _token_expires: float = 0.0

    def __init__(self):
        if settings.orange_sms_authorization:
            self.authorization = settings.orange_sms_authorization
        elif settings.orange_sms_client_id and settings.orange_sms_client_secret:
            raw = f"{settings.orange_sms_client_id}:{settings.orange_sms_client_secret}".encode()
            self.authorization = "Basic " + base64.b64encode(raw).decode()
        else:
            raise SmsError("SMS Orange non configuré (ORANGE_SMS_AUTHORIZATION ou ORANGE_SMS_CLIENT_ID/SECRET).")
        self.sender = "tel:+" + settings.orange_sms_sender_number.lstrip("+")

    def _http(self, url: str, data: bytes, headers: dict) -> tuple:
        req = urllib.request.Request(url, data=data, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:  # noqa: S310 (fixed https URL)
                return resp.status, resp.read().decode("utf-8"), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), dict(e.headers or {})
        except (urllib.error.URLError, TimeoutError) as e:
            raise SmsError("Service SMS Orange injoignable.") from e

    def _access_token(self) -> str:
        cls = type(self)
        if cls._token and time.time() < cls._token_expires - 60:
            return cls._token
        status, body, _ = self._http(self.TOKEN_URL, b"grant_type=client_credentials", {
            "Authorization": self.authorization,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        })
        if status != 200:
            raise SmsError(f"Authentification Orange refusée ({status}).")
        data = json.loads(body)
        cls._token = data["access_token"]
        cls._token_expires = time.time() + float(data.get("expires_in", 3600))
        return cls._token

    def send(self, phone: str, text: str) -> str:
        msisdn = to_msisdn(phone)
        if not msisdn:
            raise SmsError("Numéro de téléphone invalide.")
        request = {"address": f"tel:{msisdn}", "senderAddress": self.sender,
                   "outboundSMSTextMessage": {"message": sms_text(text)}}
        if settings.orange_sms_sender_name:
            request["senderName"] = settings.orange_sms_sender_name[:11]
        url = ("https://api.orange.com/smsmessaging/v1/outbound/"
               f"{urllib.parse.quote(self.sender, safe='')}/requests")
        status, body, headers = self._http(url, json.dumps({"outboundSMSMessageRequest": request}).encode(), {
            "Authorization": f"Bearer {self._access_token()}",
            "Content-Type": "application/json",
        })
        if status == 401:  # token revoked/expired early: forget it so the next attempt gets a new one
            type(self)._token = None
        if status != 201:
            raise SmsError(f"Envoi refusé par Orange ({status}) : {body[:200]}")
        return headers.get("Location") or headers.get("location") or ""


class SimulatorSmsProvider:
    """Development / tests only: records the SMS instead of sending them."""
    name = "simulator"
    sent: list = []
    fail_next: int = 0

    def send(self, phone: str, text: str) -> str:
        if type(self).fail_next:
            type(self).fail_next -= 1
            raise SmsError("Échec simulé")
        msisdn = to_msisdn(phone)
        if not msisdn:
            raise SmsError("Numéro de téléphone invalide.")
        type(self).sent.append({"to": msisdn, "text": sms_text(text)})
        return f"SIM-{len(type(self).sent)}"


def get_sms_provider():
    provider = settings.sms_provider.lower()
    if provider == "orange":
        return OrangeSmsProvider()
    if provider == "simulator" and settings.dev_tools_allowed:
        return SimulatorSmsProvider()
    return None
