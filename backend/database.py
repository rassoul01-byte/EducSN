from sqlalchemy import create_engine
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


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
