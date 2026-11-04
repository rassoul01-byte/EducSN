"""
Database initialisation.

    python seed_educsn.py            -> creates missing tables (safe, keeps data)
    python seed_educsn.py --reset    -> DROPS every table then recreates them.
                                        Refused when EDUCSN_ENV=production.
"""
import os
import sys

from database import engine, Base
import models_educsn  # noqa: F401  (registers the models on Base)


def init_db():
    """Creates missing tables without touching existing data."""
    Base.metadata.create_all(bind=engine)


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
