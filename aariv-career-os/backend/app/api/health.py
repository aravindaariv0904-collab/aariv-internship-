"""Liveness (`/health`, `/health/live`) and PostgreSQL/pgvector readiness (`/health/ready`) endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.dashboard import HealthResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
@router.get("/live", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Lightweight liveness probe (no external dependency calls, no secret disclosure)."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check(db: Session = Depends(get_db)) -> ReadinessResponse:
    """Verify PostgreSQL connectivity and pgvector readiness without leaking internal secrets."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        pgvector_row = db.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        ).first()
        alembic_row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        ) from exc

    # Avoid exposing internal schema migration revision on unauthenticated public endpoint in prod
    exposed_revision = (
        None if settings.app_env == "production" else (alembic_row[0] if alembic_row else None)
    )
    return ReadinessResponse(
        status="ready",
        database_connected=True,
        pgvector_available=bool(pgvector_row),
        alembic_revision=exposed_revision,
        timestamp=datetime.now(UTC),
    )
