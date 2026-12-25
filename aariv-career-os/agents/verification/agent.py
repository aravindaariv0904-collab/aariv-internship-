"""Agent 2 — Authenticity Verification Agent.

Delegates strictly to Phase 2 `opportunity_service.ingest_opportunity` so authenticity rules
and duplicate-source provenance merging are never duplicated.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from agents.common.schemas import (
    VerificationInput,
    VerificationOutput,
    VerifiedOpportunityItem,
)
from app.models.user import User
from app.schemas.opportunity import OpportunityCreate, OpportunityRequirementInput
from app.services.audit_service import record_audit_event
from app.services.opportunity_service import ingest_opportunity


def run_verification_agent(
    db: Session,
    *,
    user: User,
    payload: VerificationInput,
    correlation_id: str,
) -> VerificationOutput:
    items: list[VerifiedOpportunityItem] = []
    verified_count = 0
    rejected_or_suspicious = 0
    unverified_count = 0
    merged_count = 0

    for cand in payload.candidates:
        if cand.prompt_injection_flags:
            record_audit_event(
                db,
                action="agent.prompt_injection_quarantined",
                resource_type="opportunity_candidate",
                outcome="FLAGGED",
                actor_type="agent",
                actor_id="verification_agent",
                user_id=user.id,
                details={
                    "employer": cand.employer_name,
                    "title": cand.title,
                    "flags": cand.prompt_injection_flags,
                    "application_url": cand.application_url,
                },
                correlation_id=correlation_id,
            )

        meta = dict(cand.raw_metadata or {})
        meta["extracted_requirements_provenance"] = [
            r.model_dump() for r in cand.extracted_requirements
        ]
        meta["prompt_injection_flags"] = cand.prompt_injection_flags

        opp_payload = OpportunityCreate(
            source_id=cand.source_id,
            employer_name=cand.employer_name,
            title=cand.title,
            description=cand.description,
            official_url=cand.official_url,
            application_url=cand.application_url,
            location=cand.location,
            country=cand.country,
            work_mode=cand.work_mode,
            internship_type=cand.internship_type,
            stipend_amount=cand.stipend_amount,
            stipend_currency=cand.stipend_currency,
            deadline=cand.deadline,
            source_type=cand.source_type,
            is_sample=cand.is_sample,
            raw_metadata=meta,
            requirements=[
                OpportunityRequirementInput(
                    requirement_type=r.requirement_type,
                    requirement_text=f"{r.requirement_text} [source: {r.source_url}]",
                    required_value=r.required_value,
                )
                for r in cand.extracted_requirements
            ],
        )

        # Delegate strictly to Phase 2 authoritative ingestion & authenticity verification
        opp, merged = ingest_opportunity(
            db, user=user, payload=opp_payload, correlation_id=correlation_id
        )

        if merged:
            merged_count += 1
        if opp.authenticity_status == "VERIFIED":
            verified_count += 1
        elif opp.authenticity_status in {"REJECTED", "SUSPICIOUS"}:
            rejected_or_suspicious += 1
        else:
            unverified_count += 1

        items.append(
            VerifiedOpportunityItem(
                opportunity_id=opp.id,
                employer_name=opp.employer_name,
                title=opp.title,
                authenticity_status=opp.authenticity_status,
                application_url_verified=opp.application_url_verified,
                duplicate_merged=merged,
                prompt_injection_flags=cand.prompt_injection_flags,
            )
        )

    return VerificationOutput(
        items=items,
        verified_count=verified_count,
        rejected_or_suspicious_count=rejected_or_suspicious,
        unverified_count=unverified_count,
        merged_duplicates_count=merged_count,
    )
