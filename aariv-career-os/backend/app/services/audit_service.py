"""Append-oriented audit logging service."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.governance import AuditLog


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    outcome: str,
    actor_type: str = "user",
    actor_id: str = "system",
    user_id: uuid.UUID | None = None,
    resource_id: str | None = None,
    details: dict | None = None,
    correlation_id: str | None = None,
) -> AuditLog:
    """Persist an immutable-style audit log entry. Never include raw secrets in details."""
    entry = AuditLog(
        user_id=user_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        details=details or {},
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.add(entry)
    return entry
