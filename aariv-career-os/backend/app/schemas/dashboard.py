"""Pydantic v2 schemas for dashboard overview and health reporting."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.governance import AuditLogResponse


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    status: str
    database_connected: bool
    pgvector_available: bool
    alembic_revision: str | None
    timestamp: datetime


class DashboardMetrics(BaseModel):
    total_opportunities: int
    verified_opportunities: int
    eligible_opportunities: int
    applications_submitted: int
    applications_awaiting_response: int
    interviews: int
    offers: int
    rejections: int
    upcoming_deadlines_7d: int


class AutomationHealthSummary(BaseModel):
    automation_enabled: bool
    auto_submit_enabled: bool
    last_successful_discovery_at: datetime | None
    failed_jobs_count: int
    active_retry_jobs_count: int
    free_tier_notice: str


class DashboardSummaryResponse(BaseModel):
    metrics: DashboardMetrics
    automation: AutomationHealthSummary
    profile_version: int | None
    cgpa_last_confirmed_at: datetime | None
    recent_activity: list[AuditLogResponse]
