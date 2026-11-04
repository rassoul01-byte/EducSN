"""
Database initialisation.

    python seed_educsn.py            -> creates missing tables (safe, keeps data)
    python seed_educsn.py --reset    -> DROPS every table then recreates them.
                                        Refused when EDUCSN_ENV=production.
"""
import os
import sys

from sqlalchemy import inspect, text

from database import engine, Base
import models_educsn  # noqa: F401  (registers the models on Base)


def _add_missing_columns():
    """
    Adds columns declared in the models but absent from existing tables.
    Temporary bridge until Alembic migrations (plan item 1.2): only ADD COLUMN,
    never drops or alters anything.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            present = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                col_type = column.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'))


def init_db():
    """Creates missing tables / columns without touching existing data."""
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def reset_db():
    """Destroys ALL data. Development use only."""
    if os.getenv("EDUCSN_ENV", "development").lower() == "production":
        raise RuntimeError("Réinitialisation interdite en production.")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


# Backward-compatible name used by api/index.py
def seed_db():
    init_db()


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset_db()
        print("Base de données réinitialisée (toutes les données ont été supprimées).")
    else:
        init_db()
        print("Tables vérifiées / créées. Aucune donnée existante n'a été modifiée.")
