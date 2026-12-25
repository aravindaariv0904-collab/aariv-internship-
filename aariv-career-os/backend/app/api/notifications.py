"""Phase 8 — Authenticated Android PWA + Firebase Cloud Messaging Notification API Router."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.notification import (
    DevicePreferencesUpdateRequest,
    DeviceTokenRegisterRequest,
    DeviceTokenResponse,
    NotificationResponse,
    NotificationSystemStatusResponse,
    ProactiveScanResponse,
    TestPushRequest,
)
from app.services.notification_service import (
    delete_device_token,
    emit_notification,
    get_notification_system_status,
    list_device_tokens,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    register_device_token,
    retry_notification_delivery,
    scan_proactive_alerts,
    update_device_preferences,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


@router.get("/status", response_model=NotificationSystemStatusResponse)
def notification_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationSystemStatusResponse:
    return get_notification_system_status(db, user=user)


@router.get("/devices", response_model=list[DeviceTokenResponse])
def get_devices(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeviceTokenResponse]:
    return list_device_tokens(db, user=user)


@router.post("/devices", response_model=DeviceTokenResponse, status_code=status.HTTP_201_CREATED)
def post_device(
    payload: DeviceTokenRegisterRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceTokenResponse:
    return register_device_token(
        db, user=user, payload=payload, correlation_id=_correlation_id(request)
    )


@router.put("/devices/{device_id}/preferences", response_model=DeviceTokenResponse)
def put_device_preferences(
    device_id: uuid.UUID,
    payload: DevicePreferencesUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceTokenResponse:
    return update_device_preferences(
        db,
        user=user,
        device_id=device_id,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.delete("/devices/{device_id}")
def revoke_device(
    device_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return delete_device_token(
        db, user=user, device_id=device_id, correlation_id=_correlation_id(request)
    )


@router.get("", response_model=list[NotificationResponse])
def get_notifications(
    unread_only: bool = Query(default=False),
    notification_type: str | None = Query(default=None),
    delivery_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    return list_notifications(
        db,
        user=user,
        unread_only=unread_only,
        notification_type=notification_type,
        delivery_status=delivery_status,
        limit=limit,
    )


@router.post("/read-all")
def post_read_all(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return mark_all_notifications_read(db, user=user)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def post_read_one(
    notification_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return mark_notification_read(db, user=user, notification_id=notification_id)


@router.post("/{notification_id}/retry", response_model=NotificationResponse)
def post_retry_notification(
    notification_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return retry_notification_delivery(
        db, user=user, notification_id=notification_id, correlation_id=_correlation_id(request)
    )


@router.post("/test-push", response_model=NotificationResponse)
def post_test_push(
    payload: TestPushRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    """Emit a clearly labeled sample test alert to verify lock-screen privacy & FCM delivery."""
    is_sub = payload.event_type == "APPLICATION_SUBMITTED"
    notif = emit_notification(
        db,
        user=user,
        notification_type=payload.event_type,
        title=f"[TEST] {payload.event_type.replace('_', ' ').title()}",
        message=(
            "Diagnostic Android PWA push test. Sensitive recruiter content is always redacted "
            "from lock-screen push payloads."
        ),
        deep_link=payload.deep_link,
        employer_name=payload.employer_name,
        resource_type="system",
        verified_submission=is_sub,
        confirmation_reference="REF-TEST-DIAG01" if is_sub else None,
        is_sample=True,
        correlation_id=_correlation_id(request),
        commit=True,
    )
    return NotificationResponse.model_validate(notif)


@router.post("/scan-deadlines", response_model=ProactiveScanResponse)
def post_scan_proactive(
    request: Request,
    respect_pause_policy: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProactiveScanResponse:
    return scan_proactive_alerts(
        db,
        user=user,
        correlation_id=_correlation_id(request),
        respect_pause_policy=respect_pause_policy,
    )
