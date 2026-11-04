import sys
import os
from sqlalchemy.orm import Session
from database import engine, Base, SessionLocal
import models_educsn as models

def seed_db():
    print("Initializing multi-tenant database schema (Base vierge pour test)...")
    # Drop all tables first to start clean
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    db: Session = SessionLocal()
    try:
        db.commit()
        print("Database initialisée à zéro avec succès (0 établissement, 0 données).")
    except Exception as e:
        db.rollback()
        print(f"Error initializing database: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    seed_db()
