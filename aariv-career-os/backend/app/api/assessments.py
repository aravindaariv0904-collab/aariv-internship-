"""Deterministic Eligibility Evaluation and Funding/Expense Calculator API endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.assessment import EligibilityAssessment, FundingAssessment
from app.models.opportunity import Opportunity
from app.models.profile import Skill
from app.models.user import User
from app.schemas.assessment import (
    CriterionEvaluation,
    EligibilityAssessmentResponse,
    EligibilityEvaluationRequest,
    FundingAssessmentResponse,
    FundingCalculationInput,
    FundingCalculationResult,
)
from app.services.eligibility_engine import run_and_persist_eligibility_assessment
from app.services.funding_engine import (
    calculate_funding_pure,
    run_and_persist_funding_assessment,
)
from app.services.profile_service import get_current_profile

router = APIRouter(tags=["assessments"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


def _load_opportunity_or_404(db: Session, opportunity_id: uuid.UUID) -> Opportunity:
    opp = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(Opportunity.id == opportunity_id)
    )
    if not opp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found."
        )
    return opp


@router.post(
    "/opportunities/{opportunity_id}/evaluate-eligibility",
    response_model=EligibilityAssessmentResponse,
)
def evaluate_opportunity_eligibility(
    opportunity_id: uuid.UUID,
    request: Request,
    payload: EligibilityEvaluationRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EligibilityAssessmentResponse:
    opp = _load_opportunity_or_404(db, opportunity_id)
    profile = get_current_profile(db, user)
    skills = list(db.scalars(select(Skill).where(Skill.user_id == user.id)).all())
    req = payload or EligibilityEvaluationRequest()
    return run_and_persist_eligibility_assessment(
        db,
        user=user,
        opportunity=opp,
        profile=profile,
        skills=skills,
        require_confirmed_cgpa=req.require_confirmed_cgpa,
        correlation_id=_correlation_id(request),
    )


@router.get(
    "/opportunities/{opportunity_id}/eligibility-history",
    response_model=list[EligibilityAssessmentResponse],
)
def get_eligibility_history(
    opportunity_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EligibilityAssessmentResponse]:
    _load_opportunity_or_404(db, opportunity_id)
    rows = db.scalars(
        select(EligibilityAssessment)
        .where(
            EligibilityAssessment.opportunity_id == opportunity_id,
            EligibilityAssessment.user_id == user.id,
        )
        .order_by(desc(EligibilityAssessment.assessed_at))
    ).all()

    results: list[EligibilityAssessmentResponse] = []
    for row in rows:
        data = row.assessment_json or {}
        criteria = [CriterionEvaluation.model_validate(c) for c in data.get("criteria", [])]
        results.append(
            EligibilityAssessmentResponse(
                id=row.id,
                opportunity_id=row.opportunity_id,
                user_id=row.user_id,
                profile_version=row.profile_version,
                overall_status=row.overall_status,  # type: ignore[arg-type]
                score=row.score,
                criteria=criteria,
                missing_information=list(data.get("missing_information", [])),
                blocking_reasons=list(data.get("blocking_reasons", [])),
                assessed_at=row.assessed_at,
            )
        )
    return results


@router.post(
    "/opportunities/{opportunity_id}/evaluate-funding",
    response_model=FundingAssessmentResponse,
)
def evaluate_opportunity_funding(
    opportunity_id: uuid.UUID,
    request: Request,
    payload: FundingCalculationInput | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FundingAssessmentResponse:
    opp = _load_opportunity_or_404(db, opportunity_id)
    if payload is None:
        # Derive conservative defaults from stored opportunity facts without inventing funding
        defaults = (opp.raw_metadata or {}).get("funding_defaults") or {}
        stipend = Decimal(str(defaults.get("confirmed_stipend", opp.stipend_amount or "0.00")))
        stipend_confirmed = bool(
            defaults.get("stipend_is_confirmed", opp.stipend_amount is not None)
        )
        profile = get_current_profile(db, user)
        loc_matches = True
        if (opp.country or "").lower() == "india" and opp.work_mode in {"hybrid", "onsite"}:
            if profile.remote_preference == "remote_only":
                loc_matches = False
            else:
                pref_locs = [loc.lower() for loc in (profile.preferred_locations or [])]
                loc_matches = any(
                    loc in opp.location.lower() or opp.location.lower() in loc
                    for loc in pref_locs
                    if "remote" not in loc
                )

        payload = FundingCalculationInput(
            currency=str(defaults.get("currency", opp.stipend_currency or "INR")),
            work_mode=opp.work_mode,  # type: ignore[arg-type]
            country=opp.country or "India",
            internship_type=opp.internship_type,  # type: ignore[arg-type]
            stipend_is_confirmed=stipend_confirmed,
            confirmed_stipend=stipend,
            confirmed_travel_support=Decimal(str(defaults.get("confirmed_travel_support", "0.00"))),
            confirmed_accommodation_support=Decimal(
                str(defaults.get("confirmed_accommodation_support", "0.00"))
            ),
            other_confirmed_support=Decimal(str(defaults.get("other_confirmed_support", "0.00"))),
            flight_cost=Decimal(str(defaults.get("flight_cost", "0.00"))),
            visa_cost=Decimal(str(defaults.get("visa_cost", "0.00"))),
            insurance_cost=Decimal(str(defaults.get("insurance_cost", "0.00"))),
            accommodation_cost=Decimal(str(defaults.get("accommodation_cost", "0.00"))),
            food_cost=Decimal(str(defaults.get("food_cost", "0.00"))),
            local_transport_cost=Decimal(str(defaults.get("local_transport_cost", "0.00"))),
            other_mandatory_cost=Decimal(str(defaults.get("other_mandatory_cost", "0.00"))),
            travel_coverage_confirmed=bool(defaults.get("travel_coverage_confirmed", False)),
            accommodation_coverage_confirmed=bool(
                defaults.get("accommodation_coverage_confirmed", False)
            ),
            location_matches_preference=loc_matches,
        )

    return run_and_persist_funding_assessment(
        db,
        user=user,
        opportunity=opp,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.get(
    "/opportunities/{opportunity_id}/funding-history",
    response_model=list[FundingAssessmentResponse],
)
def get_funding_history(
    opportunity_id: uuid.UUID,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FundingAssessmentResponse]:
    opp = _load_opportunity_or_404(db, opportunity_id)
    rows = db.scalars(
        select(FundingAssessment)
        .where(FundingAssessment.opportunity_id == opportunity_id)
        .order_by(desc(FundingAssessment.assessed_at))
    ).all()

    results: list[FundingAssessmentResponse] = []
    for row in rows:
        # Re-derive deterministic policy_action flags cleanly from stored status
        excluded = row.funding_status == "UNPAID_EXCLUDED"
        req_approval = row.funding_status in {
            "PARTIALLY_FUNDED",
            "UNFUNDED_TRAVEL_REQUIRED",
            "FUNDING_UNKNOWN",
        }
        action_map = {
            "PAID_REMOTE": "AUTO_SUBMIT_ELIGIBLE",
            "FULLY_FUNDED": "AUTO_SUBMIT_ELIGIBLE",
            "PAID_GOVERNMENT": "AUTO_SUBMIT_ELIGIBLE",
            "PAID_ONSITE": "AUTO_SUBMIT_IF_LOGISTICS_OK",
            "PARTIALLY_FUNDED": "REQUEST_APPROVAL",
            "UNFUNDED_TRAVEL_REQUIRED": "MANUAL_APPROVAL_ONLY",
            "UNPAID_EXCLUDED": "REJECT",
            "FUNDING_UNKNOWN": "REQUEST_APPROVAL",
        }
        results.append(
            FundingAssessmentResponse(
                id=row.id,
                opportunity_id=row.opportunity_id,
                currency=row.currency,
                stipend_total=row.stipend_total,
                travel_support=row.travel_support,
                accommodation_support=row.accommodation_support,
                other_support=row.other_support,
                visa_cost=row.visa_cost,
                insurance_cost=row.insurance_cost,
                travel_cost=row.travel_cost,
                living_cost=row.living_cost,
                other_cost=row.other_cost,
                net_benefit=row.net_benefit,
                funding_status=row.funding_status,
                priority_rank=row.priority_rank,
                policy_action=action_map.get(row.funding_status, "REQUEST_APPROVAL"),  # type: ignore[arg-type]
                requires_explicit_approval=req_approval,
                excluded=excluded,
                assumptions=list(row.assumptions or []),
                reasoning=f"Recorded assessment for {opp.employer_name} — {opp.title}.",
                assessed_at=row.assessed_at,
            )
        )
    return results


@router.post("/funding/calculate", response_model=FundingCalculationResult)
def calculate_funding_standalone(
    payload: FundingCalculationInput,
    _: User = Depends(get_current_user),
) -> FundingCalculationResult:
    """Stateless deterministic Funding & Expense calculator for interactive what-if modeling."""
    return calculate_funding_pure(payload)
