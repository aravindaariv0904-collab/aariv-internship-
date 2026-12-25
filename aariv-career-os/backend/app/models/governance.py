"""Audit logs, automation jobs, and authorization policies ORM models."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_user_ts", "user_id", "timestamp"),
        Index("ix_audit_logs_correlation", "correlation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class AutomationJob(Base):
    __tablename__ = "automation_jobs"
    __table_args__ = (Index("ix_automation_jobs_type_status", "job_type", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="SCHEDULED")
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class AuthorizationPolicy(Base):
    __tablename__ = "authorization_policies"
    __table_args__ = (
        UniqueConstraint("user_id", "policy_version", name="uq_auth_policy_user_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    automation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_submit_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allowed_opportunity_categories: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: ["PAID_REMOTE", "FULLY_FUNDED", "PAID_GOVERNMENT"],
    )
    funding_rules: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {
            "exclude_unpaid_government": True,
            "require_approval_partial_funding": True,
            "require_approval_unfunded_travel": True,
            "allow_paid_india_onsite_if_preferred": True,
        },
    )
    allowed_submission_conditions: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {
            "require_verified_employer": True,
            "require_verified_application_url": True,
            "require_eligibility_pass": True,
            "require_approved_resume": True,
            "require_verified_answers": True,
            "require_portal_automation_permitted": True,
        },
    )
    exception_rules: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: [
            "CAPTCHA",
            "MFA",
            "LEGAL_DECLARATION",
            "ELECTRONIC_SIGNATURE",
            "UNKNOWN_QUESTION",
            "PARTIAL_FUNDING",
            "UNFUNDED_TRAVEL",
        ],
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    user = relationship("User", back_populates="authorization_policies")
