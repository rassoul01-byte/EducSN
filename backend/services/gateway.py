"""
Online payment gateways.

  * PayDunyaGateway: PayDunya checkout invoices (Wave, Orange Money, Free Money,
    cards) - https://developers.paydunya.com (HTTP/JSON API).
      create:  POST {base}/checkout-invoice/create   -> response_code "00", token,
               response_text = checkout URL
      status:  GET  {base}/checkout-invoice/confirm/{token} -> status
               (pending | completed | cancelled | failed), invoice.total_amount
      IPN:     POST application/x-www-form-urlencoded, fields under "data";
               data[hash] = SHA-512 of the master key.
    The IPN content is never trusted on its own: the status and the amount are
    always re-read from the PayDunya API before money is counted.
  * SimulatorGateway: development / tests only (fake checkout page served by the API).

Selected by PAYMENT_PROVIDER; "manual" (default) means no gateway: staff confirm
Mobile Money transfers by hand after checking the merchant account.
"""
import hashlib
import hmac
import json
import logging
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException

from config import settings


class GatewayError(Exception):
    """The provider refused the request or could not be reached."""


logger = logging.getLogger("educsn.payments")
UNAVAILABLE = ("Le paiement en ligne est indisponible pour le moment. Réessayez dans quelques minutes "
               "ou réglez au secrétariat de l'établissement.")


def gateway_unavailable(error: GatewayError) -> HTTPException:
    """What the user is told: the provider's own wording (and our configuration details) go to the
    logs only, never to the parent's screen."""
    logger.warning("Passerelle de paiement : %s", error)
    return HTTPException(status_code=502, detail=UNAVAILABLE)


@dataclass
class Checkout:
    token: str
    url: str


@dataclass
class ProviderStatus:
    status: str                 # "completed" | "pending" | "failed"
    amount: Optional[float]
    raw_status: str = ""


def _normalize_status(raw: str) -> str:
    raw = (raw or "").strip().lower()
    if raw == "completed":
        return "completed"
    if raw in ("cancelled", "canceled", "failed"):
        return "failed"
    return "pending"


class PayDunyaGateway:
    name = "paydunya"
    TIMEOUT = 15

    def __init__(self):
        if not (settings.paydunya_master_key and settings.paydunya_private_key and settings.paydunya_token):
            raise GatewayError("PayDunya n'est pas configuré (PAYDUNYA_MASTER_KEY, PAYDUNYA_PRIVATE_KEY, PAYDUNYA_TOKEN).")
        live = settings.paydunya_mode.lower() == "live"
        self.base = "https://app.paydunya.com/api/v1" if live else "https://app.paydunya.com/sandbox-api/v1"

    def _headers(self) -> dict:
        return {
            "Content-Type": "application/json",
            "PAYDUNYA-MASTER-KEY": settings.paydunya_master_key,
            "PAYDUNYA-PRIVATE-KEY": settings.paydunya_private_key,
            "PAYDUNYA-TOKEN": settings.paydunya_token,
        }

    def _request(self, method: str, path: str, body: Optional[dict] = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self.base}/{path}", data=data, method=method, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:  # noqa: S310 (fixed https URL)
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode("utf-8"))
            except ValueError as parse_error:
                raise GatewayError(f"PayDunya a répondu {e.code}.") from parse_error
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise GatewayError("PayDunya est injoignable pour le moment. Réessayez plus tard.") from e

    def create_checkout(self, *, amount: int, description: str, store_name: str, reference: str,
                        return_url: str, cancel_url: str, callback_url: str, custom_data: dict) -> Checkout:
        payload = {
            "invoice": {"total_amount": int(amount), "description": description[:250]},
            "store": {"name": store_name[:100]},
            "actions": {"callback_url": callback_url, "return_url": return_url, "cancel_url": cancel_url},
            "custom_data": {**custom_data, "reference": reference},
        }
        data = self._request("POST", "checkout-invoice/create", payload)
        url = data.get("response_text") or ""
        if data.get("response_code") != "00" or not data.get("token") or not url.startswith("https://"):
            raise GatewayError(f"PayDunya a refusé la demande : {data.get('response_text') or data.get('description') or 'erreur inconnue'}")
        return Checkout(token=data["token"], url=url)

    def fetch_status(self, token: str) -> ProviderStatus:
        data = self._request("GET", f"checkout-invoice/confirm/{token}")
        if "status" not in data:
            raise GatewayError(f"Statut PayDunya indisponible : {data.get('response_text')}")
        invoice = data.get("invoice") or {}
        try:
            amount = float(invoice.get("total_amount")) if invoice.get("total_amount") is not None else None
        except (TypeError, ValueError):
            amount = None
        return ProviderStatus(status=_normalize_status(data.get("status")), amount=amount, raw_status=str(data.get("status")))

    @staticmethod
    def verify_ipn_hash(received: str) -> bool:
        expected = hashlib.sha512(settings.paydunya_master_key.encode("utf-8")).hexdigest()
        return hmac.compare_digest((received or "").lower(), expected)


class SimulatorGateway:
    """Fake provider for development and automated tests (never in production)."""
    name = "simulator"
    _checkouts: dict = {}  # token -> {"status", "amount", "return_url", "cancel_url"}

    def __init__(self):
        if not settings.dev_tools_allowed:
            raise GatewayError("Le simulateur de paiement est interdit en production.")

    def create_checkout(self, *, amount: int, description: str, store_name: str, reference: str,
                        return_url: str, cancel_url: str, callback_url: str, custom_data: dict) -> Checkout:
        token = "SIM-" + secrets.token_hex(8)
        self._checkouts[token] = {"status": "pending", "amount": float(amount), "return_url": return_url,
                                  "cancel_url": cancel_url, "description": description}
        return Checkout(token=token, url=f"{settings.public_api_url}/api/v1/payments/simulator/{token}")

    def fetch_status(self, token: str) -> ProviderStatus:
        c = self._checkouts.get(token)
        if not c:
            raise GatewayError("Paiement inconnu du simulateur.")
        return ProviderStatus(status=c["status"], amount=c["amount"], raw_status=c["status"])

    @classmethod
    def set_status(cls, token: str, status: str, amount: Optional[float] = None) -> dict:
        c = cls._checkouts[token]
        c["status"] = status
        if amount is not None:
            c["amount"] = amount
        return c


def get_gateway():
    """The configured gateway, or None when payments are confirmed manually."""
    provider = settings.payment_provider.lower()
    if provider == "paydunya":
        return PayDunyaGateway()
    if provider == "simulator":
        return SimulatorGateway()
    return None


def gateway_by_name(name: Optional[str]):
    if name == "paydunya":
        return PayDunyaGateway()
    if name == "simulator":
        return SimulatorGateway()
    return None
