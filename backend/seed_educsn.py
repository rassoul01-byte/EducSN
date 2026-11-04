"""
Database initialisation (Alembic migrations).

    python seed_educsn.py            -> applies pending migrations (safe, keeps data)
    python seed_educsn.py --reset    -> DROPS every table then re-applies all migrations.
                                        Refused when EDUCSN_ENV=production.

Schema changes are made with Alembic, from the backend folder:
    alembic revision --autogenerate -m "description"   # after editing models_educsn.py
    alembic upgrade head
"""
import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from database import engine, Base
import models_educsn  # noqa: F401  (registers the models on Base)

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
BASELINE_REVISION = "0001"


def _alembic_config() -> Config:
    return Config(os.path.join(BACKEND_DIR, "alembic.ini"))


def _add_missing_columns():
    """
    Legacy bridge for databases created with create_all() before Alembic:
    adds the baseline columns they may lack (ADD COLUMN only, never drops).
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            present = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in present:
                    col_type = column.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'))


def init_db():
    """Brings the schema up to date without touching existing data."""
    cfg = _alembic_config()
    tables = set(inspect(engine).get_table_names())
    if "alembic_version" not in tables and "users" in tables:
        # Database created before migrations existed: align it with the baseline
        # then record it as such, so only the newer migrations are applied.
        _add_missing_columns()
        command.stamp(cfg, BASELINE_REVISION)
    command.upgrade(cfg, "head")


def reset_db():
    """Destroys ALL data. Development use only."""
    if os.getenv("EDUCSN_ENV", "development").lower() == "production":
        raise RuntimeError("Réinitialisation interdite en production.")
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    init_db()


# Backward-compatible name
def seed_db():
    init_db()


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset_db()
        print("Base de données réinitialisée (toutes les données ont été supprimées).")
    else:
        init_db()
        print("Schéma à jour (migrations appliquées). Aucune donnée existante n'a été supprimée.")
