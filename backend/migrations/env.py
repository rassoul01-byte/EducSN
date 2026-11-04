"""
Alembic environment.

The target database is the application's engine (DATABASE_URL). On PostgreSQL
a transaction-level advisory lock serialises concurrent runs, so several
serverless instances starting at once cannot apply the same migration twice.
It works through Supabase's transaction pooler as well.
"""
import os
import sys

from alembic import context
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import engine, Base  # noqa: E402
import models_educsn  # noqa: E402,F401  (registers the models)

target_metadata = Base.metadata
MIGRATION_LOCK_ID = 727001  # arbitrary, constant


def run_migrations_offline() -> None:
    context.configure(
        url=str(engine.url),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # SQLite-compatible ALTER TABLE
            compare_type=True,
        )
        with context.begin_transaction():
            if connection.dialect.name == "postgresql":
                connection.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": MIGRATION_LOCK_ID})
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
