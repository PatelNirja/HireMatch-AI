from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.schemas.api_schema import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/", summary="Application welcome message")
def read_root() -> dict[str, str]:
    """Return a welcome message and documentation link."""
    return {
        "message": "Welcome to HireMatch AI — HR Resume Screening & Ranking API",
        "docs": "/docs",
        "redoc": "/redoc",
    }


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Backend health status",
)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify API and SQLite database connectivity."""
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    return HealthResponse(
        status="ok" if db_status == "connected" else "degraded",
        service="HireMatch AI",
        database=db_status,
    )

