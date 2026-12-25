"""Authentication, Argon2id hashing, HttpOnly cookie, and multi-session revocation tests."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User, UserSession


def test_register_login_me_and_logout_lifecycle(client: TestClient, db_session: Session) -> None:
    # Unauthenticated access must fail
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/profile").status_code == 401

    # Register user
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "aravind@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert reg.status_code == 201
    assert "aariv_session" in reg.cookies
    data = reg.json()
    assert data["user"]["email"] == "aravind@example.com"
    assert data["session"]["active_sessions_count"] == 1

    # Password must be stored as Argon2id hash, never plaintext
    db_user = db_session.scalar(select(User).where(User.email == "aravind@example.com"))
    assert db_user is not None
    assert db_user.password_hash is not None
    assert db_user.password_hash.startswith("$argon2id$")
    assert "StrongPassword!2026" not in db_user.password_hash

    # Raw session token must not be stored in PostgreSQL
    raw_cookie = reg.cookies.get("aariv_session")
    db_session_row = db_session.scalar(select(UserSession).where(UserSession.user_id == db_user.id))
    assert db_session_row is not None
    assert db_session_row.token_hash != raw_cookie

    # Authenticated /me succeeds
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "aravind@example.com"

    # Logout revokes current session
    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # Wrong password fails with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "aravind@example.com", "password": "WrongPassword!999"},
    )
    assert bad_login.status_code == 401

    # Valid login creates a new session
    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "aravind@example.com", "password": "StrongPassword!2026"},
    )
    assert good_login.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200


def test_logout_all_sessions_revokes_every_device(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "multi@example.com",
            "password": "StrongPassword!2026",
            "full_name": "Aravind",
        },
    )
    assert reg.status_code == 201
    token_device_a = reg.cookies.get("aariv_session")
    assert token_device_a

    # Second login simulates another browser/Android device
    login_b = client.post(
        "/api/v1/auth/login",
        json={"email": "multi@example.com", "password": "StrongPassword!2026"},
    )
    assert login_b.status_code == 200
    assert login_b.json()["session"]["active_sessions_count"] == 2

    # Revoke all sessions
    revoke_all = client.post("/api/v1/auth/logout-all")
    assert revoke_all.status_code == 200

    # Device A token must also be invalidated
    check_a = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_device_a}"},
    )
    assert check_a.status_code == 401
