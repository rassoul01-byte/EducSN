"""Public health check for an uptime monitor: says whether the API reaches its database, nothing more."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import DATABASE_URL, row_level_security_active, get_platform_db

router = APIRouter(tags=["Exploitation"])


def _check_database(db: Session) -> None:
    db.execute(text("SELECT 1"))


@router.get("/api/health")
def health(db: Session = Depends(get_platform_db)):
    try:
        _check_database(db)
    except Exception:  # the reason may quote the connection string: it stays out of the answer
        return JSONResponse(status_code=503, content={"status": "error", "database": "error"})
    # "inactive" on PostgreSQL = the isolation between schools in the database is off: to fix at once
    isolation = "active" if row_level_security_active() else ("inactive" if DATABASE_URL.startswith("postgresql") else "n/a")
    return {"status": "ok", "database": "ok", "isolation": isolation}
