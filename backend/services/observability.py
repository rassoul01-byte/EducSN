"""
What the team sees when the application runs: structured logs and error tracking.

The rule everywhere here: the data belongs to children and their families, so nothing
personal leaves the application. Logs carry the route TEMPLATE (never the URL, which may hold
a phone number), and errors carry the exception type and code location (never its message,
which may quote SQL values). The error event is rebuilt from an explicit list of safe fields:
a new field added by a future version of the SDK is dropped, not sent.
"""
import json
import logging
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, Request

from config import settings

request_logger = logging.getLogger("educsn.request")

_LOG_FIELDS = ("request_id", "method", "route", "status", "duration_ms", "error_type", "stack")
_SAFE_EVENT_FIELDS = ("event_id", "timestamp", "level", "platform", "environment", "release",
                      "transaction", "transaction_info")
_SAFE_FRAME_FIELDS = ("filename", "module", "function", "lineno", "in_app")


class JsonFormatter(logging.Formatter):
    """One JSON object per line: searchable in the Vercel logs."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in _LOG_FIELDS:
            if hasattr(record, field):
                entry[field] = getattr(record, field)
        return json.dumps(entry, ensure_ascii=False)


def setup_logging() -> None:
    """JSON logs in production; the readable default format stays in development."""
    if not (settings.is_production or settings.is_serverless):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)


def _safe_stack(exc: BaseException) -> str:
    """File, line and function of each frame, without the exception's message."""
    frames = traceback.extract_tb(exc.__traceback__)
    return " < ".join(f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}:{f.name}" for f in reversed(frames))


def install_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next):
        # Always generated here: a value sent by the client could forge log lines
        request_id = uuid.uuid4().hex[:16]
        started = time.perf_counter()

        def fields(status: int) -> dict:
            route = request.scope.get("route")
            return {
                "request_id": request_id, "method": request.method,
                # The template, e.g. /api/notifications/{phone}; an unknown URL is never copied
                "route": getattr(route, "path", "(inconnue)"), "status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            }

        try:
            response = await call_next(request)
        except Exception as exc:
            request_logger.error("Erreur non gérée", extra={
                **fields(500), "error_type": type(exc).__name__, "stack": _safe_stack(exc),
            })
            raise
        response.headers["X-Request-ID"] = request_id
        level = logging.ERROR if response.status_code >= 500 else logging.INFO
        request_logger.log(level, "Requête", extra=fields(response.status_code))
        return response


def scrub_event(event: dict, hint: Optional[dict] = None) -> dict:
    """Keeps only what locates the bug: exception type and code position."""
    clean = {k: event[k] for k in _SAFE_EVENT_FIELDS if k in event}
    values = []
    for exc in (event.get("exception") or {}).get("values") or []:
        frames = (exc.get("stacktrace") or {}).get("frames") or []
        values.append({
            "type": exc.get("type"),
            "value": "(message masqué)",
            "mechanism": {k: v for k, v in (exc.get("mechanism") or {}).items() if k in ("type", "handled")},
            "stacktrace": {"frames": [{k: f[k] for k in _SAFE_FRAME_FIELDS if k in f} for f in frames]},
        })
    clean["exception"] = {"values": values}
    return clean


def setup_sentry() -> bool:
    """Error tracking, only when SENTRY_DSN is set: otherwise nothing is ever sent anywhere."""
    if not settings.sentry_dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.env,
        release=settings.vercel_git_commit_sha,
        before_send=scrub_event,
        # No personal data: Sentry's default (the deprecated send_default_pii option is left unset)
        include_local_variables=False,
        include_source_context=False,
        max_request_body_size="never",
        max_breadcrumbs=0,          # breadcrumbs would hold SQL statements and log messages
        traces_sample_rate=None,    # errors only
        server_name="",
        default_integrations=True,
        integrations=[
            StarletteIntegration(transaction_style="endpoint"),  # function name, not the URL
            FastApiIntegration(transaction_style="endpoint"),
            LoggingIntegration(level=None, event_level=None),    # log messages never become events
        ],
    )
    return True
