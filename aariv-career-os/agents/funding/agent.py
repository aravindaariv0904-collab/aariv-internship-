"""Agent 4 — Funding & Expense Coordination Agent.

Delegates strictly to Phase 3 `funding_engine.run_and_persist_funding_assessment`.
Never invents compensation or overrides priority rules.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.schemas import FundingAgentInput, FundingAgentItem, FundingAgentOutput
from app.models.opportunity import Opportunity
from app.models.user import User
from app.schemas.assessment import FundingCalculationInput
from app.services.funding_engine import run_and_persist_funding_assessment
from app.services.profile_service import get_current_profile


def run_funding_agent(
    db: Session,
    *,
    user: User,
    payload: FundingAgentInput,
    correlation_id: str,
) -> FundingAgentOutput:
    profile = get_current_profile(db, user)
    items: list[FundingAgentItem] = []
    auto_eligible = 0
    approval_required = 0
    excluded = 0

    for opp_id in payload.opportunity_ids:
        opp = db.scalar(select(Opportunity).where(Opportunity.id == opp_id))
        if not opp:
            continue

        defaults = (opp.raw_metadata or {}).get("funding_defaults") or {}
        stipend = Decimal(str(defaults.get("confirmed_stipend", opp.stipend_amount or "0.00")))
        stipend_confirmed = bool(
            defaults.get("stipend_is_confirmed", opp.stipend_amount is not None)
        )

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

        calc_input = FundingCalculationInput(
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

        # Delegate strictly to Phase 3 deterministic funding engine
        assessment = run_and_persist_funding_assessment(
            db,
            user=user,
            opportunity=opp,
            payload=calc_input,
            correlation_id=correlation_id,
        )

        if assessment.excluded:
            excluded += 1
        elif assessment.requires_explicit_approval:
            approval_required += 1
        else:
            auto_eligible += 1

        items.append(
            FundingAgentItem(
                opportunity_id=opp.id,
                assessment_id=assessment.id,
                funding_status=assessment.funding_status,
                priority_rank=assessment.priority_rank,
                net_benefit=assessment.net_benefit,
                currency=assessment.currency,
                policy_action=assessment.policy_action,
                requires_explicit_approval=assessment.requires_explicit_approval,
                excluded=assessment.excluded,
            )
        )

    return FundingAgentOutput(
        items=items,
        auto_submit_eligible_count=auto_eligible,
        approval_required_count=approval_required,
        excluded_count=excluded,
    )
