import logging
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

from config import settings

DATABASE_URL = settings.sqlalchemy_url
IS_SERVERLESS = settings.is_serverless

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
elif IS_SERVERLESS:
    # Each Vercel instance is short-lived: no local pool, connections go through
    # Supabase's pooler (Supavisor, port 6543) which does the pooling.
    engine = create_engine(DATABASE_URL, poolclass=NullPool)
else:
    # No silent fallback to SQLite: if the configured database is unreachable the
    # application must fail loudly instead of writing client data to a local file.
    engine = create_engine(
        DATABASE_URL,
        pool_size=10,
        max_overflow=20,
        pool_recycle=1800,
        pool_pre_ping=True,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# --------------------------------------------------------------------------- #
# Isolation between schools inside the database (PostgreSQL row-level security,
# migration 0012). Every transaction runs under the role educsn_app, which cannot
# bypass the policies, with app.tenant = the school of the request, or "*" for the
# whole platform (login, scheduled jobs, super-admin). SET LOCAL is used rather than
# session settings because Supabase's transaction pooler shares server connections.
# --------------------------------------------------------------------------- #
APP_ROLE = "educsn_app"
PLATFORM = "*"
# Matches no school: a request sees nothing until it says whose data it works on. A route that
# forgets to authenticate, or to say it works for the whole platform, then reads nothing at all.
NO_TENANT = ""
_rls = {"enabled": False}
logger = logging.getLogger("educsn.database")


def enable_row_level_security() -> bool:
    """Turns the database isolation on once the migration created the role and the policies."""
    if not DATABASE_URL.startswith("postgresql") or not settings.row_level_security:
        _rls["enabled"] = False
        return False
    with engine.connect() as conn:
        ready = conn.execute(text(
            "SELECT pg_has_role(current_user, :role, 'MEMBER') "
            "AND EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'tenant_isolation' AND tablename = 'students')"
        ), {"role": APP_ROLE}).scalar() if conn.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": APP_ROLE}).first() else False
    _rls["enabled"] = bool(ready)
    if not ready:
        logger.error("Isolation par école dans la base INACTIVE : rôle %s ou politiques absents.", APP_ROLE)
    return _rls["enabled"]


def row_level_security_active() -> bool:
    return _rls["enabled"]


@event.listens_for(SessionLocal, "after_begin")
def _apply_tenant(session, transaction, connection):
    if _rls["enabled"]:
        connection.exec_driver_sql(f"SET LOCAL ROLE {APP_ROLE}")
        connection.execute(text("SELECT set_config('app.tenant', :t, true)"),
                           {"t": session.info.get("tenant", PLATFORM)})


def set_tenant(db, tenant: str) -> None:
    """From now on this session only reaches the rows of this school ("*": every school)."""
    db.info["tenant"] = tenant
    if _rls["enabled"] and db.in_transaction():
        db.execute(text("SELECT set_config('app.tenant', :t, true)"), {"t": tenant})


@contextmanager
def platform_scope(db):
    """For the few checks that must see every school (e.g. a phone number already used anywhere)."""
    previous = db.info.get("tenant", PLATFORM)
    set_tenant(db, PLATFORM)
    try:
        yield db
    finally:
        set_tenant(db, previous)


def get_db():
    """Session of an authenticated route: closed until deps.get_current_user opens it on the
    user's school (or on the whole platform for the super-admin)."""
    db = SessionLocal()
    db.info["tenant"] = NO_TENANT
    try:
        yield db
    finally:
        db.close()


def get_platform_db():
    """Session of the few routes that work before any login or for every school: sign-in,
    registration, payment provider notifications, scheduled jobs, health check."""
    db = SessionLocal()
    db.info["tenant"] = PLATFORM
    try:
        yield db
    finally:
        db.close()
