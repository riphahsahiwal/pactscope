"""Liveness and readiness endpoints (API.md section 5).

Both return safe status only: no secret, no contract text, no internal
detail. ``/ready`` checks the database; it returns 503 when the database
is unreachable.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db

router = APIRouter()


@router.get("/health")
def health() -> dict:
    """Liveness: the process is up. Does not touch the database."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


@router.get("/ready", response_model=None)
def ready(db: Session = Depends(get_db)) -> dict | JSONResponse:
    """Readiness: the process is up and the database answers."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}
