"""Phase 5 Application Preparation, Evidence-Based Drafting, Deterministic Validation & Matching.

Hard safety invariants:
- Every factual draft cites real CareerEvidence IDs belonging to the user.
- Unsupported claims, fabricated metrics/degrees/experience, and limit violations are BLOCKED.
- Legal declarations, work authorization, sponsorship, and demographic questions are NEVER inferred;
  they are marked USER_INPUT_REQUIRED until explicitly supplied by the user.
- Reuses Phase 3 deterministic eligibility_engine as sole authority for eligibility.
- APPROVED_FOR_PREPARATION never triggers application submission or external outreach.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.models.application import Application, ApplicationAnswer, ApplicationEvent
from app.models.evidence import CareerEvidence
from app.models.opportunity import Opportunity
from app.models.profile import CareerProfile, Certification, Project, Resume, Skill
from app.models.user import User
from app.schemas.preparation import (
    ApplicationAnswerResponse,
    ApplicationEventResponse,
    ApplicationPreparationResponse,
    ApplicationQuestionInput,
    DraftEditRequest,
    EvidenceItemResponse,
    ExtractQuestionsRequest,
    PreparationCreateRequest,
    PreparationReviewRequest,
    ResumeOpportunityMatchResponse,
    ResumeResponse,
)
from app.services.audit_service import record_audit_event
from app.services.eligibility_engine import (
    _normalize_skill,
    evaluate_opportunity_eligibility_pure,
)
from app.services.evidence_service import list_user_evidence
from app.services.profile_service import get_current_profile

SENSITIVE_QUESTION_TYPES = {"legal_declaration", "demographic", "work_authorization"}
SENSITIVE_QUESTION_PATTERNS = (
    "legally authorized",
    "work authorization",
    "visa sponsorship",
    "sponsorship",
    "certify that",
    "i declare",
    "legal declaration",
    "electronic signature",
    "agree to terms",
    "background check",
    "criminal",
    "gender",
    "ethnicity",
    "race",
    "veteran",
    "disability",
    "equal opportunity",
    "salary expectation",
)

# Patterns that commonly represent fabricated/unsupported claims unless backed by evidence
EXPERIENCE_YEARS_RE = re.compile(r"\b([1-9]\d*)\s*\+?\s*years?\s+(?:of\s+)?(?:professional|industry|work|full[\s-]?time|leadership|software|ml|ai)?\s*experience\b", re.IGNORECASE)
FABRICATED_DEGREE_RE = re.compile(r"\b(ph\.?d\.?|doctorate|master'?s?\s+degree|m\.?tech|mba)\b", re.IGNORECASE)
FABRICATED_METRIC_RE = re.compile(
    r"\b(?:increased|boosted|improved|reduced|grew|saved)\s+[a-z\s]{0,30}\b(\d{2,3}%|\$\d+[kmb]?)\b",
    re.IGNORECASE,
)
CGPA_MENTION_RE = re.compile(r"\b(?:cgpa|gpa)\s*(?:of\s+|is\s+|:?\s*)(\d+(?:\.\d+)?)\b", re.IGNORECASE)


def _is_sensitive_question(question_text: str, question_type: str, constraints: dict) -> bool:
    if question_type in SENSITIVE_QUESTION_TYPES:
        return True
    if constraints.get("requires_personal_confirmation"):
        return True
    q_low = question_text.lower()
    return any(p in q_low for p in SENSITIVE_QUESTION_PATTERNS)


def _trim_to_limits(text: str, *, max_words: int | None, max_chars: int | None) -> str:
    result = re.sub(r"\s+", " ", text).strip()
    if max_words is not None:
        words = result.split()
        if len(words) > max_words:
            result = " ".join(words[:max_words]).rstrip(",;") + "."
    if max_chars is not None and len(result) > max_chars:
        result = result[: max(1, max_chars - 1)].rstrip()
        if max_chars >= 4 and not result.endswith("."):
            result = result[: max_chars - 1].rstrip() + "."
    return result


def validate_answer_deterministically(
    *,
    question: str,
    question_type: str,
    is_required: bool,
    constraints: dict,
    answer: str,
    supporting_evidence_ids: list[str],
    user_evidence_map: dict[str, CareerEvidence],
    profile: CareerProfile,
    user_supplied: bool,
) -> tuple[str, list[str], list[str]]:
    """Deterministic post-draft validator. Returns (draft_status, validation_errors, missing_info)."""
    errors: list[str] = []
    missing: list[str] = []
    cleaned = answer.strip()
    sensitive = _is_sensitive_question(question, question_type, constraints)

    # 1. Sensitive / legal declarations require explicit user input
    if sensitive and not user_supplied:
        missing.append(
            "Sensitive/legal/work-authorization question requires explicit user input; never auto-inferred."
        )
        return "USER_INPUT_REQUIRED", errors, missing

    if not cleaned:
        if sensitive:
            missing.append("Awaiting explicit personal answer from user.")
            return "USER_INPUT_REQUIRED", errors, missing
        if is_required:
            missing.append("No verified answer provided for required question.")
            return "INSUFFICIENT_EVIDENCE", errors, missing
        return "DRAFT_READY", errors, missing

    # 2. Word & character limit enforcement
    max_words = constraints.get("max_words")
    max_chars = constraints.get("max_chars")
    word_count = len(cleaned.split())
    if max_words is not None and word_count > int(max_words):
        errors.append(f"Word limit exceeded: {word_count} words (maximum {max_words}).")
    if max_chars is not None and len(cleaned) > int(max_chars):
        errors.append(f"Character limit exceeded: {len(cleaned)} chars (maximum {max_chars}).")

    # 3. Evidence ID ownership & provenance verification
    valid_ev: list[CareerEvidence] = []
    for ev_id in supporting_evidence_ids:
        ev = user_evidence_map.get(ev_id)
        if not ev:
            errors.append(
                f"Referenced evidence ID '{ev_id}' does not exist, was deleted, or belongs to another user."
            )
        elif ev.verification_status == "MISSING":
            errors.append(
                f"Referenced evidence ID '{ev_id}' represents MISSING information and cannot support a claim."
            )
        else:
            valid_ev.append(ev)

    # Corpus of ALL user evidence text for unsupported claim verification
    evidence_corpus = " ".join(
        ev.claim_text.lower()
        for ev in user_evidence_map.values()
        if ev.verification_status in {"USER_CONFIRMED", "RESUME_EXTRACTED"}
    )

    # 4. Unsupported claim detection (never allow fabricated experience, degrees, CGPA, or metrics)
    if not sensitive:
        exp_match = EXPERIENCE_YEARS_RE.search(cleaned)
        if exp_match:
            claimed_phrase = exp_match.group(0).lower()
            if claimed_phrase not in evidence_corpus:
                errors.append(
                    f"Unsupported experience claim detected ('{exp_match.group(0)}'): "
                    "not supported by verified profile or resume evidence."
                )

        deg_match = FABRICATED_DEGREE_RE.search(cleaned)
        if deg_match:
            claimed_deg = deg_match.group(0).lower()
            if claimed_deg not in profile.degree.lower() and claimed_deg not in evidence_corpus:
                errors.append(
                    f"Unsupported degree claim detected ('{deg_match.group(0)}'): "
                    f"profile records '{profile.degree}'."
                )

        metric_match = FABRICATED_METRIC_RE.search(cleaned)
        if metric_match:
            claimed_num = metric_match.group(1).lower()
            if claimed_num not in evidence_corpus:
                errors.append(
                    f"Unsupported numerical achievement detected ('{metric_match.group(0)}'): "
                    "no supporting evidence found in profile or resume."
                )

        cgpa_match = CGPA_MENTION_RE.search(cleaned)
        if cgpa_match:
            claimed_cgpa = cgpa_match.group(1)
            if profile.cgpa is None:
                errors.append("CGPA cited in answer but no CGPA is recorded in profile.")
            else:
                try:
                    if abs(Decimal(claimed_cgpa) - profile.cgpa) > Decimal("0.01"):
                        errors.append(
                            f"CGPA mismatch: answer states {claimed_cgpa}, but profile records {profile.cgpa}."
                        )
                except Exception:  # noqa: BLE001
                    errors.append(f"Unparseable CGPA value '{claimed_cgpa}' in answer.")

        if not valid_ev and not user_supplied:
            errors.append("Factual draft answer must reference at least one supporting evidence ID.")

    if errors:
        return "BLOCKED", errors, missing

    if sensitive and user_supplied:
        return "NEEDS_REVIEW", errors, missing

    # If relying on resume-extracted (non-confirmed) evidence, flag NEEDS_REVIEW
    if valid_ev and any(ev.verification_status != "USER_CONFIRMED" for ev in valid_ev):
        return "NEEDS_REVIEW", errors, missing

    return "DRAFT_READY", errors, missing


def _draft_answer_from_evidence(
    *,
    question: str,
    question_type: str,
    constraints: dict,
    opportunity: Opportunity,
    profile: CareerProfile,
    evidence_items: list[CareerEvidence],
) -> tuple[str, list[str], str, list[str]]:
    """Deterministically synthesize a truthful draft answer strictly from CareerEvidence.

    Returns (answer_text, supporting_evidence_ids, answer_source, missing_info).
    """
    q_low = question.lower()
    if _is_sensitive_question(question, question_type, constraints):
        return (
            "",
            [],
            "user_input_required",
            [
                "Legal declaration, work authorization, sponsorship, or demographic question must be answered directly by the user."
            ],
        )

    confirmed = [e for e in evidence_items if e.verification_status == "USER_CONFIRMED"]
    usable = [
        e for e in evidence_items if e.verification_status in {"USER_CONFIRMED", "RESUME_EXTRACTED"}
    ]

    max_words = constraints.get("max_words")
    max_chars = constraints.get("max_chars")

    # Availability / Start Date / Duration
    if question_type == "availability" or any(
        k in q_low for k in ("available", "availability", "start date", "duration", "when can you start")
    ):
        avail_ev = [
            e
            for e in confirmed
            if e.source_field_or_page and "availability_window" in e.source_field_or_page
        ]
        if not avail_ev:
            return (
                "",
                [],
                "missing_profile_data",
                ["Internship availability window is missing in Career Profile. Please update Profile or enter directly."],
            )
        text = _trim_to_limits(avail_ev[0].claim_text, max_words=max_words, max_chars=max_chars)
        return text, [str(avail_ev[0].id)], "career_profile.availability", []

    # CGPA / GPA numeric question
    if "cgpa" in q_low or "gpa" in q_low or (question_type == "numeric" and "grade" in q_low):
        cgpa_ev = [
            e
            for e in evidence_items
            if e.source_field_or_page and e.source_field_or_page.endswith(".cgpa")
        ]
        if not cgpa_ev or cgpa_ev[0].verification_status == "MISSING" or profile.cgpa is None:
            return (
                "",
                [],
                "missing_profile_data",
                ["CGPA is not recorded in Career Profile."],
            )
        if cgpa_ev[0].verification_status == "UNVERIFIED":
            return (
                str(profile.cgpa),
                [str(cgpa_ev[0].id)],
                "career_profile.cgpa_unconfirmed",
                ["CGPA has not been reconfirmed in Career Profile; please review before approving."],
            )
        return str(profile.cgpa), [str(cgpa_ev[0].id)], "career_profile.cgpa", []

    # GitHub / Portfolio URL
    if "github" in q_low:
        gh_ev = [
            e for e in confirmed if e.source_field_or_page and "github_url" in e.source_field_or_page
        ]
        if gh_ev and profile.github_url:
            return profile.github_url, [str(gh_ev[0].id)], "career_profile.github_url", []
        return "", [], "missing_profile_data", ["GitHub URL is not set in Career Profile."]

    if "portfolio" in q_low or "website" in q_low:
        pf_ev = [
            e
            for e in confirmed
            if e.source_field_or_page and "portfolio_url" in e.source_field_or_page
        ]
        if pf_ev and profile.portfolio_url:
            return profile.portfolio_url, [str(pf_ev[0].id)], "career_profile.portfolio_url", []
        return "", [], "missing_profile_data", ["Portfolio URL is not set in Career Profile."]

    # Education / Graduation / Degree
    if question_type == "education_experience" or any(
        k in q_low for k in ("degree", "university", "college", "education", "graduation", "major")
    ):
        edu_ev = [e for e in confirmed if e.category == "education"]
        if edu_ev:
            combined = " ".join(e.claim_text for e in edu_ev[:2])
            return (
                _trim_to_limits(combined, max_words=max_words, max_chars=max_chars),
                [str(e.id) for e in edu_ev[:2]],
                "career_profile.education",
                [],
            )

    # Skills / Projects / Motivation ("Why this role" / technical background)
    if any(
        k in q_low
        for k in (
            "why",
            "interest",
            "project",
            "skill",
            "python",
            "experience",
            "background",
            "tell us about",
            "relevant",
        )
    ):
        selected: list[CareerEvidence] = []
        for cat in ("education", "skill", "project", "certification"):
            matches = [e for e in usable if e.category == cat]
            if matches:
                selected.extend(matches[:2])
        if not selected:
            return (
                "",
                [],
                "insufficient_evidence",
                ["No verified skills, projects, or education evidence found to draft this response."],
            )
        parts = [
            f"I am applying for the {opportunity.title} role at {opportunity.employer_name}.",
        ]
        for ev in selected[:4]:
            parts.append(ev.claim_text)
        draft_text = _trim_to_limits(" ".join(parts), max_words=max_words, max_chars=max_chars)
        return (
            draft_text,
            [str(e.id) for e in selected[:4]],
            "evidence_registry_synthesis",
            [],
        )

    # Unknown custom question — do NOT fabricate
    return (
        "",
        [],
        "insufficient_evidence",
        [
            ("Cannot answer this custom question truthfully from stored career evidence alone. "
            "Please provide a verified response.")
        ],
    )


def compute_resume_opportunity_match(
    db: Session,
    *,
    user: User,
    opportunity: Opportunity,
    resume: Resume | None,
) -> ResumeOpportunityMatchResponse:
    """Evidence-based resume-to-opportunity comparison reusing Phase 3 eligibility authority."""
    profile = get_current_profile(db, user)
    skills = list(db.scalars(select(Skill).where(Skill.user_id == user.id)).all())
    projects = list(db.scalars(select(Project).where(Project.user_id == user.id)).all())
    certs = list(db.scalars(select(Certification).where(Certification.user_id == user.id)).all())

    # Phase 3 remains sole authority for eligibility
    overall_elig, _, criteria, _, _ = evaluate_opportunity_eligibility_pure(
        opportunity=opportunity,
        profile=profile,
        skills=skills,
    )

    resume_text_low = (resume.extracted_text or "").lower() if resume else ""
    evidence_skill_set = {_normalize_skill(s.skill_name) for s in skills}
    for extra in [profile.primary_language, profile.dsa_language] + list(
        profile.technical_interests or []
    ):
        if extra:
            evidence_skill_set.add(_normalize_skill(extra))

    # Gather required skills from opportunity_requirements + well-known tech tokens in JD
    required_skills: list[str] = []
    for req in opportunity.requirements:
        if req.requirement_type.lower() == "skills" and req.required_value:
            for token in req.required_value.split(","):
                tok = token.strip()
                if tok and tok not in required_skills:
                    required_skills.append(tok)

    supported_skills: list[str] = []
    missing_skills: list[str] = []
    for rskill in required_skills:
        norm = _normalize_skill(rskill)
        if norm in evidence_skill_set or (resume_text_low and rskill.lower() in resume_text_low):
            supported_skills.append(rskill)
        else:
            missing_skills.append(rskill)

    jd_low = f"{opportunity.title} {opportunity.description}".lower()
    relevant_projects = [
        p.project_name
        for p in projects
        if any(t.lower() in jd_low for t in (p.technologies or []))
        or any(w in jd_low for w in ("ai", "llm", "python", "software", "ml"))
    ]
    relevant_certs = [c.title for c in certs]

    experience_gaps = [
        c.evidence
        for c in criteria
        if c.criterion in {"experience", "graduation_year", "academic_year"} and c.status != "PASS"
    ]
    edu_crit = next((c for c in criteria if c.criterion == "degree"), None)
    education_compat = (
        f"{edu_crit.status}: {edu_crit.evidence}"
        if edu_crit
        else f"Profile degree: {profile.degree} in {profile.discipline} ({profile.graduation_year})."
    )

    limitations: list[str] = []
    if resume is None:
        limitations.append("No resume selected yet for this preparation package.")
    elif resume.extraction_status == "INCOMPLETE_SCANNED":
        limitations.append(
            "Selected resume is a scanned PDF with zero extractable text; resume-level evidence is incomplete."
        )
    elif resume.extraction_quality == "LOW":
        limitations.append("Selected resume has LOW text extraction quality (<100 chars).")
    if not resume or not resume.approved:
        limitations.append("Selected resume has not yet been marked approved by the user.")

    return ResumeOpportunityMatchResponse(
        opportunity_id=opportunity.id,
        resume_id=resume.id if resume else None,
        eligibility_authority_status=overall_elig,
        supported_skills=supported_skills,
        missing_skills=missing_skills,
        relevant_projects=relevant_projects,
        relevant_certifications=relevant_certs,
        experience_gaps=experience_gaps,
        education_compatibility=education_compat,
        resume_extraction_limitations=limitations,
    )


def _compute_preparation_state_and_checklist(
    app_record: Application, resume: Resume | None
) -> tuple[str, dict]:
    answers = list(app_record.answers or [])
    has_resume = resume is not None
    resume_usable = bool(resume and resume.extraction_status == "EXTRACTED")
    has_questions = len(answers) > 0

    blocked = [a for a in answers if a.draft_status == "BLOCKED"]
    user_input_req = [
        a for a in answers if a.draft_status in {"USER_INPUT_REQUIRED", "INSUFFICIENT_EVIDENCE"}
    ]
    needs_review = [
        a
        for a in answers
        if a.draft_status == "NEEDS_REVIEW"
        or (a.user_review_status == "PENDING" and a.draft_status == "DRAFT_READY")
    ]

    checklist = {
        "resume_selected": has_resume,
        "resume_text_extracted": resume_usable,
        "questions_count": len(answers),
        "blocked_count": len(blocked),
        "user_input_required_count": len(user_input_req),
        "needs_review_count": len(needs_review),
        "all_answers_valid": has_questions and not blocked and not user_input_req,
        "approved_for_preparation": app_record.approved_for_preparation_at is not None,
        "submission_enabled": False,
    }

    if not has_resume and not has_questions:
        state = "NOT_STARTED"
    elif has_resume and not has_questions:
        state = "RESUME_SELECTED"
    elif blocked:
        state = "BLOCKED"
    elif user_input_req:
        state = "NEEDS_USER_INPUT"
    elif needs_review:
        state = "NEEDS_REVIEW"
    elif app_record.approved_for_preparation_at is not None:
        state = "APPROVED_FOR_PREPARATION"
    else:
        state = "READY_FOR_APPROVAL"

    return state, checklist


def _serialize_preparation(
    db: Session, *, user: User, app_record: Application
) -> ApplicationPreparationResponse:
    opp = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(Opportunity.id == app_record.opportunity_id)
    )
    if not opp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found.")

    resume = (
        db.scalar(
            select(Resume).where(Resume.id == app_record.resume_id, Resume.user_id == user.id)
        )
        if app_record.resume_id
        else None
    )

    evidence = list_user_evidence(db, user=user, sync_first=True)
    match = compute_resume_opportunity_match(db, user=user, opportunity=opp, resume=resume)

    return ApplicationPreparationResponse(
        id=app_record.id,
        opportunity_id=app_record.opportunity_id,
        opportunity_title=opp.title,
        employer_name=opp.employer_name,
        resume_id=app_record.resume_id,
        resume=ResumeResponse.model_validate(resume) if resume else None,
        status=app_record.status,
        preparation_status=app_record.preparation_status,
        approved_for_preparation_at=app_record.approved_for_preparation_at,
        submitted_at=app_record.submitted_at,
        confirmation_reference=app_record.confirmation_reference,
        confirmation_evidence=dict(app_record.confirmation_evidence or {}),
        submission_enabled=False,
        review_checklist=app_record.review_checklist_json or {},
        answers=[
            ApplicationAnswerResponse.model_validate(a)
            for a in sorted(app_record.answers, key=lambda x: x.created_at)
        ],
        supporting_evidence=[EvidenceItemResponse.model_validate(e) for e in evidence],
        match_summary=match,
        events=[
            ApplicationEventResponse.model_validate(ev)
            for ev in sorted(app_record.events, key=lambda x: x.created_at, reverse=True)
        ],
        created_at=app_record.created_at,
        last_updated_at=app_record.last_updated_at,
    )


def get_owned_preparation(
    db: Session, *, user: User, application_id: uuid.UUID
) -> Application:
    app_record = db.scalar(
        select(Application)
        .options(selectinload(Application.answers), selectinload(Application.events))
        .where(Application.id == application_id, Application.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    if not app_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application preparation not found.",
        )
    return app_record


def create_or_get_preparation(
    db: Session,
    *,
    user: User,
    payload: PreparationCreateRequest,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    opp = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(Opportunity.id == payload.opportunity_id)
    )
    if not opp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found.")

    resume: Resume | None = None
    if payload.resume_id:
        resume = db.scalar(
            select(Resume).where(Resume.id == payload.resume_id, Resume.user_id == user.id)
        )
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    else:
        resume = db.scalar(
            select(Resume)
            .where(Resume.user_id == user.id, Resume.is_active.is_(True))
            .order_by(desc(Resume.version))
            .limit(1)
        )

    existing = db.scalar(
        select(Application)
        .options(selectinload(Application.answers), selectinload(Application.events))
        .where(Application.user_id == user.id, Application.opportunity_id == opp.id)
    )
    if existing:
        if payload.resume_id and existing.resume_id != payload.resume_id:
            existing.resume_id = payload.resume_id
            existing.approved_for_preparation_at = None
        state, checklist = _compute_preparation_state_and_checklist(existing, resume)
        existing.preparation_status = state
        existing.review_checklist_json = checklist
        db.commit()
        db.refresh(existing)
        return _serialize_preparation(db, user=user, app_record=existing)

    app_record = Application(
        opportunity_id=opp.id,
        user_id=user.id,
        resume_id=resume.id if resume else None,
        status="PREPARED" if resume else "DISCOVERED",
        preparation_status="RESUME_SELECTED" if resume else "NOT_STARTED",
        idempotency_key=f"prep:{user.id}:{opp.id}",
    )
    db.add(app_record)
    db.flush()

    db.add(
        ApplicationEvent(
            application_id=app_record.id,
            event_type="PREPARATION_CREATED",
            event_details={
                "resume_id": str(resume.id) if resume else None,
                "initial_state": app_record.preparation_status,
            },
        )
    )

    if payload.questions:
        for q in payload.questions:
            db.add(
                ApplicationAnswer(
                    application_id=app_record.id,
                    question=q.question.strip(),
                    question_type=q.question_type,
                    is_required=q.is_required,
                    constraints_json=q.constraints.model_dump(),
                    answer="",
                    answer_source="unassigned",
                    supporting_evidence_ids=[],
                    draft_status="USER_INPUT_REQUIRED"
                    if _is_sensitive_question(q.question, q.question_type, q.constraints.model_dump())
                    else "INSUFFICIENT_EVIDENCE",
                    user_review_status="PENDING",
                )
            )
        db.flush()
        app_record.preparation_status = "QUESTIONS_EXTRACTED"

    db.refresh(app_record, attribute_names=["answers", "events"])
    _, checklist = _compute_preparation_state_and_checklist(app_record, resume)
    app_record.review_checklist_json = checklist

    record_audit_event(
        db,
        action="preparation.create",
        resource_type="application",
        resource_id=str(app_record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "opportunity_id": str(opp.id),
            "preparation_status": app_record.preparation_status,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(db, user=user, app_record=get_owned_preparation(db, user=user, application_id=app_record.id))


def extract_or_add_questions(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    payload: ExtractQuestionsRequest,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    opp = db.scalar(select(Opportunity).where(Opportunity.id == app_record.opportunity_id))
    if not opp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found.")

    existing_questions = {a.question.strip().lower() for a in app_record.answers}
    to_add: list[ApplicationQuestionInput] = list(payload.questions)

    if payload.include_standard_opportunity_questions and not payload.questions:
        to_add.extend(
            [
                ApplicationQuestionInput(
                    question="Summarize your current degree, university, and expected graduation year.",
                    question_type="education_experience",
                    is_required=True,
                ),
                ApplicationQuestionInput(
                    question=f"Why are you interested in the {opp.title} role at {opp.employer_name}, and what relevant skills or projects support your application?",
                    question_type="long_text",
                    is_required=True,
                    constraints={"max_words": 150, "max_chars": 1200},  # type: ignore[arg-type]
                ),
                ApplicationQuestionInput(
                    question="Share your GitHub profile URL.",
                    question_type="short_text",
                    is_required=False,
                ),
                ApplicationQuestionInput(
                    question="What is your availability window and preferred internship duration?",
                    question_type="availability",
                    is_required=True,
                ),
                ApplicationQuestionInput(
                    question="Do you require visa sponsorship or have work authorization restrictions for this role?",
                    question_type="work_authorization",
                    is_required=True,
                    constraints={"requires_personal_confirmation": True},  # type: ignore[arg-type]
                ),
            ]
        )

    added_count = 0
    for q in to_add:
        if q.question.strip().lower() in existing_questions:
            continue
        constraints = q.constraints.model_dump()
        sensitive = _is_sensitive_question(q.question, q.question_type, constraints)
        db.add(
            ApplicationAnswer(
                application_id=app_record.id,
                question=q.question.strip(),
                question_type=q.question_type,
                is_required=q.is_required,
                constraints_json=constraints,
                answer="",
                answer_source="unassigned",
                supporting_evidence_ids=[],
                draft_status="USER_INPUT_REQUIRED" if sensitive else "INSUFFICIENT_EVIDENCE",
                user_review_status="PENDING",
                missing_information=(
                    ["Requires explicit user input; legal/work-auth questions are never auto-inferred."]
                    if sensitive
                    else []
                ),
            )
        )
        added_count += 1

    app_record.approved_for_preparation_at = None
    app_record.preparation_status = "QUESTIONS_EXTRACTED"
    db.add(
        ApplicationEvent(
            application_id=app_record.id,
            event_type="QUESTIONS_EXTRACTED",
            event_details={"added_count": added_count},
        )
    )
    record_audit_event(
        db,
        action="preparation.questions_extracted",
        resource_type="application",
        resource_id=str(app_record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"added_count": added_count},
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(
        db, user=user, app_record=get_owned_preparation(db, user=user, application_id=application_id)
    )


def generate_drafts_for_preparation(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    opp = db.scalar(select(Opportunity).where(Opportunity.id == app_record.opportunity_id))
    if not opp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found.")

    profile = get_current_profile(db, user)
    evidence_items = list_user_evidence(db, user=user, sync_first=True)
    evidence_map = {str(e.id): e for e in evidence_items}

    app_record.preparation_status = "DRAFTING"
    app_record.approved_for_preparation_at = None

    for ans in app_record.answers:
        # Preserve explicitly user-edited answers rather than overwriting user input
        if ans.user_review_status in {"EDITED", "APPROVED"} and ans.answer.strip():
            d_status, v_errors, m_info = validate_answer_deterministically(
                question=ans.question,
                question_type=ans.question_type,
                is_required=ans.is_required,
                constraints=ans.constraints_json or {},
                answer=ans.answer,
                supporting_evidence_ids=list(ans.supporting_evidence_ids or []),
                user_evidence_map=evidence_map,
                profile=profile,
                user_supplied=True,
            )
            ans.draft_status = d_status
            ans.validation_errors = v_errors
            ans.missing_information = m_info
            continue

        draft_text, ev_ids, source_tag, draft_missing = _draft_answer_from_evidence(
            question=ans.question,
            question_type=ans.question_type,
            constraints=ans.constraints_json or {},
            opportunity=opp,
            profile=profile,
            evidence_items=evidence_items,
        )
        d_status, v_errors, val_missing = validate_answer_deterministically(
            question=ans.question,
            question_type=ans.question_type,
            is_required=ans.is_required,
            constraints=ans.constraints_json or {},
            answer=draft_text,
            supporting_evidence_ids=ev_ids,
            user_evidence_map=evidence_map,
            profile=profile,
            user_supplied=False,
        )
        ans.answer = draft_text
        ans.supporting_evidence_ids = ev_ids
        ans.answer_source = source_tag
        ans.draft_status = d_status
        ans.validation_errors = v_errors
        ans.missing_information = list(dict.fromkeys(draft_missing + val_missing))
        ans.verification_status = "VERIFIED" if d_status == "DRAFT_READY" else "UNVERIFIED"

    resume = (
        db.scalar(
            select(Resume).where(Resume.id == app_record.resume_id, Resume.user_id == user.id)
        )
        if app_record.resume_id
        else None
    )
    next_state, checklist = _compute_preparation_state_and_checklist(app_record, resume)
    app_record.preparation_status = next_state
    app_record.review_checklist_json = checklist

    db.add(
        ApplicationEvent(
            application_id=app_record.id,
            event_type="DRAFTS_GENERATED",
            event_details={"preparation_status": next_state, "checklist": checklist},
        )
    )
    record_audit_event(
        db,
        action="preparation.drafts_generated",
        resource_type="application",
        resource_id=str(app_record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"preparation_status": next_state},
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(
        db, user=user, app_record=get_owned_preparation(db, user=user, application_id=application_id)
    )


def edit_draft_answer(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    answer_id: uuid.UUID,
    payload: DraftEditRequest,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    target = next((a for a in app_record.answers if a.id == answer_id), None)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application answer not found."
        )

    profile = get_current_profile(db, user)
    evidence_items = list_user_evidence(db, user=user, sync_first=True)
    evidence_map = {str(e.id): e for e in evidence_items}

    ev_ids = (
        [str(eid) for eid in payload.supporting_evidence_ids]
        if payload.supporting_evidence_ids is not None
        else list(target.supporting_evidence_ids or [])
    )

    d_status, v_errors, m_info = validate_answer_deterministically(
        question=target.question,
        question_type=target.question_type,
        is_required=target.is_required,
        constraints=target.constraints_json or {},
        answer=payload.answer,
        supporting_evidence_ids=ev_ids,
        user_evidence_map=evidence_map,
        profile=profile,
        user_supplied=True,
    )

    target.answer = payload.answer.strip()
    target.supporting_evidence_ids = ev_ids
    target.answer_source = "user_edited"
    target.validation_errors = v_errors
    target.missing_information = m_info

    if v_errors:
        target.draft_status = "BLOCKED"
        target.user_review_status = "EDITED"
        target.verification_status = "REJECTED"
        target.approved_at = None
    elif not target.answer and target.is_required:
        target.draft_status = d_status
        target.user_review_status = "PENDING"
        target.verification_status = "UNVERIFIED"
        target.approved_at = None
    else:
        target.draft_status = "DRAFT_READY" if payload.mark_reviewed else d_status
        target.user_review_status = "APPROVED" if payload.mark_reviewed else "EDITED"
        target.verification_status = "VERIFIED" if payload.mark_reviewed else "UNVERIFIED"
        target.approved_at = datetime.now(UTC) if payload.mark_reviewed else None

    app_record.approved_for_preparation_at = None
    resume = (
        db.scalar(
            select(Resume).where(Resume.id == app_record.resume_id, Resume.user_id == user.id)
        )
        if app_record.resume_id
        else None
    )
    next_state, checklist = _compute_preparation_state_and_checklist(app_record, resume)
    app_record.preparation_status = next_state
    app_record.review_checklist_json = checklist

    db.add(
        ApplicationEvent(
            application_id=app_record.id,
            event_type="ANSWER_EDITED",
            event_details={
                "answer_id": str(target.id),
                "draft_status": target.draft_status,
                "validation_errors_count": len(v_errors),
            },
        )
    )
    record_audit_event(
        db,
        action="preparation.answer_edit",
        resource_type="application_answer",
        resource_id=str(target.id),
        outcome="BLOCKED" if v_errors else "SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "draft_status": target.draft_status,
            "validation_errors": v_errors,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(
        db, user=user, app_record=get_owned_preparation(db, user=user, application_id=application_id)
    )


def validate_preparation_evidence(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    profile = get_current_profile(db, user)
    evidence_items = list_user_evidence(db, user=user, sync_first=True)
    evidence_map = {str(e.id): e for e in evidence_items}

    for ans in app_record.answers:
        user_supplied = ans.user_review_status in {"EDITED", "APPROVED"}
        d_status, v_errors, m_info = validate_answer_deterministically(
            question=ans.question,
            question_type=ans.question_type,
            is_required=ans.is_required,
            constraints=ans.constraints_json or {},
            answer=ans.answer,
            supporting_evidence_ids=list(ans.supporting_evidence_ids or []),
            user_evidence_map=evidence_map,
            profile=profile,
            user_supplied=user_supplied,
        )
        ans.validation_errors = v_errors
        ans.missing_information = m_info
        if v_errors:
            ans.draft_status = "BLOCKED"
            ans.approved_at = None
        elif user_supplied and ans.user_review_status == "APPROVED" and not m_info:
            ans.draft_status = "DRAFT_READY"
        else:
            ans.draft_status = d_status

    resume = (
        db.scalar(
            select(Resume).where(Resume.id == app_record.resume_id, Resume.user_id == user.id)
        )
        if app_record.resume_id
        else None
    )
    next_state, checklist = _compute_preparation_state_and_checklist(app_record, resume)
    app_record.preparation_status = next_state
    app_record.review_checklist_json = checklist

    record_audit_event(
        db,
        action="preparation.validate",
        resource_type="application",
        resource_id=str(app_record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"preparation_status": next_state, "blocked_count": checklist["blocked_count"]},
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(
        db, user=user, app_record=get_owned_preparation(db, user=user, application_id=application_id)
    )


def review_and_approve_preparation(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    payload: PreparationReviewRequest,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    """Approve a preparation package for review readiness ONLY — NEVER submits an application."""
    # Always re-validate deterministically before approving
    validate_preparation_evidence(
        db, user=user, application_id=application_id, correlation_id=correlation_id
    )
    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    resume = (
        db.scalar(
            select(Resume).where(Resume.id == app_record.resume_id, Resume.user_id == user.id)
        )
        if app_record.resume_id
        else None
    )

    if payload.approve_for_preparation:
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot approve preparation without a selected resume.",
            )
        if not app_record.answers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot approve preparation without extracted/reviewed application questions.",
            )
        blocked = [a for a in app_record.answers if a.draft_status == "BLOCKED"]
        unresolved = [
            a
            for a in app_record.answers
            if a.draft_status in {"USER_INPUT_REQUIRED", "INSUFFICIENT_EVIDENCE"}
        ]
        if blocked:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve: {len(blocked)} answer(s) are BLOCKED by validation checks.",
            )
        if unresolved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot approve: {len(unresolved)} answer(s) still require user input or evidence."
                ),
            )

        now = datetime.now(UTC)
        for ans in app_record.answers:
            ans.user_review_status = "APPROVED"
            ans.draft_status = "DRAFT_READY"
            ans.verification_status = "VERIFIED"
            ans.approved_at = now

        app_record.approved_for_preparation_at = now
        app_record.preparation_status = "APPROVED_FOR_PREPARATION"
        # Explicitly keep application pipeline status at PREPARED and submitted_at = None!
        app_record.status = "PREPARED"
        app_record.submitted_at = None
    else:
        app_record.approved_for_preparation_at = None

    next_state, checklist = _compute_preparation_state_and_checklist(app_record, resume)
    app_record.preparation_status = next_state
    app_record.review_checklist_json = checklist

    db.add(
        ApplicationEvent(
            application_id=app_record.id,
            event_type="PREPARATION_REVIEWED",
            event_details={
                "approved_for_preparation": payload.approve_for_preparation,
                "preparation_status": next_state,
                "review_notes": payload.review_notes,
                "submission_triggered": False,
            },
        )
    )
    record_audit_event(
        db,
        action="preparation.review",
        resource_type="application",
        resource_id=str(app_record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "approved_for_preparation": payload.approve_for_preparation,
            "preparation_status": next_state,
            "submission_triggered": False,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(
        db, user=user, app_record=get_owned_preparation(db, user=user, application_id=application_id)
    )


def update_application_tracking(
    db: Session,
    *,
    user: User,
    application_id: uuid.UUID,
    new_status: str,
    note: str | None,
    confirmation_reference: str | None,
    correlation_id: str,
) -> ApplicationPreparationResponse:
    """Update manual application tracking status & record an event while keeping evidence sources distinct."""
    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    prev_status = app_record.status
    app_record.status = new_status

    evidence = dict(app_record.confirmation_evidence or {})
    if confirmation_reference and confirmation_reference.strip():
        app_record.confirmation_reference = confirmation_reference.strip()
        evidence["manual_reference"] = confirmation_reference.strip()
        evidence["manual_evidence_source"] = "user_reported"
    if new_status == "SUBMITTED" and app_record.submitted_at is None:
        app_record.submitted_at = datetime.now(UTC)
        evidence.setdefault("manual_evidence_source", "user_reported")
    app_record.confirmation_evidence = evidence

    db.add(
        ApplicationEvent(
            application_id=app_record.id,
            event_type="MANUAL_TRACKING_UPDATED",
            event_details={
                "previous_status": prev_status,
                "new_status": new_status,
                "note": note.strip() if note else None,
                "confirmation_reference": app_record.confirmation_reference,
                "evidence_source": "user_reported",
                "automated_portal_submission": False,
            },
        )
    )
    record_audit_event(
        db,
        action="application.tracking_updated",
        resource_type="application",
        resource_id=str(app_record.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "previous_status": prev_status,
            "new_status": new_status,
            "evidence_source": "user_reported",
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return _serialize_preparation(
        db, user=user, app_record=get_owned_preparation(db, user=user, application_id=application_id)
    )


def list_user_preparations(
    db: Session, *, user: User
) -> list[ApplicationPreparationResponse]:
    apps = list(
        db.scalars(
            select(Application)
            .options(selectinload(Application.answers), selectinload(Application.events))
            .where(Application.user_id == user.id)
            .order_by(desc(Application.last_updated_at))
        ).all()
    )
    return [_serialize_preparation(db, user=user, app_record=a) for a in apps]
