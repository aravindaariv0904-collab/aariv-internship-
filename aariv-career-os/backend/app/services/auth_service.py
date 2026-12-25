"""Authentication, registration, session management, and initial profile seeding."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    session_expiry_timestamp,
    verify_password,
)
from app.models.governance import AuthorizationPolicy
from app.models.profile import CareerProfile, Skill
from app.models.user import User, UserSession
from app.services.audit_service import record_audit_event


def _seed_initial_career_profile(db: Session, user: User) -> CareerProfile:
    """Seed the initial editable career profile from the AARIV Career OS specification."""
    profile = CareerProfile(
        user_id=user.id,
        profile_version=1,
        is_current=True,
        degree="B.Tech",
        discipline="Computer Science and Engineering",
        specialization="Artificial Intelligence and Machine Learning",
        institution="Kalasalingam Academy of Research and Education",
        country="India",
        graduation_year=2029,
        cgpa=Decimal("8.73"),
        cgpa_scale=Decimal("10.00"),
        cgpa_last_confirmed_at=None,  # Explicitly unconfirmed until user reconfirms
        current_academic_year=None,
        semester=None,
        availability_window=None,
        preferred_internship_duration=None,
        work_authorization="Indian citizen (no visa required in India; sponsorship required internationally unless remote)",
        nationality="India",
        preferred_roles=[
            "Software Development Engineering",
            "AI/ML Engineering",
            "Generative AI Engineering",
        ],
        preferred_locations=["Remote (Global)", "Remote (India)"],
        remote_preference="remote_first",
        primary_language="Python",
        dsa_language="C++",
        technical_interests=[
            "Artificial Intelligence",
            "Machine Learning",
            "Generative AI",
            "Large Language Models",
            "AI Agents",
            "Prompt Engineering",
            "Software Engineering",
            "Full Stack Development",
        ],
        portfolio_url="https://aravind-aariv.netlify.app/",
        github_url="https://github.com/aravindaariv0904-collab",
        contact_email=user.email,
        change_note="Initial profile seeded from blueprint (please verify and update current academic fields).",
    )
    db.add(profile)

    initial_skills = [
        Skill(
            user_id=user.id,
            skill_name="Python",
            category="language",
            proficiency="advanced",
            evidence_url="https://github.com/aravindaariv0904-collab",
            verified=True,
        ),
        Skill(
            user_id=user.id,
            skill_name="C++",
            category="language",
            proficiency="intermediate",
            evidence_url="https://github.com/aravindaariv0904-collab",
            verified=True,
        ),
    ]
    db.add_all(initial_skills)

    # Default authorization policy starts safely paused until mock-portal policy tests pass
    policy = AuthorizationPolicy(
        user_id=user.id,
        policy_version=1,
        automation_enabled=False,
        auto_submit_enabled=False,
        active=True,
    )
    db.add(policy)
    return profile


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    user_agent: str | None,
    ip_address: str | None,
    correlation_id: str,
) -> tuple[User, UserSession, str]:
    normalized_email = email.strip().lower()
    settings = get_settings()

    if settings.single_user_registration_lock:
        existing_count = db.scalar(select(func.count(User.id))) or 0
        if existing_count >= 1:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Registration is locked to single-owner mode.",
            )

    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        full_name=full_name.strip() or "Aravind",
        password_hash=hash_password(password),
        role="owner",
        is_active=True,
    )
    db.add(user)
    db.flush()

    _seed_initial_career_profile(db, user)

    raw_token = generate_session_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        user_agent=user_agent,
        ip_address=ip_address,
        expires_at=session_expiry_timestamp(),
    )
    db.add(session)
    db.flush()

    record_audit_event(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=str(user.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"email": user.email, "seeded_initial_profile": True},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(user)
    db.refresh(session)
    return user, session, raw_token


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    user_agent: str | None,
    ip_address: str | None,
    correlation_id: str,
) -> tuple[User, UserSession, str]:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))

    if not user or not user.password_hash or not verify_password(password, user.password_hash):
        record_audit_event(
            db,
            action="auth.login",
            resource_type="user",
            outcome="DENIED",
            actor_type="anonymous",
            actor_id=ip_address or "unknown",
            user_id=user.id if user else None,
            details={"email": normalized_email, "reason": "invalid_credentials"},
            correlation_id=correlation_id,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated.",
        )

    raw_token = generate_session_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        user_agent=user_agent,
        ip_address=ip_address,
        expires_at=session_expiry_timestamp(),
    )
    db.add(session)
    db.flush()

    record_audit_event(
        db,
        action="auth.login",
        resource_type="session",
        resource_id=str(session.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"ip_address": ip_address},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(session)
    return user, session, raw_token


def count_active_sessions(db: Session, user: User) -> int:
    now = datetime.now(UTC)
    return (
        db.scalar(
            select(func.count(UserSession.id)).where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
        )
        or 0
    )


def revoke_session(
    db: Session, *, user: User, session: UserSession, correlation_id: str
) -> None:
    session.revoked_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="auth.logout",
        resource_type="session",
        resource_id=str(session.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        correlation_id=correlation_id,
    )
    db.commit()


def revoke_all_sessions(db: Session, *, user: User, correlation_id: str) -> int:
    now = datetime.now(UTC)
    active_sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now

    record_audit_event(
        db,
        action="auth.logout_all",
        resource_type="user",
        resource_id=str(user.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"revoked_sessions_count": len(active_sessions)},
        correlation_id=correlation_id,
    )
    db.commit()
    return len(active_sessions)
