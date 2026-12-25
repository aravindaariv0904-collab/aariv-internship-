"""Authorization policies, audit logs, data export, and account deletion endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import clear_session_cookie, get_current_user
from app.models.governance import AuditLog, AuthorizationPolicy
from app.models.profile import CareerProfile, Certification, Project, Skill
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.governance import (
    AccountDeleteRequest,
    AuditLogResponse,
    AuthorizationPolicyResponse,
    AuthorizationPolicyUpdate,
)
from app.schemas.profile import (
    CareerProfileResponse,
    CertificationResponse,
    ProjectResponse,
    SkillResponse,
)
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["governance"])

DELETE_CONFIRM_PHRASE = "DELETE MY AARIV CAREER OS DATA"


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


def _get_active_policy(db: Session, user: User) -> AuthorizationPolicy:
    policy = db.scalar(
        select(AuthorizationPolicy)
        .where(AuthorizationPolicy.user_id == user.id, AuthorizationPolicy.active.is_(True))
        .order_by(desc(AuthorizationPolicy.policy_version))
    )
    if not policy:
        policy = AuthorizationPolicy(
            user_id=user.id,
            policy_version=1,
            automation_enabled=False,
            auto_submit_enabled=False,
            active=True,
        )
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return policy


@router.get("/policy", response_model=AuthorizationPolicyResponse)
def get_policy(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthorizationPolicyResponse:
    policy = _get_active_policy(db, user)
    return AuthorizationPolicyResponse.model_validate(policy)


@router.put("/policy", response_model=AuthorizationPolicyResponse)
def update_policy(
    payload: AuthorizationPolicyUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthorizationPolicyResponse:
    current = _get_active_policy(db, user)
    current.active = False
    next_version = current.policy_version + 1

    # Safety invariant: auto-submit cannot be enabled if global automation is paused
    effective_auto_submit = payload.auto_submit_enabled if payload.automation_enabled else False

    new_policy = AuthorizationPolicy(
        user_id=user.id,
        policy_version=next_version,
        automation_enabled=payload.automation_enabled,
        auto_submit_enabled=effective_auto_submit,
        allowed_opportunity_categories=payload.allowed_opportunity_categories,
        funding_rules=payload.funding_rules or current.funding_rules,
        allowed_submission_conditions=(
            payload.allowed_submission_conditions or current.allowed_submission_conditions
        ),
        exception_rules=payload.exception_rules or current.exception_rules,
        active=True,
    )
    db.add(new_policy)
    db.flush()

    record_audit_event(
        db,
        action="policy.update",
        resource_type="authorization_policy",
        resource_id=str(new_policy.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "policy_version": next_version,
            "automation_enabled": new_policy.automation_enabled,
            "auto_submit_enabled": new_policy.auto_submit_enabled,
        },
        correlation_id=_correlation_id(request),
    )
    db.commit()
    db.refresh(new_policy)
    return AuthorizationPolicyResponse.model_validate(new_policy)


@router.post("/policy/pause", response_model=AuthorizationPolicyResponse)
def pause_automation(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthorizationPolicyResponse:
    """Immediate global kill switch: pause all automation and auto-submission."""
    current = _get_active_policy(db, user)
    current.automation_enabled = False
    current.auto_submit_enabled = False
    record_audit_event(
        db,
        action="policy.pause_all",
        resource_type="authorization_policy",
        resource_id=str(current.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"policy_version": current.policy_version},
        correlation_id=_correlation_id(request),
    )
    db.commit()
    db.refresh(current)
    return AuthorizationPolicyResponse.model_validate(current)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.user_id == user.id)
        .order_by(desc(AuditLog.timestamp))
        .limit(limit)
    ).all()
    return [AuditLogResponse.model_validate(log) for log in logs]


@router.get("/account/export")
def export_career_data(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Export all user career records in portable JSON format (never includes password hashes)."""
    profiles = db.scalars(
        select(CareerProfile)
        .where(CareerProfile.user_id == user.id)
        .order_by(desc(CareerProfile.profile_version))
    ).all()
    skills = db.scalars(select(Skill).where(Skill.user_id == user.id)).all()
    projects = db.scalars(select(Project).where(Project.user_id == user.id)).all()
    certs = db.scalars(select(Certification).where(Certification.user_id == user.id)).all()
    policy = _get_active_policy(db, user)
    audit_logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.user_id == user.id)
        .order_by(desc(AuditLog.timestamp))
        .limit(500)
    ).all()

    record_audit_event(
        db,
        action="account.export",
        resource_type="user",
        resource_id=str(user.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        correlation_id=_correlation_id(request),
    )
    db.commit()

    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "account": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "created_at": user.created_at.isoformat(),
        },
        "career_profiles": [
            CareerProfileResponse.model_validate(p).model_dump(mode="json") for p in profiles
        ],
        "skills": [SkillResponse.model_validate(s).model_dump(mode="json") for s in skills],
        "projects": [ProjectResponse.model_validate(p).model_dump(mode="json") for p in projects],
        "certifications": [
            CertificationResponse.model_validate(c).model_dump(mode="json") for c in certs
        ],
        "active_policy": AuthorizationPolicyResponse.model_validate(policy).model_dump(mode="json"),
        "audit_logs": [
            AuditLogResponse.model_validate(a).model_dump(mode="json") for a in audit_logs
        ],
    }


@router.delete("/account", response_model=MessageResponse)
def delete_account(
    payload: AccountDeleteRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if payload.confirm_phrase.strip() != DELETE_CONFIRM_PHRASE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f'Confirmation phrase must exactly match "{DELETE_CONFIRM_PHRASE}".',
        )

    user_id = user.id
    record_audit_event(
        db,
        action="account.delete",
        resource_type="user",
        resource_id=str(user_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user_id),
        user_id=None,  # Preserve anonymized audit tombstone after cascade delete
        details={"deleted_user_id": str(user_id)},
        correlation_id=_correlation_id(request),
    )
    db.delete(user)
    db.commit()
    clear_session_cookie(response)
    return MessageResponse(message="Account and associated personal career records deleted.")
