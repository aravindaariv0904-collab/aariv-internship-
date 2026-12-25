"""Pydantic v2 schemas for Phase 4 Automation Orchestration API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DiscoveryRunRequest(BaseModel):
    mode: Literal["fixture_safe", "registered_sources"] = "fixture_safe"
    max_items: int = Field(default=10, ge=1, le=50)
    require_confirmed_cgpa: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)
    max_retries: int = Field(default=2, ge=0, le=5)
    timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)


class AnalyzeOpportunityRequest(BaseModel):
    require_confirmed_cgpa: bool = False


class AutomationJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    job_type: str
    status: str
    scheduled_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    retry_count: int
    error_code: str | None
    summary: dict
