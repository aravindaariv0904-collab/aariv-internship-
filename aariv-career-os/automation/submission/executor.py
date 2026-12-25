"""Phase 6C — Controlled Mock-Portal Submission Executor with Policy Gate, Checkpoints & Audit Trail.

Restricted exclusively to local mock portals (127.0.0.1 / localhost) in Phase 6.
Real employer portals are deterministically blocked with REAL_PORTAL_DISABLED.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.models.application import Application, ApplicationEvent
from app.models.assessment import EligibilityAssessment, FundingAssessment
from app.models.governance import AuthorizationPolicy, AutomationJob
from app.models.opportunity import Opportunity
from app.models.profile import Resume
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.profile_service import get_current_profile
from automation.browser.browser_manager import RealPortalBlockedError
from automation.browser.session_manager import (
    BrowserSessionCheckpoint,
    load_browser_checkpoint,
    save_browser_checkpoint,
)
from automation.portal_adapters.base_adapter import (
    BasePortalAdapter,
    PortalApplicationPayload,
    SubmissionAttemptResult,
)
from automation.portal_adapters.mock_portal_adapter import MockPortalAdapter
from automation.portal_adapters.real_portal_stubs import (
    GenericAdapter,
    GreenhouseAdapter,
    LeverAdapter,
    WorkdayAdapter,
)
from automation.submission.authorization_gate import (
    AutoSubmitGateInput,
    can_auto_submit,
)


def select_portal_adapter(url: str) -> BasePortalAdapter:
    adapters: list[BasePortalAdapter] = [
        MockPortalAdapter(),
        GreenhouseAdapter(),
        LeverAdapter(),
        WorkdayAdapter(),
        GenericAdapter(),
    ]
    for adapter in adapters:
        if adapter.supports_url(url):
            return adapter
    return GenericAdapter()


def execute_mock_portal_submission(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    portal_url_override: str | None = None,
    portal_automation_permitted: bool = True,
    correlation_id: str | None = None,
    existing_job: AutomationJob | None = None,
    interrupt_after_step: str | None = None,
) -> tuple[SubmissionAttemptResult, AutomationJob]:
    """Run policy-gated submission against a local mock portal with checkpoints & verification."""
    corr_id = correlation_id or str(uuid.uuid4())

    app_rec = db.scalar(
        select(Application)
        .options(selectinload(Application.answers), selectinload(Application.events))
        .where(Application.id == application_id, Application.user_id == user.id)
    )
    if not app_rec:
        raise ValueError("Application not found or unauthorized.")

    opp = db.scalar(select(Opportunity).where(Opportunity.id == app_rec.opportunity_id))
    if not opp:
        raise ValueError("Opportunity not found.")

    target_url = (portal_url_override or opp.application_url).strip()

    # Create or resume AutomationJob
    now = datetime.now(UTC)
    if existing_job is not None:
        job = existing_job
        job.status = "RETRYING"
        job.retry_count = (job.retry_count or 0) + 1
        job.error_code = None
        checkpoint = load_browser_checkpoint(job) or BrowserSessionCheckpoint(portal_url=target_url)
    else:
        checkpoint = BrowserSessionCheckpoint(portal_url=target_url)
        job = AutomationJob(
            user_id=user.id,
            job_type="MOCK_SUBMISSION",
            status="RUNNING",
            scheduled_at=now,
            started_at=now,
            summary={"application_id": str(app_rec.id), "portal_url": target_url},
        )
        db.add(job)
        db.commit()
        db.refresh(job)

    # 1. Duplicate submission guard in PostgreSQL
    if app_rec.submitted_at is not None or app_rec.status == "SUBMITTED":
        result = SubmissionAttemptResult(
            outcome="DUPLICATE_DETECTED",
            verified_submitted=False,
            confirmation_reference=app_rec.confirmation_reference,
            reason="Application is already recorded as SUBMITTED in PostgreSQL; duplicate prevented.",
        )
        job.status = "COMPLETED"
        job.completed_at = datetime.now(UTC)
        job.error_code = "DUPLICATE_SUBMISSION_PREVENTED"
        record_audit_event(
            db,
            action="submission.duplicate_blocked",
            resource_type="application",
            resource_id=str(app_rec.id),
            outcome="BLOCKED",
            actor_type="agent",
            actor_id="submission_executor",
            user_id=user.id,
            details={"existing_reference": app_rec.confirmation_reference},
            correlation_id=corr_id,
        )
        db.commit()
        return result, job

    # 2. Load latest deterministic assessments, resume, and active policy
    resume = (
        db.scalar(select(Resume).where(Resume.id == app_rec.resume_id, Resume.user_id == user.id))
        if app_rec.resume_id
        else None
    )
    policy = db.scalar(
        select(AuthorizationPolicy)
        .where(AuthorizationPolicy.user_id == user.id, AuthorizationPolicy.active.is_(True))
        .order_by(desc(AuthorizationPolicy.policy_version))
    )
    latest_elig = db.scalar(
        select(EligibilityAssessment)
        .where(
            EligibilityAssessment.opportunity_id == opp.id,
            EligibilityAssessment.user_id == user.id,
        )
        .order_by(desc(EligibilityAssessment.assessed_at))
        .limit(1)
    )
    latest_fund = db.scalar(
        select(FundingAssessment)
        .where(FundingAssessment.opportunity_id == opp.id)
        .order_by(desc(FundingAssessment.assessed_at))
        .limit(1)
    )

    answers = list(app_rec.answers or [])
    all_answers_verified = bool(
        answers
        and all(
            a.verification_status == "VERIFIED" and a.draft_status == "DRAFT_READY" for a in answers
        )
    )
    no_unresolved = not any(
        a.draft_status in {"BLOCKED", "USER_INPUT_REQUIRED", "INSUFFICIENT_EVIDENCE"}
        for a in answers
    )
    no_unapproved_legal = not any(
        a.question_type == "legal_declaration" and a.user_review_status != "APPROVED"
        for a in answers
    )

    funding_status = latest_fund.funding_status if latest_fund else "FUNDING_UNKNOWN"
    funding_excluded = funding_status == "UNPAID_EXCLUDED"
    funding_req_approval = funding_status in {
        "PARTIALLY_FUNDED",
        "UNFUNDED_TRAVEL_REQUIRED",
        "FUNDING_UNKNOWN",
    }

    gate_decision = can_auto_submit(
        AutoSubmitGateInput(
            opportunity_authenticity_status=opp.authenticity_status,
            application_url_verified=opp.application_url_verified,
            eligibility_overall_status=latest_elig.overall_status if latest_elig else "UNKNOWN",
            funding_category=funding_status,
            funding_excluded=funding_excluded,
            funding_requires_explicit_approval=funding_req_approval,
            allowed_funding_categories=list(policy.allowed_opportunity_categories) if policy else [],
            preparation_status=app_rec.preparation_status,
            all_answers_verified=all_answers_verified,
            resume_approved=bool(resume and resume.approved),
            resume_extraction_status=resume.extraction_status if resume else "MISSING",
            no_unresolved_fields=no_unresolved,
            no_unapproved_legal_declarations=no_unapproved_legal,
            no_duplicate_submission=True,
            portal_automation_permitted=portal_automation_permitted,
            policy_automation_enabled=bool(policy and policy.automation_enabled),
            policy_auto_submit_enabled=bool(policy and policy.auto_submit_enabled),
        )
    )

    if not gate_decision.allowed:
        result = SubmissionAttemptResult(
            outcome="POLICY_DENIED",
            verified_submitted=False,
            reason=(
                "Deterministic authorization gate denied submission: "
                + ", ".join(gate_decision.failed_conditions)
            ),
        )
        job.status = "FAILED"
        job.completed_at = datetime.now(UTC)
        job.error_code = "POLICY_GATE_DENIED"
        record_audit_event(
            db,
            action="submission.policy_denied",
            resource_type="application",
            resource_id=str(app_rec.id),
            outcome="DENIED",
            actor_type="agent",
            actor_id="authorization_gate",
            user_id=user.id,
            details={"failed_conditions": gate_decision.failed_conditions},
            correlation_id=corr_id,
        )
        db.commit()
        return result, job

    # 3. Select portal adapter (blocks any real external employer URL!)
    adapter = select_portal_adapter(target_url)
    profile = get_current_profile(db, user)
    assert resume is not None  # Guaranteed by authorization gate

    payload = PortalApplicationPayload(
        portal_url=target_url,
        full_name=user.full_name,
        email=profile.contact_email or user.email,
        github_url=profile.github_url,
        approved_answers={a.question: a.answer for a in answers},
        expected_resume_sha256=resume.file_hash,
    )

    class _SimulatedSessionInterrupt(RuntimeError):
        pass

    on_step: Callable[[str, dict], None]

    def _on_step(step_name: str, data: dict) -> None:
        checkpoint.step = step_name  # type: ignore[assignment]
        if step_name == "RESUME_UPLOADED":
            checkpoint.resume_sha256_uploaded = data.get("resume_sha256")
        if step_name == "SUBMIT_ATTEMPTED":
            checkpoint.submit_clicked = True
        if step_name == "VERIFIED":
            checkpoint.confirmation_reference = data.get("confirmation_reference")
        save_browser_checkpoint(db, job, checkpoint)
        if interrupt_after_step and step_name == interrupt_after_step:
            raise _SimulatedSessionInterrupt(f"Simulated worker interruption after {step_name}.")

    on_step = _on_step

    try:
        result = adapter.execute_submission(payload=payload, resume=resume, on_step=on_step)
    except RealPortalBlockedError as exc:
        result = SubmissionAttemptResult(
            outcome="REAL_PORTAL_DISABLED",
            verified_submitted=False,
            reason=str(exc),
        )
    except _SimulatedSessionInterrupt as exc:
        checkpoint.last_error = str(exc)
        save_browser_checkpoint(db, job, checkpoint)
        job.status = "FAILED"
        job.error_code = "SESSION_INTERRUPTED"
        db.add(
            ApplicationEvent(
                application_id=app_rec.id,
                event_type="SUBMISSION_SESSION_INTERRUPTED",
                event_details={"last_step": checkpoint.step, "reason": str(exc)},
            )
        )
        record_audit_event(
            db,
            action="submission.session_interrupted",
            resource_type="application",
            resource_id=str(app_rec.id),
            outcome="FAILED",
            actor_type="agent",
            actor_id=adapter.adapter_name,
            user_id=user.id,
            details={"last_step": checkpoint.step},
            correlation_id=corr_id,
        )
        db.commit()
        return (
            SubmissionAttemptResult(
                outcome="SESSION_INTERRUPTED",
                verified_submitted=False,
                reason=str(exc),
            ),
            job,
        )

    # 4. Persist verified outcome cleanly in PostgreSQL (NEVER mark SUBMITTED unless verified!)
    if result.verified_submitted and result.outcome == "SUBMITTED_VERIFIED":
        app_rec.status = "SUBMITTED"
        app_rec.submitted_at = datetime.now(UTC)
        app_rec.confirmation_reference = result.confirmation_reference
        app_rec.confirmation_evidence = {
            "portal_status": result.portal_status,
            "resume_hash_verified": result.resume_hash_verified,
            "verification_signals": result.verification_signals,
            "adapter": adapter.adapter_name,
        }
        job.status = "COMPLETED"
        job.completed_at = datetime.now(UTC)
        job.error_code = None
        event_type = "SUBMISSION_VERIFIED"
        audit_action = "submission.verified"
        audit_outcome = "SUCCESS"
    else:
        # Never mark SUBMITTED on handoff, failure, duplicate, or unverified click!
        job.status = "FAILED" if result.outcome == "SUBMISSION_FAILED" else "PAUSED"
        job.completed_at = datetime.now(UTC)
        job.error_code = result.outcome
        event_type = f"SUBMISSION_{result.outcome}"
        audit_action = f"submission.{result.outcome.lower()}"
        audit_outcome = "HANDOFF" if result.outcome.startswith("HANDOFF_") else "FAILED"

    db.add(
        ApplicationEvent(
            application_id=app_rec.id,
            event_type=event_type,
            event_details=result.model_dump(mode="json"),
        )
    )
    record_audit_event(
        db,
        action=audit_action,
        resource_type="application",
        resource_id=str(app_rec.id),
        outcome=audit_outcome,
        actor_type="agent",
        actor_id=adapter.adapter_name,
        user_id=user.id,
        details={
            "outcome": result.outcome,
            "confirmation_reference": result.confirmation_reference,
            "resume_hash_verified": result.resume_hash_verified,
        },
        correlation_id=corr_id,
    )
    db.commit()
    db.refresh(job)
    return result, job
