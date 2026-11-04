"""
EducSN API: application assembly only (configuration, middleware, routers, startup).
Business logic lives in services/, request bodies in schemas/, endpoints in routers/.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError

from config import settings
from database import SessionLocal
import models_educsn as models
import security
import seed_educsn
from deps import ROLE_SUPERADMIN
from routers import (
    auth, dashboard, mobile_money, notifications, payments, pedagogy, saas, students, team, whatsapp,
)

logger = logging.getLogger("educsn")


def bootstrap_superadmin():
    """Creates the SaaS super-admin account from environment variables (if set)."""
    email = settings.superadmin_email.strip().lower()
    password = settings.superadmin_password
    if not email or not password:
        logger.warning("SUPERADMIN_EMAIL / SUPERADMIN_PASSWORD absents : aucun compte super-admin créé.")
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
    bootstrap_superadmin()
    _started = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    startup()
    yield


app = FastAPI(title="EDUCSN School Platform API", version="2.2.0", lifespan=lifespan)

# CORS: explicit origins only. Auth uses a Bearer header, so no credentials/cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

# Order matters only for overlapping paths: e.g. /api/notifications/me is
# declared before /api/notifications/{phone} inside routers/notifications.py.
for module in (auth, team, dashboard, students, pedagogy, payments, mobile_money,
               notifications, saas, whatsapp):
    app.include_router(module.router)
