"""
EducSN API: application assembly only (configuration, middleware, routers, startup).
Business logic lives in services/, request bodies in schemas/, endpoints in routers/.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError

from config import settings
from database import SessionLocal, enable_row_level_security
import models_educsn as models
import security
import seed_educsn
from deps import ROLE_SUPERADMIN
from services.observability import install_request_logging, setup_logging, setup_sentry
from routers import (
    audit, auth, dashboard, finance, health, mobile_money, notifications, online_payments, payments, pedagogy,
    personal_data, report_cards,
    saas, students,
    subscriptions, team, timetable,
    whatsapp,
)

setup_logging()
setup_sentry()  # does nothing without SENTRY_DSN
logger = logging.getLogger("educsn")


def bootstrap_superadmin():
    """Creates the SaaS super-admin account from environment variables (if set)."""
    email = settings.superadmin_email.strip().lower()
    password = settings.superadmin_password
    if not email or not password:
        logger.warning("SUPERADMIN_EMAIL / SUPERADMIN_PASSWORD absents : aucun compte super-admin créé.")
        return
    if len(password) < 12 or password.isalpha() or password.isdigit():
        logger.error("SUPERADMIN_PASSWORD trop faible (12 caractères minimum, lettres et chiffres) : compte non créé.")
        return
    db = SessionLocal()
    try:
        if not db.query(models.User).filter(models.User.email == email).first():
            db.add(models.User(
                email=email,
                password_hash=security.hash_password(password),
                full_name="Super Admin EducSN",
                phone=None,  # the SaaS inbox is keyed by SAAS_ADMIN_PHONE, not by this account
                role=ROLE_SUPERADMIN,
                school_id=None,
            ))
            db.commit()
            logger.info("Compte super-admin créé pour %s", email)
    except IntegrityError:
        db.rollback()  # created concurrently by another instance
    finally:
        db.close()


_started = False


def startup():
    """Applies pending migrations and creates the super-admin. Idempotent and cheap
    once done; also called explicitly on Vercel where ASGI lifespan may not run."""
    global _started
    if _started:
        return
    seed_educsn.init_db()  # Alembic migrations, never drops data
    enable_row_level_security()
    bootstrap_superadmin()
    _started = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    startup()
    yield


# Interactive API docs are only exposed outside production.
_docs = {} if not settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="EDUCSN School Platform API", version="2.3.0", lifespan=lifespan, **_docs)

_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Security headers on every API response (JSON only: nothing may be framed or executed)."""
    response = await call_next(request)
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("X-Frame-Options", "DENY")
    headers.setdefault("Referrer-Policy", "no-referrer")
    headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if not request.url.path.startswith(_DOCS_PATHS):
        headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        headers.setdefault("Cache-Control", "no-store")  # API data is personal: never cache it
    if settings.is_production:
        headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


install_request_logging(app)

# CORS: explicit origins only. Calls carry a Bearer header; the only cookie is the HttpOnly
# refresh cookie, limited to /api/v1/auth and SameSite=Strict.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,  # the refresh cookie (explicit origins only, never '*')
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Total-Count", "X-Second-Factor"],
)

# Order matters only for overlapping paths: e.g. /api/notifications/me is
# declared before /api/notifications/{phone} inside routers/notifications.py.
for module in (health, auth, team, dashboard, personal_data, students, pedagogy, payments, mobile_money,
               notifications, saas, whatsapp, audit, report_cards, finance, online_payments, timetable, subscriptions):
    app.include_router(module.router)
