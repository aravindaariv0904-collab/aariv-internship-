"""Agent 9 — Notification Agent (Strict Read-Only Authorization Boundary).

Responsibilities:
- Emit lock-screen-safe Android PWA / FCM notifications via `notification_service`.
- NEVER mutate `AuthorizationPolicy`, application submission state, or outbound Gmail settings.
- Enforce verified-submission proof before allowing `APPLICATION_SUBMITTED` alerts.
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.notification import NotificationEventType
from app.services.notification_service import emit_notification


class NotificationAgentInput(BaseModel):
    notification_type: NotificationEventType
    title: str = Field(min_length=1, max_length=255)
    message: str = Field(min_length=1, max_length=2000)
    deep_link: str = "/notifications"
    employer_name: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    verified_submission: bool = False
    confirmation_reference: str | None = None
    is_sample: bool = False


class NotificationAgentOutput(BaseModel):
    notification_id: uuid.UUID
    delivery_status: str
    push_title: str
    push_body: str
    deep_link: str
    lock_screen_privacy_enforced: Literal[True] = True
    authorization_mutated: Literal[False] = False


def run_notification_agent(
    db: Session,
    *,
    user: User,
    payload: NotificationAgentInput,
    correlation_id: str = "agent",
) -> NotificationAgentOutput:
    """Execute Agent 9 safely without any permission to alter application authorization."""
    notif = emit_notification(
        db,
        user=user,
        notification_type=payload.notification_type,
        title=payload.title,
        message=payload.message,
        deep_link=payload.deep_link,
        employer_name=payload.employer_name,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        verified_submission=payload.verified_submission,
        confirmation_reference=payload.confirmation_reference,
        is_sample=payload.is_sample,
        correlation_id=correlation_id,
        commit=True,
    )
    return NotificationAgentOutput(
        notification_id=notif.id,
        delivery_status=notif.delivery_status,
        push_title=notif.push_title or "",
        push_body=notif.push_body or "",
        deep_link=notif.deep_link or "/notifications",
    )
