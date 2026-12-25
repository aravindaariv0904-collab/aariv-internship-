"""Governance, kill switch, audit logs, crypto, data export, and account deletion tests."""

from fastapi.testclient import TestClient

from app.core.crypto import decrypt_secret, encrypt_secret


def _register_and_auth(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "security@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert res.status_code == 201


def test_encrypted_secret_roundtrip() -> None:
    plaintext = "oauth-refresh-token-example-value"
    encrypted = encrypt_secret(plaintext)
    assert encrypted != plaintext
    assert decrypt_secret(encrypted) == plaintext


def test_policy_defaults_paused_and_kill_switch_works(client: TestClient) -> None:
    _register_and_auth(client)

    policy = client.get("/api/v1/policy").json()
    assert policy["automation_enabled"] is False
    assert policy["auto_submit_enabled"] is False

    # Enabling automation creates policy v2
    updated = client.put(
        "/api/v1/policy",
        json={
            "automation_enabled": True,
            "auto_submit_enabled": False,
            "allowed_opportunity_categories": ["PAID_REMOTE", "FULLY_FUNDED", "PAID_GOVERNMENT"],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["policy_version"] == 2
    assert updated.json()["automation_enabled"] is True

    # Pause kill switch disables everything immediately
    paused = client.post("/api/v1/policy/pause")
    assert paused.status_code == 200
    assert paused.json()["automation_enabled"] is False
    assert paused.json()["auto_submit_enabled"] is False

    # Dashboard summary shows real zero counts and recent audit entries
    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["metrics"]["total_opportunities"] == 0
    assert s_data["metrics"]["applications_submitted"] == 0
    assert s_data["automation"]["automation_enabled"] is False
    assert len(s_data["recent_activity"]) >= 3


def test_data_export_and_account_deletion(client: TestClient) -> None:
    _register_and_auth(client)

    exported = client.get("/api/v1/account/export")
    assert exported.status_code == 200
    e_data = exported.json()
    assert e_data["account"]["email"] == "security@example.com"
    assert "password_hash" not in e_data["account"]
    assert len(e_data["career_profiles"]) == 1

    # Wrong confirmation phrase must fail
    bad_del = client.request(
        "DELETE",
        "/api/v1/account",
        json={"confirm_phrase": "wrong phrase"},
    )
    assert bad_del.status_code == 400

    # Exact confirmation phrase deletes account and clears session
    ok_del = client.request(
        "DELETE",
        "/api/v1/account",
        json={"confirm_phrase": "DELETE MY AARIV CAREER OS DATA"},
    )
    assert ok_del.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
