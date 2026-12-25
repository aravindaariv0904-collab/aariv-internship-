"""Pydantic v2 schemas for authorization policies, audit logs, and data control."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AuthorizationPolicyUpdate(BaseModel):
    automation_enabled: bool
    auto_submit_enabled: bool = False
    allowed_opportunity_categories: list[str] = Field(
        default_factory=lambda: ["PAID_REMOTE", "FULLY_FUNDED", "PAID_GOVERNMENT"]
    )
    funding_rules: dict = Field(default_factory=dict)
    allowed_submission_conditions: dict = Field(default_factory=dict)
    exception_rules: list[str] = Field(default_factory=list)


class AuthorizationPolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    policy_version: int
    automation_enabled: bool
    auto_submit_enabled: bool
    allowed_opportunity_categories: list[str]
    funding_rules: dict
    allowed_submission_conditions: dict
    exception_rules: list[str]
    active: bool
    updated_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_type: str
    actor_id: str
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    details: dict
    correlation_id: str
    timestamp: datetime


class AccountDeleteRequest(BaseModel):
    confirm_phrase: str = Field(
        description='Must equal "DELETE MY AARIV CAREER OS DATA" to confirm permanent deletion.'
    )
