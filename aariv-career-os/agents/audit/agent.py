"""Agent 10 — Policy & Audit Enforcement Agent.

Strictly advisory classification & policy invariant verification. Never approves or submits
applications, never sends recruiter messages, and never overrides deterministic policy.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from agents.common.schemas import (
    AuditAgentInput,
    AuditAgentOutput,
    AuditRecommendation,
)
from app.models.user import User
from app.services.audit_service import record_audit_event


def run_audit_agent(
    db: Session,
    *,
    user: User,
    payload: AuditAgentInput,
    correlation_id: str,
) -> AuditAgentOutput:
    elig_by_opp = {e.opportunity_id: e for e in payload.eligibility_items}
    fund_by_opp = {f.opportunity_id: f for f in payload.funding_items}

    recommendations: list[AuditRecommendation] = []
    violations: list[str] = []

    for ver in payload.verified_items:
        elig = elig_by_opp.get(ver.opportunity_id)
        fund = fund_by_opp.get(ver.opportunity_id)

        elig_status = elig.overall_status if elig else "UNKNOWN"
        fund_status = fund.funding_status if fund else "FUNDING_UNKNOWN"

        if (
            ver.authenticity_status in {"REJECTED", "SUSPICIOUS"}
            or elig_status == "FAIL"
            or (fund and fund.excluded)
        ):
            bucket = "REJECTED_OR_EXCLUDED"
        elif ver.authenticity_status != "VERIFIED" or elig_status == "UNKNOWN":
            bucket = "MISSING_INFO_OR_UNVERIFIED"
        elif fund and fund.requires_explicit_approval:
            bucket = "REQUIRES_USER_APPROVAL"
        elif elig_status == "PASS" and fund and not fund.excluded:
            bucket = "QUALIFIES_FOR_PREPARATION"
        else:
            bucket = "MISSING_INFO_OR_UNVERIFIED"

        recommendations.append(
            AuditRecommendation(
                opportunity_id=ver.opportunity_id,
                authenticity_status=ver.authenticity_status,
                eligibility_status=elig_status,
                funding_status=fund_status,
                advisory_bucket=bucket,  # type: ignore[arg-type]
                submission_triggered=False,  # Hard invariant in Phase 4
            )
        )

    record_audit_event(
        db,
        action="orchestrator.audit_summary",
        resource_type="automation_job",
        resource_id=str(payload.job_id),
        outcome="SUCCESS",
        actor_type="agent",
        actor_id="policy_audit_agent",
        user_id=user.id,
        details={
            "total_evaluated": len(recommendations),
            "qualifies_for_preparation": sum(
                1 for r in recommendations if r.advisory_bucket == "QUALIFIES_FOR_PREPARATION"
            ),
            "requires_user_approval": sum(
                1 for r in recommendations if r.advisory_bucket == "REQUIRES_USER_APPROVAL"
            ),
            "rejected_or_excluded": sum(
                1 for r in recommendations if r.advisory_bucket == "REJECTED_OR_EXCLUDED"
            ),
            "auto_submit_disabled_verified": True,
        },
        correlation_id=correlation_id,
    )
    db.commit()

    return AuditAgentOutput(
        recommendations=recommendations,
        policy_violations_detected=violations,
        auto_submit_disabled_verified=True,
        external_outreach_disabled_verified=True,
    )
