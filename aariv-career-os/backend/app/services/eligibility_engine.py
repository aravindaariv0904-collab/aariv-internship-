"""Deterministic Python Eligibility Engine (PASS / FAIL / UNKNOWN with evidence).

LLMs must never override these rules. UNKNOWN is never silently converted to PASS.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.models.assessment import EligibilityAssessment
from app.models.opportunity import Opportunity, OpportunityRequirement
from app.models.profile import CareerProfile, Skill
from app.models.user import User
from app.schemas.assessment import (
    CriterionEvaluation,
    EligibilityAssessmentResponse,
    RequirementState,
)
from app.services.audit_service import record_audit_event

RELEVANT_ROLE_TERMS = (
    "software",
    "ai ",
    "ai/",
    "artificial intelligence",
    "machine learning",
    "ml ",
    "ml/",
    "generative ai",
    "genai",
    "llm",
    "agent",
    "data science",
    "backend",
    "full stack",
    "fullstack",
    "research",
    "engineer",
    "developer",
    "sde",
    "swe",
)

NON_TECHNICAL_NOISE_TERMS = (
    "sales intern",
    "telecalling",
    "campus ambassador",
    "social media marketing",
    "hr intern",
    "business development",
    "cold calling",
)


SKILL_CANONICAL_ALIASES: dict[str, str] = {
    "llm": "large language models",
    "llms": "large language models",
    "large language model": "large language models",
    "ai": "artificial intelligence",
    "ml": "machine learning",
    "genai": "generative ai",
    "gen ai": "generative ai",
    "cpp": "c++",
    "nextjs": "next.js",
}


def _normalize_skill(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9+#.]+", " ", name.lower()).strip()
    return SKILL_CANONICAL_ALIASES.get(cleaned, cleaned)


def _parse_years(raw: str) -> list[int]:
    return [int(y) for y in re.findall(r"\b(20\d{2})\b", raw)]


def _parse_decimal(raw: str) -> Decimal | None:
    match = re.search(r"(\d+(?:\.\d+)?)", raw)
    if not match:
        return None
    try:
        return Decimal(match.group(1))
    except InvalidOperation:
        return None


def _evaluate_authenticity_criterion(opportunity: Opportunity) -> CriterionEvaluation:
    status_val = opportunity.authenticity_status
    if status_val == "VERIFIED" and opportunity.application_url_verified:
        return CriterionEvaluation(
            criterion="employer_authenticity",
            status="PASS",
            required="VERIFIED employer & application URL",
            observed=f"{status_val} (app_url_verified={opportunity.application_url_verified})",
            evidence=opportunity.authenticity_notes or "Verified official employer domain/ATS.",
        )
    if status_val in {"REJECTED", "SUSPICIOUS"}:
        return CriterionEvaluation(
            criterion="employer_authenticity",
            status="FAIL",
            required="VERIFIED employer & application URL",
            observed=status_val,
            evidence=opportunity.authenticity_notes or "Opportunity failed authenticity checks.",
        )
    return CriterionEvaluation(
        criterion="employer_authenticity",
        status="UNKNOWN",
        required="VERIFIED employer & application URL",
        observed=status_val,
        evidence=opportunity.authenticity_notes
        or "Employer authenticity has not been verified yet.",
    )


def _evaluate_deadline(opportunity: Opportunity, now: datetime) -> CriterionEvaluation:
    if opportunity.deadline is None:
        return CriterionEvaluation(
            criterion="deadline",
            status="UNKNOWN",
            material=False,
            required="Active application deadline",
            observed="Not specified",
            evidence="Application deadline is not listed; verify portal is still accepting submissions.",
        )
    deadline_utc = (
        opportunity.deadline
        if opportunity.deadline.tzinfo is not None
        else opportunity.deadline.replace(tzinfo=UTC)
    )
    if deadline_utc < now:
        return CriterionEvaluation(
            criterion="deadline",
            status="FAIL",
            material=True,
            required=f"Before {deadline_utc.isoformat()}",
            observed=f"Current UTC time {now.isoformat()}",
            evidence="Application deadline has already passed.",
        )
    return CriterionEvaluation(
        criterion="deadline",
        status="PASS",
        material=True,
        required=f"Before {deadline_utc.isoformat()}",
        observed=f"Open ({(deadline_utc - now).days} days remaining)",
        evidence="Application window is currently open.",
    )


def _evaluate_role_relevance(opportunity: Opportunity) -> CriterionEvaluation:
    title_l = f" {opportunity.title.lower()} "
    desc_l = f" {opportunity.description.lower()} "

    if any(bad in title_l for bad in NON_TECHNICAL_NOISE_TERMS):
        return CriterionEvaluation(
            criterion="role_relevance",
            status="FAIL",
            required="Genuine SWE / AI / ML / GenAI technical role",
            observed=opportunity.title,
            evidence="Role title indicates a non-technical sales/marketing/ambassador position.",
        )

    matched = [term.strip() for term in RELEVANT_ROLE_TERMS if term in title_l or term in desc_l]
    if matched:
        return CriterionEvaluation(
            criterion="role_relevance",
            status="PASS",
            required="Genuine SWE / AI / ML / GenAI technical role",
            observed=", ".join(sorted(set(matched))[:5]),
            evidence="Role responsibilities align with Software Engineering / AI & ML direction.",
        )
    return CriterionEvaluation(
        criterion="role_relevance",
        status="UNKNOWN",
        required="Genuine SWE / AI / ML / GenAI technical role",
        observed=opportunity.title,
        evidence="Insufficient technical role evidence in title/description to confirm relevance.",
    )


def _evaluate_requirement(
    req: OpportunityRequirement,
    profile: CareerProfile,
    user_skills: list[Skill],
    *,
    require_confirmed_cgpa: bool,
) -> CriterionEvaluation:
    rtype = req.requirement_type.lower().strip()
    raw_val = (req.required_value or req.requirement_text or "").strip()

    if rtype == "degree":
        profile_deg = f"{profile.degree} {profile.discipline} {profile.specialization or ''}".lower()
        target = raw_val.lower()
        if any(
            tok in profile_deg
            for tok in ("b.tech", "bachelor", "computer science", "cse", "ai")
            if tok in target or target in profile_deg
        ):
            return CriterionEvaluation(
                criterion="degree",
                status="PASS",
                required=raw_val,
                observed=f"{profile.degree} ({profile.discipline})",
                evidence="Degree and discipline satisfy stated requirement.",
            )
        if any(higher in target for higher in ("phd", "doctorate", "master only", "m.tech only")):
            return CriterionEvaluation(
                criterion="degree",
                status="FAIL",
                required=raw_val,
                observed=profile.degree,
                evidence="Opportunity strictly requires a postgraduate/doctoral degree.",
            )
        return CriterionEvaluation(
            criterion="degree",
            status="UNKNOWN",
            required=raw_val,
            observed=f"{profile.degree} ({profile.discipline})",
            evidence="Could not deterministically verify degree compatibility.",
        )

    if rtype == "graduation_year":
        allowed_years = _parse_years(raw_val)
        if not allowed_years:
            return CriterionEvaluation(
                criterion="graduation_year",
                status="UNKNOWN",
                required=raw_val,
                observed=str(profile.graduation_year),
                evidence="Graduation year restriction text did not include explicit numeric years.",
            )
        if "-" in raw_val and len(allowed_years) == 2:
            lo, hi = min(allowed_years), max(allowed_years)
            matched = lo <= profile.graduation_year <= hi
        else:
            matched = profile.graduation_year in allowed_years
        return CriterionEvaluation(
            criterion="graduation_year",
            status="PASS" if matched else "FAIL",
            required=raw_val,
            observed=str(profile.graduation_year),
            evidence=(
                f"Graduation year {profile.graduation_year} matches required cohort ({raw_val})."
                if matched
                else f"Graduation year {profile.graduation_year} is outside required cohort ({raw_val})."
            ),
        )

    if rtype == "cgpa":
        cutoff = _parse_decimal(raw_val)
        if cutoff is None:
            return CriterionEvaluation(
                criterion="cgpa",
                status="UNKNOWN",
                required=raw_val,
                observed=str(profile.cgpa) if profile.cgpa is not None else "Missing",
                evidence="Could not parse numeric CGPA cutoff from requirement.",
            )
        if profile.cgpa is None:
            return CriterionEvaluation(
                criterion="cgpa",
                status="UNKNOWN",
                required=f">= {cutoff}",
                observed="Missing",
                evidence="User profile has no recorded CGPA; cannot verify cutoff.",
            )
        # Normalize 4.0 scale cutoffs to 10.0 scale when profile uses 10-point scale
        effective_cutoff = cutoff
        if cutoff <= Decimal("4.00") and profile.cgpa_scale == Decimal("10.00"):
            effective_cutoff = (cutoff / Decimal("4.00")) * Decimal("10.00")

        if profile.cgpa < effective_cutoff:
            return CriterionEvaluation(
                criterion="cgpa",
                status="FAIL",
                required=f">= {cutoff}",
                observed=f"{profile.cgpa}/{profile.cgpa_scale}",
                evidence=f"Profile CGPA {profile.cgpa} is below required minimum {cutoff}.",
            )
        if require_confirmed_cgpa and profile.cgpa_last_confirmed_at is None:
            return CriterionEvaluation(
                criterion="cgpa",
                status="UNKNOWN",
                required=f">= {cutoff} (confirmed)",
                observed=f"{profile.cgpa} (unconfirmed)",
                evidence="CGPA meets cutoff numerically but has not been reconfirmed by the user.",
            )
        note = (
            " (Note: please reconfirm CGPA in Career Profile.)"
            if profile.cgpa_last_confirmed_at is None
            else ""
        )
        return CriterionEvaluation(
            criterion="cgpa",
            status="PASS",
            required=f">= {cutoff}",
            observed=f"{profile.cgpa}/{profile.cgpa_scale}",
            evidence=f"Profile CGPA {profile.cgpa} meets minimum requirement {cutoff}.{note}",
        )

    if rtype == "academic_year":
        if not profile.current_academic_year:
            return CriterionEvaluation(
                criterion="academic_year",
                status="UNKNOWN",
                required=raw_val,
                observed="Missing",
                evidence="Current academic year is not set in Career Profile.",
            )
        if raw_val.lower() in profile.current_academic_year.lower() or profile.current_academic_year.lower() in raw_val.lower():
            return CriterionEvaluation(
                criterion="academic_year",
                status="PASS",
                required=raw_val,
                observed=profile.current_academic_year,
                evidence="Current academic year matches requirement.",
            )
        return CriterionEvaluation(
            criterion="academic_year",
            status="FAIL",
            required=raw_val,
            observed=profile.current_academic_year,
            evidence=f"Academic year '{profile.current_academic_year}' does not satisfy '{raw_val}'.",
        )

    if rtype == "skills":
        required_skills = [_normalize_skill(s) for s in raw_val.split(",") if s.strip()]
        profile_skill_pool = {_normalize_skill(s.skill_name) for s in user_skills}
        for extra in (
            [profile.primary_language, profile.dsa_language]
            + list(profile.technical_interests or [])
        ):
            if extra:
                profile_skill_pool.add(_normalize_skill(extra))

        matched_skills = [rs for rs in required_skills if rs in profile_skill_pool]
        missing_skills = [rs for rs in required_skills if rs not in profile_skill_pool]
        if not required_skills:
            return CriterionEvaluation(
                criterion="skills",
                status="UNKNOWN",
                required=raw_val,
                observed=", ".join(sorted(profile_skill_pool))[:120],
                evidence="No structured skill tokens specified.",
            )
        if not missing_skills:
            return CriterionEvaluation(
                criterion="skills",
                status="PASS",
                required=raw_val,
                observed=", ".join(matched_skills),
                evidence="All required technical skills are present in profile.",
            )
        ratio = len(matched_skills) / len(required_skills)
        return CriterionEvaluation(
            criterion="skills",
            status="UNKNOWN" if ratio >= 0.5 else "FAIL",
            required=raw_val,
            observed=f"Matched: {matched_skills}; Missing: {missing_skills}",
            evidence=(
                f"Missing required skills not verified in profile: {', '.join(missing_skills)}."
            ),
        )

    if rtype in {"nationality", "work_authorization", "international_eligibility"}:
        target_l = raw_val.lower()
        user_nat = (profile.nationality or profile.country or "").lower()
        if any(
            restrict in target_l
            for restrict in ("us citizen only", "eu citizen only", "uk citizen only", "citizenship required")
        ) and user_nat not in target_l:
            return CriterionEvaluation(
                criterion=rtype,
                status="FAIL",
                required=raw_val,
                observed=profile.nationality or profile.country,
                evidence="Work authorization / nationality restriction excludes current profile.",
            )
        if any(open_term in target_l for open_term in ("international welcome", "global", "open to all", "india")):
            return CriterionEvaluation(
                criterion=rtype,
                status="PASS",
                required=raw_val,
                observed=profile.work_authorization or profile.nationality,
                evidence="International / nationality eligibility explicitly supported.",
            )
        return CriterionEvaluation(
            criterion=rtype,
            status="UNKNOWN",
            required=raw_val,
            observed=profile.work_authorization or "Unspecified",
            evidence="Work authorization / visa sponsorship eligibility cannot be confirmed automatically.",
        )

    if rtype == "experience":
        years_match = re.search(r"(\d+)\s*\+?\s*year", raw_val.lower())
        if years_match:
            min_years = int(years_match.group(1))
            if min_years == 0:
                return CriterionEvaluation(
                    criterion="experience",
                    status="PASS",
                    required=raw_val,
                    observed="Undergraduate student (0 years full-time)",
                    evidence="Entry-level / 0 years experience requirement satisfied.",
                )
            return CriterionEvaluation(
                criterion="experience",
                status="FAIL",
                required=raw_val,
                observed="Undergraduate student (class of " + str(profile.graduation_year) + ")",
                evidence=f"Role requires {min_years}+ years of prior experience incompatible with current student profile.",
            )
        if any(tok in raw_val.lower() for tok in ("student", "fresher", "no prior", "entry", "intern")):
            return CriterionEvaluation(
                criterion="experience",
                status="PASS",
                required=raw_val,
                observed="Undergraduate student",
                evidence="Student / entry-level experience expectation satisfied.",
            )
        return CriterionEvaluation(
            criterion="experience",
            status="UNKNOWN",
            required=raw_val,
            observed="Undergraduate student",
            evidence="Experience requirement text could not be deterministically verified.",
        )

    if rtype in {"availability", "duration"}:
        obs = (
            profile.availability_window
            if rtype == "availability"
            else profile.preferred_internship_duration
        )
        if not obs:
            return CriterionEvaluation(
                criterion=rtype,
                status="UNKNOWN",
                required=raw_val,
                observed="Missing",
                evidence=f"Profile {rtype} is not configured yet.",
            )
        return CriterionEvaluation(
            criterion=rtype,
            status="PASS",
            required=raw_val,
            observed=obs,
            evidence=f"Profile specifies {rtype}: '{obs}'.",
        )

    return CriterionEvaluation(
        criterion=rtype,
        status="UNKNOWN",
        required=raw_val,
        observed="Unmapped requirement",
        evidence=f"Requirement '{req.requirement_text}' requires human verification.",
    )


def _evaluate_location_and_work_mode(
    opportunity: Opportunity, profile: CareerProfile
) -> CriterionEvaluation:
    if opportunity.work_mode == "remote":
        return CriterionEvaluation(
            criterion="location_and_work_mode",
            status="PASS",
            required=f"{opportunity.work_mode} ({opportunity.location})",
            observed=profile.remote_preference,
            evidence="Remote work mode aligns with user profile.",
        )

    is_india = bool(opportunity.country and opportunity.country.lower() == "india")
    if is_india:
        if profile.remote_preference == "remote_only":
            return CriterionEvaluation(
                criterion="location_and_work_mode",
                status="FAIL",
                required=f"{opportunity.work_mode} in {opportunity.location}",
                observed="remote_only",
                evidence="User profile is set to remote_only; India hybrid/on-site role conflicts.",
            )
        preferred_locs = [loc.lower() for loc in (profile.preferred_locations or [])]
        opp_loc = opportunity.location.lower()
        if any(loc in opp_loc or opp_loc in loc for loc in preferred_locs if "remote" not in loc):
            return CriterionEvaluation(
                criterion="location_and_work_mode",
                status="PASS",
                required=f"{opportunity.work_mode} in {opportunity.location}",
                observed=", ".join(profile.preferred_locations or []),
                evidence="India hybrid/on-site location matches preferred locations.",
            )
        return CriterionEvaluation(
            criterion="location_and_work_mode",
            status="UNKNOWN",
            required=f"{opportunity.work_mode} in {opportunity.location}",
            observed=f"{profile.remote_preference} / preferred: {', '.join(profile.preferred_locations or ['none'])}",
            evidence="India hybrid/on-site location logistics need user confirmation.",
        )

    # International hybrid / onsite
    return CriterionEvaluation(
        criterion="location_and_work_mode",
        status="PASS",
        material=False,
        required=f"International {opportunity.work_mode} in {opportunity.location}",
        observed=f"From {profile.country}",
        evidence="International physical location; funding and travel feasibility evaluated by Funding Engine.",
    )


def evaluate_opportunity_eligibility_pure(
    *,
    opportunity: Opportunity,
    profile: CareerProfile,
    skills: list[Skill],
    require_confirmed_cgpa: bool = False,
    now: datetime | None = None,
) -> tuple[RequirementState, Decimal, list[CriterionEvaluation], list[str], list[str]]:
    """Pure deterministic eligibility evaluator returning (overall, score, criteria, missing, blocking)."""
    eval_time = now or datetime.now(UTC)
    criteria: list[CriterionEvaluation] = [
        _evaluate_authenticity_criterion(opportunity),
        _evaluate_role_relevance(opportunity),
        _evaluate_deadline(opportunity, eval_time),
        _evaluate_location_and_work_mode(opportunity, profile),
    ]

    # International onsite work authorization check when not explicitly listed in requirements
    req_types = {r.requirement_type.lower().strip() for r in opportunity.requirements}
    is_international = bool(opportunity.country and opportunity.country.lower() != "india")
    if (
        is_international
        and opportunity.work_mode != "remote"
        and not req_types.intersection({"nationality", "work_authorization", "international_eligibility"})
    ):
        desc_l = opportunity.description.lower()
        if "international" in desc_l or "visa" in desc_l or "global" in desc_l:
            criteria.append(
                CriterionEvaluation(
                    criterion="international_eligibility",
                    status="PASS",
                    required="International student eligibility",
                    observed=profile.nationality or "India",
                    evidence="Opportunity description explicitly addresses international applicants / visa.",
                )
            )
        else:
            criteria.append(
                CriterionEvaluation(
                    criterion="international_eligibility",
                    status="UNKNOWN",
                    required="International student eligibility",
                    observed=profile.work_authorization or "Indian citizen",
                    evidence="International on-site/hybrid role does not confirm visa sponsorship or international eligibility.",
                )
            )

    for req in opportunity.requirements:
        criteria.append(
            _evaluate_requirement(
                req, profile, skills, require_confirmed_cgpa=require_confirmed_cgpa
            )
        )

    material_criteria = [c for c in criteria if c.material]
    fail_items = [c for c in material_criteria if c.status == "FAIL"]
    unknown_items = [c for c in material_criteria if c.status == "UNKNOWN"]
    pass_count = sum(1 for c in criteria if c.status == "PASS")

    if fail_items:
        overall: RequirementState = "FAIL"
    elif unknown_items:
        overall = "UNKNOWN"
    else:
        overall = "PASS"

    score = (
        (Decimal(pass_count) / Decimal(len(criteria)) * Decimal("100.00")).quantize(Decimal("0.01"))
        if criteria
        else Decimal("0.00")
    )

    missing_info = [f"{c.criterion}: {c.evidence}" for c in criteria if c.status == "UNKNOWN"]
    blocking = [f"{c.criterion} ({c.status}): {c.evidence}" for c in fail_items + unknown_items]
    return overall, score, criteria, missing_info, blocking


def run_and_persist_eligibility_assessment(
    db: Session,
    *,
    user: User,
    opportunity: Opportunity,
    profile: CareerProfile,
    skills: list[Skill],
    require_confirmed_cgpa: bool,
    correlation_id: str,
) -> EligibilityAssessmentResponse:
    overall, score, criteria, missing_info, blocking = evaluate_opportunity_eligibility_pure(
        opportunity=opportunity,
        profile=profile,
        skills=skills,
        require_confirmed_cgpa=require_confirmed_cgpa,
    )

    record = EligibilityAssessment(
        opportunity_id=opportunity.id,
        user_id=user.id,
        profile_version=profile.profile_version,
        overall_status=overall,
        score=score,
        assessment_json={
            "criteria": [c.model_dump() for c in criteria],
            "missing_information": missing_info,
            "blocking_reasons": blocking,
        },
    )
    db.add(record)
    db.flush()

    record_audit_event(
        db,
        action="eligibility.evaluate",
        resource_type="eligibility_assessment",
        resource_id=str(record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "opportunity_id": str(opportunity.id),
            "overall_status": overall,
            "score": str(score),
            "profile_version": profile.profile_version,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(record)

    return EligibilityAssessmentResponse(
        id=record.id,
        opportunity_id=record.opportunity_id,
        user_id=record.user_id,
        profile_version=record.profile_version,
        overall_status=overall,
        score=score,
        criteria=criteria,
        missing_information=missing_info,
        blocking_reasons=blocking,
        assessed_at=record.assessed_at,
    )
