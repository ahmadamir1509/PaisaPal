"""Health-check endpoint used to verify frontend <-> backend <-> database communication."""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel

from config.settings import get_settings
from database.db import EXPECTED_TABLES, database_status

router = APIRouter(tags=["System"])
logger = logging.getLogger(__name__)


class DatabaseHealth(BaseModel):
    connected: bool
    schema_version: int | None = None
    tables: int = 0
    expected_tables: int = len(EXPECTED_TABLES)
    missing_tables: list[str] = []


class HealthResponse(BaseModel):
    status: str  # "ok" or "degraded"
    app: str
    version: str
    environment: str
    server_time: datetime
    gemini_configured: bool  # True/False only; the key itself is never returned
    database: DatabaseHealth


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    try:
        db = DatabaseHealth(**database_status())
    except Exception:  # report, never crash the health check
        logger.exception("Database health check failed")
        db = DatabaseHealth(connected=False)

    healthy = db.connected and not db.missing_tables
    return HealthResponse(
        status="ok" if healthy else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        server_time=datetime.now(timezone.utc),
        gemini_configured=settings.gemini_configured,
        database=db,
    )
