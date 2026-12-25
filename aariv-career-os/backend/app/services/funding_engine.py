"""Deterministic Funding, Expense, and Priority Classification Engine.

Uses exact Decimal math. Never treats unconfirmed reimbursement as confirmed support.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.assessment import FundingAssessment
from app.models.opportunity import Opportunity
from app.models.user import User
from app.schemas.assessment import (
    FundingAssessmentResponse,
    FundingCalculationInput,
    FundingCalculationResult,
    FundingPolicyAction,
    FundingStatus,
)
from app.services.audit_service import record_audit_event

GOV_TYPES = {"government", "aicte", "public_sector"}


def calculate_funding_pure(data: FundingCalculationInput) -> FundingCalculationResult:
    """Deterministically compute net financial benefit, funding category, and priority tier."""
    assumptions = list(data.unverified_assumptions)

    effective_stipend = data.confirmed_stipend if data.stipend_is_confirmed else Decimal("0.00")
    if not data.stipend_is_confirmed:
        assumptions.append("Stipend is unconfirmed and excluded from guaranteed financial support.")

    total_confirmed_support = (
        effective_stipend
        + data.confirmed_travel_support
        + data.confirmed_accommodation_support
        + data.other_confirmed_support
    ).quantize(Decimal("0.01"))

    unavoidable_expenses = (
        data.flight_cost
        + data.visa_cost
        + data.insurance_cost
        + data.accommodation_cost
        + data.food_cost
        + data.local_transport_cost
        + data.other_mandatory_cost
    ).quantize(Decimal("0.01"))

    net_benefit = (total_confirmed_support - unavoidable_expenses).quantize(Decimal("0.01"))

    is_gov = data.internship_type in GOV_TYPES
    is_india = data.country.strip().lower() == "india"
    is_international = not is_india

    funding_status: FundingStatus
    priority_rank: int | None
    policy_action: FundingPolicyAction
    requires_explicit_approval: bool
    excluded = False
    reasoning: str

    # Rule: Unpaid government or AICTE internships are strictly excluded
    if is_gov and effective_stipend <= Decimal("0.00"):
        funding_status = "UNPAID_EXCLUDED"
        priority_rank = None
        policy_action = "REJECT"
        requires_explicit_approval = False
        excluded = True
        reasoning = (
            "Excluded by policy: unpaid government, public-sector, or AICTE internships are rejected."
        )
    # Priority 1: Paid remote internships (India or international)
    elif data.work_mode == "remote" and effective_stipend > Decimal("0.00"):
        funding_status = "PAID_REMOTE"
        priority_rank = 1
        policy_action = "AUTO_SUBMIT_ELIGIBLE"
        requires_explicit_approval = False
        reasoning = (
            f"Priority 1: Paid remote internship with confirmed stipend {effective_stipend} "
            f"{data.currency} and net benefit {net_benefit} {data.currency}."
        )
    # Priority 3: Paid government/public-sector/AICTE (non-remote or remote already handled above if remote)
    elif is_gov and effective_stipend > Decimal("0.00"):
        funding_status = "PAID_GOVERNMENT"
        priority_rank = 3
        policy_action = "AUTO_SUBMIT_ELIGIBLE"
        requires_explicit_approval = False
        reasoning = (
            f"Priority 3: Paid government/public-sector internship with confirmed stipend "
            f"{effective_stipend} {data.currency}."
        )
    # International requiring physical travel (hybrid or onsite outside India)
    elif is_international and data.work_mode in {"hybrid", "onsite"}:
        if total_confirmed_support <= Decimal("0.00"):
            funding_status = "UNFUNDED_TRAVEL_REQUIRED"
            priority_rank = 6
            policy_action = "MANUAL_APPROVAL_ONLY"
            requires_explicit_approval = True
            reasoning = (
                f"Priority 6: Unfunded international internship requiring travel with estimated "
                f"unavoidable expenses of {unavoidable_expenses} {data.currency}. Never auto-submit."
            )
        elif (
            net_benefit >= Decimal("0.00")
            and data.travel_coverage_confirmed
            and data.accommodation_coverage_confirmed
        ):
            funding_status = "FULLY_FUNDED"
            priority_rank = 2
            policy_action = "AUTO_SUBMIT_ELIGIBLE"
            requires_explicit_approval = False
            reasoning = (
                f"Priority 2: Verified fully funded international internship covering travel and "
                f"accommodation with non-negative net benefit ({net_benefit} {data.currency})."
            )
        else:
            funding_status = "PARTIALLY_FUNDED"
            priority_rank = 5
            policy_action = "REQUEST_APPROVAL"
            requires_explicit_approval = True
            if not data.travel_coverage_confirmed:
                assumptions.append("International flight/travel reimbursement is not confirmed.")
            if not data.accommodation_coverage_confirmed:
                assumptions.append("International accommodation support is not confirmed.")
            reasoning = (
                f"Priority 5: Partially funded international internship (net benefit {net_benefit} "
                f"{data.currency}). Explicit user approval required before submitting."
            )
    # Priority 4: Paid India hybrid / on-site
    elif is_india and data.work_mode in {"hybrid", "onsite"} and effective_stipend > Decimal("0.00"):
        funding_status = "PAID_ONSITE"
        priority_rank = 4
        if data.location_matches_preference:
            policy_action = "AUTO_SUBMIT_IF_LOGISTICS_OK"
            requires_explicit_approval = False
            reasoning = (
                f"Priority 4: Paid India {data.work_mode} internship matching preferred logistics "
                f"(stipend {effective_stipend} {data.currency})."
            )
        else:
            policy_action = "REQUEST_APPROVAL"
            requires_explicit_approval = True
            assumptions.append(
                "India on-site/hybrid location does not match current preferred locations/remote preference."
            )
            reasoning = (
                "Priority 4: Paid India on-site/hybrid internship requires approval because "
                "location/logistics are outside current preferences."
            )
    else:
        funding_status = "FUNDING_UNKNOWN"
        priority_rank = None
        policy_action = "REQUEST_APPROVAL"
        requires_explicit_approval = True
        assumptions.append("Confirmed compensation terms are missing or unpaid.")
        reasoning = (
            "Funding terms could not be verified as paid/funded; requires explicit user review."
        )

    return FundingCalculationResult(
        currency=data.currency.upper(),
        total_confirmed_support=total_confirmed_support,
        unavoidable_expenses=unavoidable_expenses,
        net_financial_benefit=net_benefit,
        funding_status=funding_status,
        priority_rank=priority_rank,
        policy_action=policy_action,
        requires_explicit_approval=requires_explicit_approval,
        excluded=excluded,
        assumptions=assumptions,
        reasoning=reasoning,
    )


def run_and_persist_funding_assessment(
    db: Session,
    *,
    user: User,
    opportunity: Opportunity,
    payload: FundingCalculationInput,
    correlation_id: str,
) -> FundingAssessmentResponse:
    result = calculate_funding_pure(payload)
    living_total = (
        payload.accommodation_cost + payload.food_cost + payload.local_transport_cost
    ).quantize(Decimal("0.01"))

    record = FundingAssessment(
        opportunity_id=opportunity.id,
        currency=result.currency,
        stipend_total=payload.confirmed_stipend if payload.stipend_is_confirmed else Decimal("0.00"),
        travel_support=payload.confirmed_travel_support,
        accommodation_support=payload.confirmed_accommodation_support,
        other_support=payload.other_confirmed_support,
        visa_cost=payload.visa_cost,
        insurance_cost=payload.insurance_cost,
        travel_cost=payload.flight_cost,
        living_cost=living_total,
        other_cost=payload.other_mandatory_cost,
        net_benefit=result.net_financial_benefit,
        funding_status=result.funding_status,
        priority_rank=result.priority_rank,
        assumptions=result.assumptions,
    )
    db.add(record)
    db.flush()

    record_audit_event(
        db,
        action="funding.evaluate",
        resource_type="funding_assessment",
        resource_id=str(record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "opportunity_id": str(opportunity.id),
            "funding_status": result.funding_status,
            "priority_rank": result.priority_rank,
            "net_benefit": str(result.net_financial_benefit),
            "policy_action": result.policy_action,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(record)

    return FundingAssessmentResponse(
        id=record.id,
        opportunity_id=record.opportunity_id,
        currency=record.currency,
        stipend_total=record.stipend_total,
        travel_support=record.travel_support,
        accommodation_support=record.accommodation_support,
        other_support=record.other_support,
        visa_cost=record.visa_cost,
        insurance_cost=record.insurance_cost,
        travel_cost=record.travel_cost,
        living_cost=record.living_cost,
        other_cost=record.other_cost,
        net_benefit=record.net_benefit,
        funding_status=record.funding_status,
        priority_rank=record.priority_rank,
        policy_action=result.policy_action,
        requires_explicit_approval=result.requires_explicit_approval,
        excluded=result.excluded,
        assumptions=result.assumptions,
        reasoning=result.reasoning,
        assessed_at=record.assessed_at,
    )
