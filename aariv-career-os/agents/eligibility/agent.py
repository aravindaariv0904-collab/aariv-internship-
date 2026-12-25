"""Agent 3 — Eligibility Coordination Agent.

Delegates strictly to Phase 3 `eligibility_engine.run_and_persist_eligibility_assessment`.
Never overrides PASS / FAIL / UNKNOWN outcomes.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from agents.common.schemas import (
    EligibilityAgentInput,
    EligibilityAgentItem,
    EligibilityAgentOutput,
)
from app.models.opportunity import Opportunity
from app.models.profile import Skill
from app.models.user import User
from app.services.eligibility_engine import run_and_persist_eligibility_assessment
from app.services.profile_service import get_current_profile


def run_eligibility_agent(
    db: Session,
    *,
    user: User,
    payload: EligibilityAgentInput,
    correlation_id: str,
) -> EligibilityAgentOutput:
    profile = get_current_profile(db, user)
    skills = list(db.scalars(select(Skill).where(Skill.user_id == user.id)).all())

    items: list[EligibilityAgentItem] = []
    pass_count = 0
    fail_count = 0
    unknown_count = 0

    for opp_id in payload.opportunity_ids:
        opp = db.scalar(
            select(Opportunity)
            .options(selectinload(Opportunity.requirements))
            .where(Opportunity.id == opp_id)
        )
        if not opp:
            continue

        # Delegate strictly to Phase 3 deterministic eligibility engine
        assessment = run_and_persist_eligibility_assessment(
            db,
            user=user,
            opportunity=opp,
            profile=profile,
            skills=skills,
            require_confirmed_cgpa=payload.require_confirmed_cgpa,
            correlation_id=correlation_id,
        )

        if assessment.overall_status == "PASS":
            pass_count += 1
        elif assessment.overall_status == "FAIL":
            fail_count += 1
        else:
            unknown_count += 1

        items.append(
            EligibilityAgentItem(
                opportunity_id=opp.id,
                assessment_id=assessment.id,
                overall_status=assessment.overall_status,
                score=assessment.score,
                blocking_reasons=assessment.blocking_reasons,
            )
        )

    return EligibilityAgentOutput(
        items=items,
        pass_count=pass_count,
        fail_count=fail_count,
        unknown_count=unknown_count,
    )
