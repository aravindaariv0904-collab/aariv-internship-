"""Phase 8 — Comprehensive Tests for Android PWA + FCM Notifications & Lock-Screen Privacy.

Verifies:
1. System status invariants (PWA-only, lock-screen privacy enforced, zero auth mutation, Gmail send & real portals disabled).
2. Device token registration masks raw FCM token, supports preference updates & revocation.
3. Lock-screen privacy guard NEVER exposes sensitive recruiter email body, sender address, or secrets.
4. Verified-submission gate blocks unverified APPLICATION_SUBMITTED notifications.
5. Safe relative deep link validation blocks external / javascript / protocol-relative URLs.
6. FCM HTTP v1 delivery (mocked): LOGGED_LOCAL_ONLY, DELIVERED, SKIPPED_BY_PREFERENCE, 404 UNREGISTERED auto-deactivation, visible failure & retry.
7. Proactive integration: Gmail interview ingestion emits lock-screen-safe alert + /scan-deadlines deduplicates.
8. Agent 9 strictly preserves AuthorizationPolicy (never mutates authorization) + cross-user isolation.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assessment import EligibilityAssessment
from app.models.governance import AuthorizationPolicy
from app.models.integration import DeviceToken, Notification
from app.models.opportunity import Opportunity
from app.models.user import User
from app.services.notification_service import (
    build_lock_screen_safe_push,
    emit_notification,
    validate_deep_link,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from agents.notification.agent import NotificationAgentInput, run_notification_agent


def _register_and_login(
    client: TestClient, email: str = "aariv.p8@example.com", full_name: str = "Aravind Aariv"
) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2029", "full_name": full_name},
    )
    assert resp.status_code == 201, resp.text


class _FakeFcmResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


# --- 1. System Status, Device Registration, Masking & Preferences ---


def test_notification_status_and_device_lifecycle_masks_tokens(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FCM_PROJECT_ID", "")
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_PATH", "")
    get_settings.cache_clear()
    _register_and_login(client)

    st = client.get("/api/v1/notifications/status")
    assert st.status_code == 200
    body = st.json()
    assert body["fcm_configured"] is False
    assert body["pwa_only_channel"] is True
    assert body["lock_screen_privacy_enforced"] is True
    assert body["authorization_mutation_allowed"] is False
    assert body["outbound_email_enabled"] is False
    assert body["real_portal_submission_enabled"] is False

    raw_fcm_token = "fcm-android-pwa-secret-token-9876543210-abcdef"
    reg = client.post(
        "/api/v1/notifications/devices",
        json={
            "fcm_token": raw_fcm_token,
            "platform": "android_pwa",
            "device_label": "Pixel 8 Chrome PWA",
        },
    )
    assert reg.status_code == 201
    dev = reg.json()
    assert dev["platform"] == "android_pwa"
    assert dev["token_fingerprint"].startswith("fcm_")
    assert dev["token_fingerprint"].endswith("cdef")
    # Raw token MUST never appear in API responses
    assert raw_fcm_token not in reg.text

    listed = client.get("/api/v1/notifications/devices")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert raw_fcm_token not in listed.text

    # Update preferences (mute deadline_reminder)
    prefs = dict(dev["preferences"])
    prefs["deadline_reminder"] = False
    upd = client.put(
        f"/api/v1/notifications/devices/{dev['id']}/preferences",
        json={"device_label": "Pixel 8 Pro PWA", "active": True, "preferences": prefs},
    )
    assert upd.status_code == 200
    assert upd.json()["device_label"] == "Pixel 8 Pro PWA"
    assert upd.json()["preferences"]["deadline_reminder"] is False

    # Revoke device
    rev = client.delete(f"/api/v1/notifications/devices/{dev['id']}")
    assert rev.status_code == 200
    assert client.get("/api/v1/notifications/devices").json() == []


# --- 2. Lock-Screen Privacy, Verified-Submission Guard & Safe Deep Links ---


def test_lock_screen_privacy_verified_submission_guard_and_deep_link_validation(
    client: TestClient, db_session: Session
) -> None:
    _register_and_login(client, email="privacy@example.com")
    user = db_session.scalar(select(User).where(User.email == "privacy@example.com"))
    assert user is not None

    # Lock-screen builder never includes raw emails/secrets and redacts employer when requested
    title, body = build_lock_screen_safe_push(
        notification_type="INTERVIEW_INVITATION",
        employer_name="SecretRecruiter hr@secretcorp.com",
        redact_employer=True,
    )
    assert "SecretRecruiter" not in body
    assert "hr@secretcorp.com" not in body
    assert "Interview" in title

    # Even with redact_employer=False, embedded email addresses are scrubbed
    _, body_unredacted = build_lock_screen_safe_push(
        notification_type="INTERVIEW_INVITATION",
        employer_name="Acme Labs hr@acme.com",
        redact_employer=False,
    )
    assert "hr@acme.com" not in body_unredacted
    assert "Acme Labs" in body_unredacted

    # Verified submission gate MUST block unverified APPLICATION_SUBMITTED notifications
    with pytest.raises(HTTPException) as exc_unverified:
        emit_notification(
            db_session,
            user=user,
            notification_type="APPLICATION_SUBMITTED",
            title="Clicked submit",
            message="Unverified click",
            deep_link="/applications",
            verified_submission=False,
            confirmation_reference=None,
        )
    assert exc_unverified.value.status_code == 400

    with pytest.raises(HTTPException) as exc_no_ref:
        emit_notification(
            db_session,
            user=user,
            notification_type="APPLICATION_SUBMITTED",
            title="Missing ref",
            message="No ref",
            deep_link="/applications",
            verified_submission=True,
            confirmation_reference="   ",
        )
    assert exc_no_ref.value.status_code == 400

    # Valid verified submission succeeds
    verified_notif = emit_notification(
        db_session,
        user=user,
        notification_type="APPLICATION_SUBMITTED",
        title="Application Verified — MockCorp",
        message="Confirmed via portal receipt REF-MOCK-2029",
        deep_link="/applications?ref=REF-MOCK-2029",
        employer_name="MockCorp",
        verified_submission=True,
        confirmation_reference="REF-MOCK-2029",
    )
    assert verified_notif.id is not None
    assert verified_notif.deep_link == "/applications?ref=REF-MOCK-2029"

    # Deep link validation rejects external / XSS / protocol-relative / unknown routes
    assert validate_deep_link("/inbox?message=123") == "/inbox?message=123"
    for bad_link in [
        "https://evil.example/steal",
        "//evil.example/redirect",
        "javascript:alert(1)",
        "/admin/secret",
    ]:
        with pytest.raises(HTTPException) as exc_bad:
            validate_deep_link(bad_link)
        assert exc_bad.value.status_code == 400


# --- 3. FCM HTTP v1 Delivery, Preferences, Failure Visibility, Unregistered Deactivation & Retry ---


def test_fcm_delivery_preferences_failure_deactivation_and_retry(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sa_file = tmp_path / "fcm-sa.json"
    sa_file.write_text(json.dumps({"client_email": "fcm@test.iam.gserviceaccount.com"}), encoding="utf-8")
    monkeypatch.setenv("FCM_PROJECT_ID", "aariv-career-os-test")
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_PATH", str(sa_file))
    get_settings.cache_clear()

    _register_and_login(client, email="fcm@example.com")

    # Register Android PWA device
    reg = client.post(
        "/api/v1/notifications/devices",
        json={
            "fcm_token": "fcm-token-live-delivery-test-1234567890",
            "platform": "android_pwa",
            "device_label": "Android Chrome PWA",
        },
    )
    assert reg.status_code == 201
    dev_id = reg.json()["id"]

    sent_payloads: list[dict] = []
    fcm_mode = {"status": 200, "body": {"name": "projects/aariv-career-os-test/messages/m-001"}}

    monkeypatch.setattr(
        "app.services.notification_service._mint_fcm_oauth_access_token",
        lambda _path: "mock-fcm-oauth-access-token",
    )

    class _MockFcmClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url: str, headers: dict, json: dict):
            sent_payloads.append({"url": url, "headers": headers, "json": json})
            return _FakeFcmResponse(fcm_mode["status"], fcm_mode["body"])

    monkeypatch.setattr("app.services.notification_service.httpx.Client", _MockFcmClient)

    # 1) Successful FCM HTTP v1 delivery
    test_resp = client.post(
        "/api/v1/notifications/test-push",
        json={
            "event_type": "INTERVIEW_INVITATION",
            "employer_name": "ConfidentialCorp hr@confidential.com",
            "deep_link": "/inbox",
        },
    )
    assert test_resp.status_code == 200
    n1 = test_resp.json()
    assert n1["delivery_status"] == "DELIVERED"
    assert n1["provider_message_id"] == "projects/aariv-career-os-test/messages/m-001"
    assert len(sent_payloads) == 1
    pushed = sent_payloads[0]["json"]["message"]
    assert pushed["data"]["deep_link"] == "/inbox"
    assert pushed["data"]["lock_screen_safe"] == "true"
    assert "ConfidentialCorp" not in pushed["notification"]["body"]
    assert "hr@confidential.com" not in pushed["notification"]["body"]

    # 2) Muted event type skips FCM cleanly (SKIPPED_BY_PREFERENCE)
    prefs = dict(reg.json()["preferences"])
    prefs["automation_error"] = False
    client.put(
        f"/api/v1/notifications/devices/{dev_id}/preferences",
        json={"active": True, "preferences": prefs},
    )
    muted_resp = client.post(
        "/api/v1/notifications/test-push",
        json={"event_type": "AUTOMATION_ERROR", "deep_link": "/automation"},
    )
    assert muted_resp.status_code == 200
    assert muted_resp.json()["delivery_status"] == "SKIPPED_BY_PREFERENCE"

    # 3) Transient 503 failure is visibly recorded and retryable
    fcm_mode["status"] = 503
    fcm_mode["body"] = {"error": {"message": "FCM backend temporarily unavailable"}}
    fail_resp = client.post(
        "/api/v1/notifications/test-push",
        json={"event_type": "DEADLINE_REMINDER", "deep_link": "/opportunities"},
    )
    assert fail_resp.status_code == 200
    n_fail = fail_resp.json()
    assert n_fail["delivery_status"] == "FAILED"
    assert "503" in (n_fail["last_delivery_error"] or "")

    # Retry succeeds once FCM recovers
    fcm_mode["status"] = 200
    fcm_mode["body"] = {"name": "projects/aariv-career-os-test/messages/m-retry-ok"}
    retry_resp = client.post(f"/api/v1/notifications/{n_fail['id']}/retry")
    assert retry_resp.status_code == 200
    assert retry_resp.json()["delivery_status"] == "DELIVERED"
    assert retry_resp.json()["delivery_attempts"] == 2

    # 4) 404 UNREGISTERED marks notification FAILED and automatically deactivates stale token
    fcm_mode["status"] = 404
    fcm_mode["body"] = {"error": {"status": "NOT_FOUND", "message": "Requested entity was not found (UNREGISTERED)"}}
    unreg_resp = client.post(
        "/api/v1/notifications/test-push",
        json={"event_type": "INTERVIEW_INVITATION", "deep_link": "/inbox"},
    )
    assert unreg_resp.status_code == 200
    assert unreg_resp.json()["delivery_status"] == "FAILED"

    db_session.expire_all()
    stale_dev = db_session.scalar(select(DeviceToken).where(DeviceToken.id == dev_id))
    assert stale_dev is not None
    assert stale_dev.active is False


# --- 4. Proactive Gmail -> Notification Integration, Deadline Scan, Agent 9 Immutability & Cross-User Isolation ---


def test_proactive_gmail_and_deadline_alerts_agent_boundary_and_isolation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FCM_PROJECT_ID", "")
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_PATH", "")
    get_settings.cache_clear()

    _register_and_login(client, email="proactive@example.com")
    client.post(
        "/api/v1/notifications/devices",
        json={
            "fcm_token": "fcm-proactive-android-pwa-token-9999999999",
            "platform": "android_pwa",
        },
    )

    # 1) Ingesting an interview email with sensitive details triggers a lock-screen-safe notification
    sensitive_snippet = "Confidential interview link https://meet.private/xyz-999, recruiter phone +91-9999900000"
    ingest_resp = client.post(
        "/api/v1/inbox/ingest",
        json=[
            {
                "provider_message_id": "p8-interview-msg-1",
                "sender": "jane.recruiter@deepmind.example",
                "subject": "Interview Invitation — AI Research Intern",
                "body": f"We would love to schedule an interview next week. {sensitive_snippet}",
            }
        ],
    )
    assert ingest_resp.status_code == 200
    msg_id = ingest_resp.json()["messages"][0]["id"]

    notifs = client.get("/api/v1/notifications").json()
    assert len(notifs) == 1
    n_int = notifs[0]
    assert n_int["notification_type"] == "INTERVIEW_INVITATION"
    assert n_int["deep_link"] == f"/inbox?message={msg_id}"
    assert n_int["delivery_status"] == "LOGGED_LOCAL_ONLY"
    # Sensitive recruiter content MUST NOT leak onto lock screen!
    assert "jane.recruiter@deepmind.example" not in (n_int["push_body"] or "")
    assert "meet.private" not in (n_int["push_body"] or "")
    assert "9999900000" not in (n_int["push_body"] or "")

    # 2) Proactive deadline & eligible opportunity scan + 24h deduplication
    user = db_session.scalar(select(User).where(User.email == "proactive@example.com"))
    assert user is not None
    opp = Opportunity(
        employer_name="OpenAI Research",
        title="LLM Engineering Intern",
        description="Python and LLMs internship.",
        official_url="https://openai.com/careers",
        application_url="https://openai.com/careers/intern",
        application_url_verified=True,
        location="Remote",
        country="USA",
        work_mode="remote",
        internship_type="private",
        source_type="official_portal",
        authenticity_status="VERIFIED",
        deadline=datetime.now(UTC) + timedelta(days=3),
        dedupe_fingerprint="fp-p8-deadline-scan",
    )
    db_session.add(opp)
    db_session.flush()
    db_session.add(
        EligibilityAssessment(
            opportunity_id=opp.id,
            user_id=user.id,
            profile_version=1,
            overall_status="PASS",
            score=95,
            assessment_json={},
        )
    )
    db_session.commit()

    scan1 = client.post("/api/v1/notifications/scan-deadlines")
    assert scan1.status_code == 200
    assert scan1.json()["deadlines_emitted"] == 1
    assert scan1.json()["opportunities_emitted"] == 1

    # Immediate re-scan deduplicates cleanly
    scan2 = client.post("/api/v1/notifications/scan-deadlines")
    assert scan2.status_code == 200
    assert scan2.json()["deadlines_emitted"] == 0
    assert scan2.json()["opportunities_emitted"] == 0

    # 3) Agent 9 cannot mutate AuthorizationPolicy
    policy_before = db_session.scalar(
        select(AuthorizationPolicy).where(AuthorizationPolicy.user_id == user.id)
    )
    assert policy_before is not None
    assert policy_before.automation_enabled is False
    assert policy_before.auto_submit_enabled is False

    agent_out = run_notification_agent(
        db_session,
        user=user,
        payload=NotificationAgentInput(
            notification_type="APPROVAL_REQUIRED",
            title="Partially funded international role requires approval",
            message="Please review funding breakdown before proceeding.",
            deep_link="/funding",
        ),
    )
    assert agent_out.authorization_mutated is False
    assert agent_out.lock_screen_privacy_enforced is True

    db_session.expire_all()
    policy_after = db_session.scalar(
        select(AuthorizationPolicy).where(AuthorizationPolicy.user_id == user.id)
    )
    assert policy_after is not None
    assert policy_after.automation_enabled is False
    assert policy_after.auto_submit_enabled is False

    # Mark one read + mark all read
    read_one = client.post(f"/api/v1/notifications/{n_int['id']}/read")
    assert read_one.status_code == 200
    assert read_one.json()["read_at"] is not None

    read_all = client.post("/api/v1/notifications/read-all")
    assert read_all.status_code == 200
    assert read_all.json()["marked_read_count"] >= 2

    # 4) Cross-user isolation
    client.post("/api/v1/auth/logout")
    _register_and_login(client, email="intruder.p8@example.com", full_name="Other User")

    assert client.get("/api/v1/notifications").json() == []
    assert client.get("/api/v1/notifications/devices").json() == []
    assert client.post(f"/api/v1/notifications/{n_int['id']}/read").status_code == 404
    assert client.post(f"/api/v1/notifications/{n_int['id']}/retry").status_code == 404

    db_session.expire_all()
    saved_n = db_session.get(Notification, n_int["id"])
    assert saved_n is not None
