"""Phase 8 — Android PWA + Firebase Cloud Messaging (FCM HTTP v1) Notification Service.

Core security & product invariants:
1. Lock-screen privacy: Push payloads NEVER expose sensitive recruiter email content,
   sender addresses, phone numbers, tokens, or raw drafts.
2. Verified submission gate: APPLICATION_SUBMITTED notifications are strictly rejected
   unless `verified_submission=True` and a non-empty `confirmation_reference` are provided.
3. Read-only authorization boundary: This service NEVER modifies AuthorizationPolicy,
   submission permissions, or application workflow states.
4. Safe deep links: Only allowlisted internal relative dashboard paths starting with `/`
   are permitted (blocks open redirects & javascript: URLs).
5. Honest free-tier degradation: When FCM credentials are unconfigured or delivery fails,
   notifications are stored durably in PostgreSQL with transparent status & error diagnostics.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assessment import EligibilityAssessment
from app.models.governance import AuthorizationPolicy
from app.models.integration import DeviceToken, Notification
from app.models.opportunity import Opportunity
from app.models.user import User
from app.schemas.notification import (
    DevicePreferencesUpdateRequest,
    DeviceTokenRegisterRequest,
    DeviceTokenResponse,
    NotificationEventType,
    NotificationPreferences,
    NotificationResponse,
    NotificationSystemStatusResponse,
    ProactiveScanResponse,
)
from app.services.audit_service import record_audit_event

logger = logging.getLogger(__name__)

ALLOWED_DEEP_LINK_PREFIXES = (
    "/",
    "/opportunities",
    "/applications",
    "/inbox",
    "/resumes",
    "/funding",
    "/profile",
    "/automation",
    "/notifications",
    "/settings",
)

EVENT_TO_PREF_KEY: dict[str, str] = {
    "NEW_OPPORTUNITY": "new_opportunity",
    "APPLICATION_SUBMITTED": "application_submitted",
    "ACTION_REQUIRED": "action_required",
    "APPROVAL_REQUIRED": "approval_required",
    "RECRUITER_REPLY": "recruiter_reply",
    "INTERVIEW_INVITATION": "interview_invitation",
    "ASSESSMENT_INVITE": "assessment_invite",
    "OFFER_SELECTION": "offer_selection",
    "DEADLINE_REMINDER": "deadline_reminder",
    "AUTOMATION_ERROR": "automation_error",
}

SENSITIVE_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SENSITIVE_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
SENSITIVE_SECRET_RE = re.compile(
    r"(bearer\s+\S+|ya29\.\S+|otp\s*[:=]?\s*\d{4,8}|password\s*[:=]?\s*\S+)",
    re.IGNORECASE,
)

FCM_OAUTH_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"


def mask_fcm_token(raw_token: str) -> str:
    """Create a non-secret display fingerprint so raw FCM tokens are never returned via API."""
    cleaned = raw_token.strip()
    digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:8]
    tail = cleaned[-4:] if len(cleaned) >= 4 else "****"
    return f"fcm_{digest}...{tail}"


def validate_deep_link(deep_link: str | None) -> str:
    """Allow only safe relative internal dashboard routes; block open redirects & XSS schemes."""
    if not deep_link:
        return "/notifications"
    candidate = deep_link.strip()
    if (
        not candidate.startswith("/")
        or candidate.startswith("//")
        or "\n" in candidate
        or "\r" in candidate
        or "\\" in candidate
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deep link must be a safe internal relative dashboard path starting with '/'.",
        )
    parsed = urlparse(candidate)
    if parsed.scheme or parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="External URLs are not permitted as notification deep links.",
        )
    path = parsed.path or "/"
    if path == "/":
        return candidate
    if not any(
        path == prefix or path.startswith(f"{prefix}/")
        for prefix in ALLOWED_DEEP_LINK_PREFIXES
        if prefix != "/"
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported dashboard deep link path '{path}'.",
        )
    return candidate


def _scrub_lock_screen_text(text: str, *, max_len: int) -> str:
    cleaned = SENSITIVE_EMAIL_RE.sub("[redacted]", text or "")
    cleaned = SENSITIVE_URL_RE.sub("[link]", cleaned)
    cleaned = SENSITIVE_SECRET_RE.sub("[redacted]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3].rstrip() + "..."
    return cleaned


def build_lock_screen_safe_push(
    *,
    notification_type: str,
    employer_name: str | None = None,
    redact_employer: bool = True,
    is_sample: bool = False,
) -> tuple[str, str]:
    """Generate a strict lock-screen-safe (push_title, push_body) pair.

    NEVER includes raw recruiter email bodies, sender email addresses, private notes,
    salary figures, or secret tokens.
    """
    sample_prefix = "[SAMPLE] " if is_sample else ""
    safe_employer = (
        _scrub_lock_screen_text(employer_name, max_len=48)
        if employer_name and not redact_employer
        else None
    )

    templates: dict[str, tuple[str, str]] = {
        "INTERVIEW_INVITATION": (
            f"{sample_prefix}Interview Alert",
            (
                f"New interview invitation from {safe_employer}. Open AARIV Career OS to review."
                if safe_employer
                else "New interview invitation received. Open AARIV Career OS to review details."
            ),
        ),
        "ASSESSMENT_INVITE": (
            f"{sample_prefix}Assessment Invitation",
            (
                f"Technical assessment received from {safe_employer}. Open AARIV Career OS."
                if safe_employer
                else "New technical assessment invitation. Open AARIV Career OS to view deadline."
            ),
        ),
        "OFFER_SELECTION": (
            f"{sample_prefix}Application Update",
            "Important selection update received. Sign in to AARIV Career OS to review.",
        ),
        "RECRUITER_REPLY": (
            f"{sample_prefix}Recruiter Message",
            "New recruiter message classified in your inbox. Open AARIV Career OS to inspect.",
        ),
        "APPLICATION_SUBMITTED": (
            f"{sample_prefix}Submission Verified",
            (
                f"Application verified for {safe_employer}. Open dashboard for confirmation evidence."
                if safe_employer
                else "Application submission verified. Open AARIV Career OS to view confirmation."
            ),
        ),
        "APPROVAL_REQUIRED": (
            f"{sample_prefix}Approval Required",
            "An internship requires your explicit approval before proceeding. Open AARIV Career OS.",
        ),
        "ACTION_REQUIRED": (
            f"{sample_prefix}Action Required",
            "An application needs manual input or review. Open AARIV Career OS to continue.",
        ),
        "NEW_OPPORTUNITY": (
            f"{sample_prefix}New Qualifying Internship",
            "A new verified internship matching your criteria was discovered. Open Opportunities.",
        ),
        "DEADLINE_REMINDER": (
            f"{sample_prefix}Deadline Approaching",
            "An internship application deadline is approaching soon. Open AARIV Career OS.",
        ),
        "AUTOMATION_ERROR": (
            f"{sample_prefix}Automation Notice",
            "A background workflow paused or encountered an error. Check Automation Center.",
        ),
    }

    title, body = templates.get(
        notification_type,
        (
            f"{sample_prefix}AARIV Career OS Update",
            "New activity in your career dashboard. Open AARIV Career OS to view.",
        ),
    )
    return _scrub_lock_screen_text(title, max_len=140), _scrub_lock_screen_text(body, max_len=220)


def _is_fcm_configured() -> tuple[bool, str, Path | None]:
    settings = get_settings()
    project_id = settings.fcm_project_id.strip()
    sa_path_str = settings.fcm_service_account_path.strip()
    if not project_id or not sa_path_str:
        return False, project_id, None
    sa_path = Path(sa_path_str).expanduser()
    if not sa_path.is_file():
        return False, project_id, None
    return True, project_id, sa_path


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _mint_fcm_oauth_access_token(sa_path: Path) -> str:
    """Exchange a Firebase service account private key for an FCM HTTP v1 OAuth2 Bearer token."""
    sa_info = json.loads(sa_path.read_text(encoding="utf-8"))
    client_email = sa_info["client_email"]
    private_key_pem = sa_info["private_key"].encode("utf-8")
    token_uri = sa_info.get("token_uri") or GOOGLE_TOKEN_URI

    now = int(time.time())
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode("utf-8"))
    claims = _b64url(
        json.dumps(
            {
                "iss": client_email,
                "scope": FCM_OAUTH_SCOPE,
                "aud": token_uri,
                "iat": now,
                "exp": now + 3600,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header}.{claims}".encode("ascii")
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())  # type: ignore[union-attr]
    assertion = f"{header}.{claims}.{_b64url(signature)}"

    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            token_uri,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
        resp.raise_for_status()
        return str(resp.json()["access_token"])


def _send_fcm_http_v1_message(
    *,
    project_id: str,
    access_token: str,
    fcm_token: str,
    push_title: str,
    push_body: str,
    deep_link: str,
    notification_id: uuid.UUID,
    notification_type: str,
) -> tuple[bool, str | None, str | None, bool]:
    """Send a single lock-screen-safe FCM HTTP v1 WebPush/Android message.

    Returns: (success, provider_message_id, error_text, token_is_unregistered)
    """
    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    payload = {
        "message": {
            "token": fcm_token,
            "notification": {
                "title": push_title,
                "body": push_body,
            },
            "data": {
                "notification_id": str(notification_id),
                "notification_type": notification_type,
                "deep_link": deep_link,
                "lock_screen_safe": "true",
            },
            "webpush": {
                "headers": {"Urgency": "high"},
                "notification": {
                    "title": push_title,
                    "body": push_body,
                    "icon": "/icon-192.svg",
                    "badge": "/icon-192.svg",
                    "tag": f"aariv-{notification_type.lower()}",
                },
                "fcm_options": {"link": deep_link},
            },
        }
    }

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        return False, None, f"FCM network error: {type(exc).__name__}", False

    if resp.status_code == 200:
        data = resp.json()
        return True, str(data.get("name") or "fcm-delivered"), None, False

    err_text = f"FCM HTTP {resp.status_code}"
    unregistered = resp.status_code == 404
    try:
        err_json = resp.json().get("error", {})
        err_msg = err_json.get("message") or err_json.get("status") or ""
        if err_msg:
            err_text = f"FCM HTTP {resp.status_code}: {err_msg}"
        details = json.dumps(err_json).upper()
        if "UNREGISTERED" in details or "INVALID_ARGUMENT" in details:
            unregistered = True
    except Exception:  # noqa: BLE001
        logger.debug("Non-JSON FCM error body returned with status %s", resp.status_code)

    return False, None, err_text[:500], unregistered


# --- Public Service Functions ---


def get_notification_system_status(
    db: Session, *, user: User
) -> NotificationSystemStatusResponse:
    settings = get_settings()
    fcm_ok, _, _ = _is_fcm_configured()

    active_devices = (
        db.scalar(
            select(func.count(DeviceToken.id)).where(
                DeviceToken.user_id == user.id, DeviceToken.active.is_(True)
            )
        )
        or 0
    )
    unread_count = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id, Notification.read_at.is_(None)
            )
        )
        or 0
    )
    failed_count = (
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.delivery_status.in_(["FAILED", "PARTIAL_FAILURE"]),
            )
        )
        or 0
    )

    return NotificationSystemStatusResponse(
        fcm_configured=fcm_ok,
        vapid_public_key_configured=bool(settings.fcm_vapid_public_key.strip()),
        fcm_project_id_configured=bool(settings.fcm_project_id.strip()),
        active_devices_count=int(active_devices),
        unread_count=int(unread_count),
        failed_count=int(failed_count),
    )


def register_device_token(
    db: Session,
    *,
    user: User,
    payload: DeviceTokenRegisterRequest,
    correlation_id: str,
) -> DeviceTokenResponse:
    token_clean = payload.fcm_token.strip()
    fingerprint = mask_fcm_token(token_clean)
    prefs_dict = payload.preferences.model_dump()

    existing = db.scalar(select(DeviceToken).where(DeviceToken.fcm_token == token_clean))
    if existing:
        if existing.user_id != user.id:
            record_audit_event(
                db,
                action="notification.device_hijack_blocked",
                resource_type="device_token",
                resource_id=str(existing.id),
                outcome="DENIED",
                actor_type="user",
                actor_id=str(user.id),
                user_id=user.id,
                details={"token_fingerprint": fingerprint},
                correlation_id=correlation_id,
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This device token is already registered to another account.",
            )
        existing.platform = payload.platform
        existing.device_label = payload.device_label or existing.device_label
        existing.token_fingerprint = fingerprint
        existing.active = True
        existing.preferences = prefs_dict
        existing.last_error = None
        device = existing
    else:
        device = DeviceToken(
            user_id=user.id,
            platform=payload.platform,
            fcm_token=token_clean,
            token_fingerprint=fingerprint,
            device_label=payload.device_label or "Android Chrome PWA",
            active=True,
            preferences=prefs_dict,
        )
        db.add(device)
        db.flush()

    record_audit_event(
        db,
        action="notification.device_registered",
        resource_type="device_token",
        resource_id=str(device.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "platform": device.platform,
            "token_fingerprint": device.token_fingerprint,
            "device_label": device.device_label,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(device)
    return DeviceTokenResponse.model_validate(device)


def list_device_tokens(db: Session, *, user: User) -> list[DeviceTokenResponse]:
    rows = list(
        db.scalars(
            select(DeviceToken)
            .where(DeviceToken.user_id == user.id)
            .order_by(desc(DeviceToken.updated_at))
        ).all()
    )
    return [DeviceTokenResponse.model_validate(r) for r in rows]


def update_device_preferences(
    db: Session,
    *,
    user: User,
    device_id: uuid.UUID,
    payload: DevicePreferencesUpdateRequest,
    correlation_id: str,
) -> DeviceTokenResponse:
    device = db.scalar(
        select(DeviceToken).where(DeviceToken.id == device_id, DeviceToken.user_id == user.id)
    )
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Registered device not found."
        )

    device.preferences = payload.preferences.model_dump()
    if payload.device_label is not None:
        device.device_label = payload.device_label
    if payload.active is not None:
        device.active = payload.active

    record_audit_event(
        db,
        action="notification.preferences_updated",
        resource_type="device_token",
        resource_id=str(device.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"active": device.active, "preferences": device.preferences},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(device)
    return DeviceTokenResponse.model_validate(device)


def delete_device_token(
    db: Session, *, user: User, device_id: uuid.UUID, correlation_id: str
) -> dict[str, str]:
    device = db.scalar(
        select(DeviceToken).where(DeviceToken.id == device_id, DeviceToken.user_id == user.id)
    )
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Registered device not found."
        )

    fingerprint = device.token_fingerprint
    db.delete(device)
    record_audit_event(
        db,
        action="notification.device_revoked",
        resource_type="device_token",
        resource_id=str(device_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"token_fingerprint": fingerprint},
        correlation_id=correlation_id,
    )
    db.commit()
    return {"message": "Device token revoked and removed."}


MAX_NOTIFICATION_RETRIES = 5


def _in_quiet_hours(prefs: dict, now_utc: datetime) -> bool:
    if not bool(prefs.get("quiet_hours_enabled", False)):
        return False
    start_h = int(prefs.get("quiet_hours_start_utc", 22))
    end_h = int(prefs.get("quiet_hours_end_utc", 7))
    cur_h = now_utc.hour
    if start_h == end_h:
        return False
    if start_h < end_h:
        return start_h <= cur_h < end_h
    return cur_h >= start_h or cur_h < end_h


def _dispatch_to_user_devices(
    db: Session,
    *,
    user: User,
    notif: Notification,
    employer_name: str | None = None,
) -> None:
    """Attempt FCM HTTP v1 push to eligible active devices without altering auth/policy."""
    active_devices = list(
        db.scalars(
            select(DeviceToken).where(
                DeviceToken.user_id == user.id, DeviceToken.active.is_(True)
            )
        ).all()
    )

    if not active_devices:
        notif.delivery_status = "NO_ACTIVE_DEVICE"
        notif.last_delivery_error = (
            "No active Android PWA device registered; stored in dashboard notification history."
        )
        return

    pref_key = EVENT_TO_PREF_KEY.get(notif.notification_type)
    now_utc = datetime.now(UTC)
    eligible_devices: list[DeviceToken] = []
    skipped_quiet = False
    for dev in active_devices:
        prefs = dev.preferences or NotificationPreferences().model_dump()
        if pref_key is not None and not bool(prefs.get(pref_key, True)):
            continue
        if _in_quiet_hours(prefs, now_utc):
            skipped_quiet = True
            continue
        eligible_devices.append(dev)

    if not eligible_devices:
        notif.delivery_status = "SKIPPED_BY_PREFERENCE"
        notif.last_delivery_error = (
            "Deferred during configured quiet hours." if skipped_quiet else None
        )
        return

    # Respect strictest lock_screen_redact_employer across eligible devices
    redact_employer = any(
        bool((d.preferences or {}).get("lock_screen_redact_employer", True))
        for d in eligible_devices
    )
    push_title, push_body = build_lock_screen_safe_push(
        notification_type=notif.notification_type,
        employer_name=employer_name,
        redact_employer=redact_employer,
        is_sample=notif.is_sample,
    )
    notif.push_title = push_title
    notif.push_body = push_body

    fcm_ok, project_id, sa_path = _is_fcm_configured()
    if not fcm_ok or sa_path is None:
        notif.delivery_status = "LOGGED_LOCAL_ONLY"
        notif.last_delivery_error = (
            "FCM server credentials not configured in .env; stored in PostgreSQL notification "
            "history only. See docs/FIREBASE_FCM_SETUP.md."
        )
        return

    notif.delivery_attempts += 1
    try:
        access_token = _mint_fcm_oauth_access_token(sa_path)
    except Exception as exc:  # noqa: BLE001
        notif.delivery_status = "FAILED"
        notif.last_delivery_error = f"Failed to mint FCM OAuth token: {type(exc).__name__}"
        return

    delivered_ids: list[str] = []
    errors: list[str] = []
    now = datetime.now(UTC)

    for dev in eligible_devices:
        ok, msg_id, err, unregistered = _send_fcm_http_v1_message(
            project_id=project_id,
            access_token=access_token,
            fcm_token=dev.fcm_token,
            push_title=push_title,
            push_body=push_body,
            deep_link=notif.deep_link or "/notifications",
            notification_id=notif.id,
            notification_type=notif.notification_type,
        )
        if ok:
            dev.last_used_at = now
            dev.last_error = None
            if msg_id:
                delivered_ids.append(msg_id)
        else:
            dev.last_error = err
            if unregistered:
                dev.active = False
            if err:
                errors.append(f"{dev.token_fingerprint}: {err}")

    if delivered_ids and not errors:
        notif.delivery_status = "DELIVERED"
        notif.provider_message_id = delivered_ids[0]
        notif.sent_at = now
        notif.last_delivery_error = None
    elif delivered_ids and errors:
        notif.delivery_status = "PARTIAL_FAILURE"
        notif.provider_message_id = delivered_ids[0]
        notif.sent_at = now
        notif.last_delivery_error = "; ".join(errors)[:500]
    else:
        notif.delivery_status = "FAILED"
        notif.last_delivery_error = "; ".join(errors)[:500] or "FCM push delivery failed."


def emit_notification(
    db: Session,
    *,
    user: User,
    notification_type: NotificationEventType,
    title: str,
    message: str,
    deep_link: str = "/notifications",
    employer_name: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    verified_submission: bool = False,
    confirmation_reference: str | None = None,
    is_sample: bool = False,
    correlation_id: str = "system",
    commit: bool = True,
) -> Notification:
    """Persist a notification and dispatch lock-screen-safe FCM push to registered Android PWAs.

    HARD GUARD: APPLICATION_SUBMITTED requires verified_submission=True + confirmation_reference.
    """
    if notification_type == "APPLICATION_SUBMITTED" and (
        not verified_submission or not (confirmation_reference and confirmation_reference.strip())
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Submission confirmation notifications require verified_submission=True and a "
                "confirmed reference code. Clicking Submit alone is not proof of submission."
            ),
        )

    safe_link = validate_deep_link(deep_link)
    push_title, push_body = build_lock_screen_safe_push(
        notification_type=notification_type,
        employer_name=employer_name,
        redact_employer=True,
        is_sample=is_sample,
    )

    notif = Notification(
        user_id=user.id,
        notification_type=notification_type,
        title=title.strip()[:255],
        message=message.strip(),
        push_title=push_title,
        push_body=push_body,
        deep_link=safe_link,
        resource_type=resource_type,
        resource_id=resource_id,
        delivery_status="PENDING",
        is_sample=is_sample,
    )
    db.add(notif)
    db.flush()

    _dispatch_to_user_devices(db, user=user, notif=notif, employer_name=employer_name)

    record_audit_event(
        db,
        action=(
            "notification.delivery_failed"
            if notif.delivery_status in {"FAILED", "PARTIAL_FAILURE"}
            else "notification.emitted"
        ),
        resource_type="notification",
        resource_id=str(notif.id),
        outcome="FAILURE" if notif.delivery_status == "FAILED" else "SUCCESS",
        actor_type="agent",
        actor_id="notification_agent",
        user_id=user.id,
        details={
            "notification_type": notif.notification_type,
            "delivery_status": notif.delivery_status,
            "deep_link": notif.deep_link,
            "lock_screen_privacy_enforced": True,
            "authorization_mutated": False,
        },
        correlation_id=correlation_id,
    )
    if commit:
        db.commit()
        db.refresh(notif)
    return notif


def list_notifications(
    db: Session,
    *,
    user: User,
    unread_only: bool = False,
    notification_type: str | None = None,
    delivery_status: str | None = None,
    limit: int = 50,
) -> list[NotificationResponse]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(desc(Notification.created_at))
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    if notification_type:
        stmt = stmt.where(Notification.notification_type == notification_type)
    if delivery_status:
        stmt = stmt.where(Notification.delivery_status == delivery_status)
    rows = list(db.scalars(stmt).all())
    return [NotificationResponse.model_validate(r) for r in rows]


def mark_notification_read(
    db: Session, *, user: User, notification_id: uuid.UUID
) -> NotificationResponse:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id
        )
    )
    if not notif:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found."
        )
    if notif.read_at is None:
        notif.read_at = datetime.now(UTC)
        db.commit()
        db.refresh(notif)
    return NotificationResponse.model_validate(notif)


def mark_all_notifications_read(db: Session, *, user: User) -> dict[str, int]:
    now = datetime.now(UTC)
    unread = list(
        db.scalars(
            select(Notification).where(
                Notification.user_id == user.id, Notification.read_at.is_(None)
            )
        ).all()
    )
    for n in unread:
        n.read_at = now
    db.commit()
    return {"marked_read_count": len(unread)}


def retry_notification_delivery(
    db: Session, *, user: User, notification_id: uuid.UUID, correlation_id: str
) -> NotificationResponse:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id
        )
    )
    if not notif:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found."
        )

    if notif.delivery_attempts >= MAX_NOTIFICATION_RETRIES:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Notification retry limit ({MAX_NOTIFICATION_RETRIES}) reached.",
        )

    _dispatch_to_user_devices(db, user=user, notif=notif, employer_name=None)
    record_audit_event(
        db,
        action="notification.retry",
        resource_type="notification",
        resource_id=str(notif.id),
        outcome="SUCCESS" if notif.delivery_status == "DELIVERED" else "FAILURE",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "delivery_status": notif.delivery_status,
            "delivery_attempts": notif.delivery_attempts,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(notif)
    return NotificationResponse.model_validate(notif)


def scan_proactive_alerts(
    db: Session,
    *,
    user: User,
    correlation_id: str,
    respect_pause_policy: bool = False,
) -> ProactiveScanResponse:
    """Proactively emit deduplicated reminders for upcoming deadlines & verified eligible roles."""
    if respect_pause_policy:
        policy = db.scalar(
            select(AuthorizationPolicy)
            .where(AuthorizationPolicy.user_id == user.id, AuthorizationPolicy.active.is_(True))
            .order_by(desc(AuthorizationPolicy.policy_version))
            .limit(1)
        )
        if not policy or not policy.automation_enabled:
            return ProactiveScanResponse(
                deadlines_emitted=0,
                opportunities_emitted=0,
                notifications=[],
                note="Proactive background alert scan skipped because Pause All Automation is active.",
            )

    now = datetime.now(UTC)
    cutoff_7d = now + timedelta(days=7)
    dedupe_since = now - timedelta(hours=24)

    recent_keys = {
        (n.notification_type, n.resource_id)
        for n in db.scalars(
            select(Notification).where(
                Notification.user_id == user.id,
                Notification.created_at >= dedupe_since,
            )
        ).all()
    }

    emitted: list[Notification] = []
    deadlines_emitted = 0
    opportunities_emitted = 0

    # 1. Upcoming deadlines within 7 days for verified opportunities
    upcoming_opps = list(
        db.scalars(
            select(Opportunity)
            .where(
                Opportunity.authenticity_status == "VERIFIED",
                Opportunity.deadline.is_not(None),
                Opportunity.deadline >= now,
                Opportunity.deadline <= cutoff_7d,
            )
            .order_by(Opportunity.deadline)
            .limit(10)
        ).all()
    )
    for opp in upcoming_opps:
        key = ("DEADLINE_REMINDER", str(opp.id))
        if key in recent_keys:
            continue
        days_left = max(0, (opp.deadline - now).days) if opp.deadline else 0
        notif = emit_notification(
            db,
            user=user,
            notification_type="DEADLINE_REMINDER",
            title=f"Deadline in {days_left}d: {opp.employer_name} — {opp.title}",
            message=(
                f"Verified internship deadline approaching for {opp.title} at {opp.employer_name}."
            ),
            deep_link=f"/opportunities?highlight={opp.id}",
            employer_name=opp.employer_name,
            resource_type="opportunity",
            resource_id=str(opp.id),
            is_sample=opp.is_sample,
            correlation_id=correlation_id,
            commit=False,
        )
        emitted.append(notif)
        recent_keys.add(key)
        deadlines_emitted += 1

    # 2. Newly eligible verified opportunities
    eligible_rows = db.execute(
        select(Opportunity, EligibilityAssessment)
        .join(EligibilityAssessment, EligibilityAssessment.opportunity_id == Opportunity.id)
        .where(
            EligibilityAssessment.user_id == user.id,
            EligibilityAssessment.overall_status == "PASS",
            Opportunity.authenticity_status == "VERIFIED",
        )
        .order_by(desc(EligibilityAssessment.assessed_at))
        .limit(10)
    ).all()

    for opp, _ in eligible_rows:
        key = ("NEW_OPPORTUNITY", str(opp.id))
        if key in recent_keys:
            continue
        notif = emit_notification(
            db,
            user=user,
            notification_type="NEW_OPPORTUNITY",
            title=f"Eligible Opportunity: {opp.employer_name} — {opp.title}",
            message=(
                f"Verified opportunity passed deterministic eligibility: {opp.title} ({opp.work_mode})."
            ),
            deep_link=f"/opportunities?highlight={opp.id}",
            employer_name=opp.employer_name,
            resource_type="opportunity",
            resource_id=str(opp.id),
            is_sample=opp.is_sample,
            correlation_id=correlation_id,
            commit=False,
        )
        emitted.append(notif)
        recent_keys.add(key)
        opportunities_emitted += 1

    db.commit()
    for n in emitted:
        db.refresh(n)

    return ProactiveScanResponse(
        deadlines_emitted=deadlines_emitted,
        opportunities_emitted=opportunities_emitted,
        notifications=[NotificationResponse.model_validate(n) for n in emitted],
        note=(
            f"Proactive scan emitted {deadlines_emitted} deadline reminder(s) and "
            f"{opportunities_emitted} eligible opportunity alert(s)."
        ),
    )
