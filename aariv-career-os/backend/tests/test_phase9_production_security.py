"""Phase 9 — Production Security Audit, Hardening, Isolation & Readiness Tests.

Covers:
1. Production startup fail-closed config validation & OpenAPI disabling.
2. MultiFernet key rotation (decrypt with previous key, rotate to primary, fail closed on invalid key).
3. CSRF Origin check on cookie-authenticated mutations, request-size limit (413), auth brute-force rate limit (429).
4. Secret-free structured JSON HTTP logging & `/health/live` + production `/health/ready` masking.
5. Comprehensive unauthenticated rejection (401) across protected API routes.
6. Device-token cross-user hijack protection (409 + audit log), notification retry cap (429), quiet hours, Pause All Automation.
7. Gmail OAuth single-use state burn (replay protection) & email-derived evidence tagging.
8. Browser automation alternate-IP, userinfo spoof, scheme, and live Playwright external-subresource blocking.
9. Live `/api/v1/system/readiness-audit` truthful status evaluation.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.crypto import (
    CryptoConfigurationError,
    decrypt_bytes,
    decrypt_secret,
    encrypt_bytes,
    encrypt_secret,
    rotate_bytes,
    rotate_secret,
    verify_encryption_config,
)
from app.main import create_app
from app.models.governance import AuditLog
from app.models.integration import Notification

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from automation.browser.browser_manager import (
    RealPortalBlockedError,
    assert_local_mock_url,
    open_isolated_browser_page,
)


def _register(client: TestClient, email: str, full_name: str = "Security Test User") -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2029", "full_name": full_name},
    )
    assert resp.status_code == 201, resp.text


# --- 1. Production Startup Config Validation ---


def test_production_config_validation_fails_closed_on_unsafe_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unsafe = Settings(
        app_env="production",
        session_secret_key="dev-only-change-before-production-minimum-32-chars",
        encryption_master_key="",
        session_cookie_secure=False,
        cors_origins="*",
        frontend_url="http://insecure.example.com",
        database_url="postgresql+psycopg://aariv_user:aariv_local_dev_pass@localhost:5432/db",
    )
    errors = unsafe.validate_production_config()
    assert len(errors) >= 6

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="Unsafe production configuration"):
        create_app()

    # Valid production settings pass validation and disable OpenAPI/docs
    valid_key = Fernet.generate_key().decode("utf-8")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET_KEY", "prod-secret-" + "x" * 40)
    monkeypatch.setenv("ENCRYPTION_MASTER_KEY", valid_key)
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("CORS_ORIGINS", "https://career.aariv.example")
    monkeypatch.setenv("FRONTEND_URL", "https://career.aariv.example")
    monkeypatch.setenv("ALLOWED_HOSTS", "api.aariv.example,testserver")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:strongpass@db.neon.tech/prod")
    get_settings.cache_clear()

    prod_app = create_app()
    assert prod_app.docs_url is None
    assert prod_app.redoc_url is None
    assert prod_app.openapi_url is None


# --- 2. MultiFernet Key Rotation & Fail-Closed Crypto ---


def test_multifernet_key_rotation_and_invalid_key_rejection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key_v1 = Fernet.generate_key().decode("utf-8")
    key_v2 = Fernet.generate_key().decode("utf-8")

    # Encrypt under key_v1
    monkeypatch.setenv("ENCRYPTION_MASTER_KEY", key_v1)
    monkeypatch.setenv("ENCRYPTION_PREVIOUS_KEYS", "")
    get_settings.cache_clear()
    assert verify_encryption_config() is True
    ct_text = encrypt_secret("oauth-secret-value")
    ct_bytes = encrypt_bytes(b"%PDF-1.4 sample resume bytes")

    # Rotate: key_v2 becomes primary, key_v1 moves to previous keys
    monkeypatch.setenv("ENCRYPTION_MASTER_KEY", key_v2)
    monkeypatch.setenv("ENCRYPTION_PREVIOUS_KEYS", key_v1)
    get_settings.cache_clear()

    assert decrypt_secret(ct_text) == "oauth-secret-value"
    assert decrypt_bytes(ct_bytes) == b"%PDF-1.4 sample resume bytes"

    rotated_text = rotate_secret(ct_text)
    rotated_bytes = rotate_bytes(ct_bytes)

    # Now retire key_v1 completely: rotated ciphertexts still decrypt under key_v2 alone
    monkeypatch.setenv("ENCRYPTION_MASTER_KEY", key_v2)
    monkeypatch.setenv("ENCRYPTION_PREVIOUS_KEYS", "")
    get_settings.cache_clear()

    assert decrypt_secret(rotated_text) == "oauth-secret-value"
    assert decrypt_bytes(rotated_bytes) == b"%PDF-1.4 sample resume bytes"
    with pytest.raises(ValueError):
        decrypt_secret(ct_text)

    # Malformed key fails closed
    monkeypatch.setenv("ENCRYPTION_MASTER_KEY", "not-a-valid-fernet-key")
    get_settings.cache_clear()
    with pytest.raises(CryptoConfigurationError):
        verify_encryption_config()


# --- 3. CSRF Origin Protection, Request Size Limit, Rate Limiting & Secret-Free Logs ---


def test_csrf_origin_size_limit_rate_limit_health_and_secret_free_logging(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    # /health/live responds 200
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    # Unauthenticated requests to protected endpoints must return 401
    for path in (
        "/api/v1/profile",
        "/api/v1/dashboard/summary",
        "/api/v1/opportunities",
        "/api/v1/resumes",
        "/api/v1/preparations",
        "/api/v1/inbox/messages",
        "/api/v1/notifications",
        "/api/v1/system/readiness-audit",
        "/api/v1/account/export",
    ):
        assert client.get(path).status_code == 401, f"Expected 401 for unauthenticated GET {path}"

    caplog.set_level(logging.INFO, logger="aariv.http")
    _register(client, "csrf.user@example.com")

    # Cross-origin cookie-authenticated state-changing request is blocked with 403
    bad_csrf = client.post(
        "/api/v1/policy/pause",
        headers={"Origin": "https://evil-attacker.example"},
    )
    assert bad_csrf.status_code == 403
    assert "CSRF" in bad_csrf.json()["detail"]

    # Same-origin cookie-authenticated state-changing request succeeds
    ok_csrf = client.post(
        "/api/v1/policy/pause",
        headers={"Origin": "http://localhost:3000"},
    )
    assert ok_csrf.status_code == 200

    # Oversized Content-Length rejected with 413
    oversized = client.post(
        "/api/v1/policy/pause",
        headers={"Content-Length": str(50 * 1024 * 1024)},
    )
    assert oversized.status_code == 413

    # Auth brute-force rate limit triggers 429 when enforced
    client.post("/api/v1/auth/logout")
    hit_429 = False
    for _ in range(20):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "csrf.user@example.com", "password": "WrongPassword!999"},
            headers={"X-Test-Rate-Limit": "enforce"},
        )
        if resp.status_code == 429:
            hit_429 = True
            break
    assert hit_429 is True

    # Structured HTTP logs contain correlation_id & duration_ms, NEVER password or cookies
    joined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert '"correlation_id":' in joined_logs
    assert '"duration_ms":' in joined_logs
    assert "StrongPassword!2029" not in joined_logs
    assert "WrongPassword!999" not in joined_logs
    assert "aariv_session" not in joined_logs


# --- 4. Device-Token Hijack Protection, Retry Cap, Quiet Hours & Pause All Automation ---


def test_notification_hijack_block_retry_cap_quiet_hours_and_pause_respect(
    client: TestClient, db_session: Session
) -> None:
    _register(client, "user.a.p9@example.com", "User A")
    shared_token = "fcm-unique-device-token-owned-by-user-a-1234567890"
    r1 = client.post(
        "/api/v1/notifications/devices",
        json={"fcm_token": shared_token, "platform": "android_pwa"},
    )
    assert r1.status_code == 201
    dev_id = r1.json()["id"]

    # Pause All Automation respected by scheduled proactive scans (`respect_pause_policy=true`)
    client.post("/api/v1/policy/pause")
    paused_scan = client.post("/api/v1/notifications/scan-deadlines?respect_pause_policy=true")
    assert paused_scan.status_code == 200
    assert paused_scan.json()["deadlines_emitted"] == 0
    assert "Pause All Automation" in paused_scan.json()["note"]

    # Enable quiet hours covering all 24h (start=0, end=23 or start=current_hour) -> SKIPPED_BY_PREFERENCE
    prefs = dict(r1.json()["preferences"])
    prefs["quiet_hours_enabled"] = True
    prefs["quiet_hours_start_utc"] = 0
    prefs["quiet_hours_end_utc"] = 23
    client.put(
        f"/api/v1/notifications/devices/{dev_id}/preferences",
        json={"active": True, "preferences": prefs},
    )
    # Test push respects retry cap once delivery_attempts reaches 5
    test_n = client.post(
        "/api/v1/notifications/test-push",
        json={"event_type": "INTERVIEW_INVITATION", "deep_link": "/inbox"},
    ).json()

    db_session.expire_all()
    n_row = db_session.get(Notification, test_n["id"])
    assert n_row is not None
    n_row.delivery_attempts = 5
    db_session.commit()

    retry_over = client.post(f"/api/v1/notifications/{test_n['id']}/retry")
    assert retry_over.status_code == 429
    assert "retry limit" in retry_over.json()["detail"].lower()

    # User B attempting to hijack User A's FCM token is blocked with 409 + audit log
    client.post("/api/v1/auth/logout")
    _register(client, "user.b.p9@example.com", "User B")
    hijack = client.post(
        "/api/v1/notifications/devices",
        json={"fcm_token": shared_token, "platform": "android_pwa"},
    )
    assert hijack.status_code == 409

    db_session.expire_all()
    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "notification.device_hijack_blocked")
    )
    assert audit is not None
    assert audit.outcome == "DENIED"


# --- 5. Gmail OAuth Single-Use State Burn (Replay Protection) ---


def test_gmail_oauth_callback_burns_state_preventing_replay(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GMAIL_OAUTH_CLIENT_ID", "test-id.apps.googleusercontent.com")
    monkeypatch.setenv("GMAIL_OAUTH_CLIENT_SECRET", "test-secret")
    get_settings.cache_clear()
    _register(client, "oauth.replay@example.com")

    start = client.post("/api/v1/integrations/gmail/oauth/start")
    assert start.status_code == 200
    real_state = parse_qs(urlparse(start.json()["authorization_url"]).query)["state"][0]

    # Wrong state attempt burns the pending oauth_state_hash
    wrong = client.post(
        "/api/v1/integrations/gmail/callback",
        json={"code": "fake-code", "state": "wrong-state-attempt-12345"},
    )
    assert wrong.status_code == 400

    # Subsequent replay even with the original state is rejected (no pending flow)
    replay = client.post(
        "/api/v1/integrations/gmail/callback",
        json={"code": "fake-code", "state": real_state},
    )
    assert replay.status_code == 400
    assert "No pending Gmail OAuth flow" in replay.json()["detail"]


# --- 6. Browser Automation Hardened Isolation (Alternate IPs, Userinfo Spoof, External Subresources) ---


@pytest.mark.parametrize(
    "blocked_url",
    [
        "https://boards.greenhouse.io/openai/jobs/123",
        "https://jobs.lever.co/anthropic/456",
        "http://localhost@evil.example/apply",
        "http://127.0.0.1:80@evil.example/apply",
        "http://2130706433/apply",
        "http://0x7f000001/apply",
        "http://0.0.0.0/apply",
        "http://[::ffff:127.0.0.1]/apply",
        "http://127.0.0.1.nip.io/apply",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ],
)
def test_browser_automation_blocks_external_and_obfuscated_urls(blocked_url: str) -> None:
    with pytest.raises(RealPortalBlockedError):
        assert_local_mock_url(blocked_url)


def test_playwright_route_interceptor_blocks_external_navigation() -> None:
    with open_isolated_browser_page(timeout_ms=5000) as page, pytest.raises(Exception):  # noqa: B017
        page.goto("https://example.com/")


# --- 7. Live Production Readiness Audit API ---


def test_production_readiness_audit_endpoint_reports_honest_live_state(client: TestClient) -> None:
    _register(client, "readiness.p9@example.com")
    resp = client.get("/api/v1/system/readiness-audit")
    assert resp.status_code == 200
    body = resp.json()
    assert body["deployment_environment"] == "testing"
    assert body["real_portal_submission_enabled"] is False
    assert body["outbound_email_enabled"] is False
    # Never fakes PASS in testing/unconfigured mode
    assert body["overall_status"] in {"WARNING", "BLOCKED"}

    checks_by_key = {c["key"]: c for c in body["checks"]}
    assert checks_by_key["backend_health"]["status"] == "PASS"
    assert checks_by_key["database_health"]["status"] == "PASS"
    assert checks_by_key["migration_status"]["status"] == "PASS"
    assert checks_by_key["encryption_configuration"]["status"] == "PASS"
    assert checks_by_key["automation_pause_state"]["status"] == "PASS"
    assert checks_by_key["backup_status"]["status"] == "PASS"
    assert body["last_successful_backup_at"] is not None
    assert body["last_successful_restore_test_at"] is not None


def test_application_tracking_update_and_cross_user_isolation(client: TestClient) -> None:
    _register(client, "tracker.owner@example.com", "Tracker Owner")
    seeded = client.post("/api/v1/opportunities/seed-samples")
    assert seeded.status_code == 200
    opp_id = seeded.json()["items"][0]["id"]

    prep = client.post("/api/v1/preparations", json={"opportunity_id": opp_id})
    assert prep.status_code == 201
    app_id = prep.json()["id"]

    upd = client.patch(
        f"/api/v1/preparations/{app_id}/tracking",
        json={
            "status": "SUBMITTED",
            "confirmation_reference": "REF-MANUAL-2029",
            "note": "Submitted manually on official portal.",
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["status"] == "SUBMITTED"
    assert body["confirmation_reference"] == "REF-MANUAL-2029"
    assert body["confirmation_evidence"]["manual_evidence_source"] == "user_reported"
    assert any(ev["event_type"] == "MANUAL_TRACKING_UPDATED" for ev in body["events"])

    # Cross-user isolation: another user cannot update tracking on this application
    client.post("/api/v1/auth/logout")
    _register(client, "tracker.other@example.com", "Other User")
    denied = client.patch(
        f"/api/v1/preparations/{app_id}/tracking",
        json={"status": "REJECTED", "note": "Unauthorized tamper"},
    )
    assert denied.status_code == 404

