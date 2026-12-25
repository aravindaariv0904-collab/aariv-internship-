"""Opportunity source registry, authenticity verification, deduplication, and search service."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlparse

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.assessment import EligibilityAssessment, FundingAssessment
from app.models.opportunity import Opportunity, OpportunityRequirement, OpportunitySource
from app.models.user import User
from app.schemas.opportunity import (
    OpportunityCreate,
    OpportunityResponse,
    OpportunitySourceCreate,
    OpportunitySummaryAssessment,
    OpportunityVerifyRequest,
)
from app.services.audit_service import record_audit_event

AUTHORIZED_ATS_DOMAINS = (
    "greenhouse.io",
    "lever.co",
    "myworkdayjobs.com",
    "ashbyhq.com",
    "smartrecruiters.com",
    "icims.com",
    "taleo.net",
    "bamboohr.com",
    "workable.com",
    "internship.aicte-india.org",
    "ncs.gov.in",
)

SUSPICIOUS_HOST_PATTERNS = (
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "shorturl.at",
    "rb.gy",
    "ngrok-free.app",
    "telegram.me",
    "t.me",
    "wa.me",
)

FEE_SCAM_PHRASES = (
    "application fee",
    "registration fee",
    "training fee",
    "security deposit",
    "pay to apply",
    "non-refundable fee",
    "processing fee",
)

AI_ML_KEYWORDS = (
    "machine learning",
    "artificial intelligence",
    "generative ai",
    "llm",
    "ai agent",
    "deep learning",
    "nlp",
    "computer vision",
    "ml ",
    " ai ",
)

SWE_KEYWORDS = (
    "software engineer",
    "software development",
    "backend",
    "full stack",
    "fullstack",
    "systems engineer",
    "platform engineer",
    "python developer",
    "c++",
)


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value.lower())).strip()


def _extract_host(url: str) -> str:
    parsed = urlparse(url.strip())
    return (parsed.hostname or "").lower()


def _registrable_domain(host: str) -> str:
    parts = [p for p in host.split(".") if p]
    if len(parts) >= 3 and parts[-2] in {"co", "ac", "gov", "org", "edu"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def compute_dedupe_fingerprint(employer_name: str, title: str, application_url: str) -> str:
    """Deterministic fingerprint for deduplicating listings across discovery runs."""
    parsed = urlparse(application_url.strip())
    normalized_url = f"{(parsed.hostname or '').lower()}{parsed.path.rstrip('/').lower()}"
    raw = f"{_normalize_text(employer_name)}|{_normalize_text(title)}|{normalized_url}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def evaluate_authenticity(
    *,
    employer_name: str,
    description: str,
    official_url: str,
    application_url: str,
    source: OpportunitySource | None = None,
) -> tuple[str, bool, str]:
    """Deterministic authenticity verification against domain, ATS, and scam signals."""
    official_parsed = urlparse(official_url.strip())
    app_parsed = urlparse(application_url.strip())
    official_host = (official_parsed.hostname or "").lower()
    app_host = (app_parsed.hostname or "").lower()

    notes: list[str] = []

    if official_parsed.scheme != "https" or app_parsed.scheme != "https":
        return (
            "SUSPICIOUS",
            False,
            "Rejected non-HTTPS URL: official and application URLs must use HTTPS.",
        )

    lower_desc = description.lower()
    for phrase in FEE_SCAM_PHRASES:
        if phrase in lower_desc:
            return (
                "REJECTED",
                False,
                f"Detected prohibited fee request phrase ('{phrase}') in opportunity description.",
            )

    for bad_host in SUSPICIOUS_HOST_PATTERNS:
        if app_host == bad_host or app_host.endswith(f".{bad_host}"):
            return (
                "SUSPICIOUS",
                False,
                f"Application URL uses untrusted redirect/messaging host '{app_host}'.",
            )

    if app_host in {"docs.google.com", "forms.gle"}:
        return (
            "UNVERIFIED",
            False,
            "Application points to an unverified Google Form; requires manual employer confirmation.",
        )

    official_root = _registrable_domain(official_host)
    app_root = _registrable_domain(app_host)
    employer_tokens = [
        tok for tok in _normalize_text(employer_name).split() if len(tok) >= 3
    ]

    same_org_domain = bool(official_root and official_root == app_root)
    is_authorized_ats = any(
        app_host == ats or app_host.endswith(f".{ats}") for ats in AUTHORIZED_ATS_DOMAINS
    )
    is_gov_or_edu = app_host.endswith((".gov.in", ".nic.in", ".ac.in", ".edu", ".gov"))
    registered_source_match = False
    if source and source.active and source.trust_tier in {"official", "authorized_ats", "government"}:
        source_root = _registrable_domain(_extract_host(source.base_url))
        if source_root in {official_root, app_root}:
            registered_source_match = True
            notes.append(f"Matched trusted source registry '{source.name}'.")

    employer_matches_official = any(tok in official_host for tok in employer_tokens)

    if (same_org_domain and (employer_matches_official or is_gov_or_edu or registered_source_match)):
        notes.append(f"Application host '{app_host}' matches official domain '{official_host}'.")
        return "VERIFIED", True, " ".join(notes)

    if is_authorized_ats and (employer_matches_official or registered_source_match):
        notes.append(
            f"Application uses authorized ATS host '{app_host}' linked to official domain '{official_host}'."
        )
        return "VERIFIED", True, " ".join(notes)

    if is_gov_or_edu and same_org_domain:
        notes.append(f"Verified official government/academic domain '{app_host}'.")
        return "VERIFIED", True, " ".join(notes)

    return (
        "UNVERIFIED",
        False,
        (
            f"Could not deterministically match employer '{employer_name}' with official host "
            f"'{official_host}' and application host '{app_host}'. Requires verification."
        ),
    )


def create_source(
    db: Session, *, user: User, payload: OpportunitySourceCreate, correlation_id: str
) -> OpportunitySource:
    normalized_url = payload.base_url.strip().rstrip("/")
    parsed = urlparse(normalized_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source base_url must be a valid HTTPS URL.",
        )

    existing = db.scalar(
        select(OpportunitySource).where(OpportunitySource.base_url == normalized_url)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An opportunity source with this base URL already exists.",
        )

    source = OpportunitySource(
        name=payload.name.strip(),
        source_type=payload.source_type,
        base_url=normalized_url,
        trust_tier=payload.trust_tier,
        automation_permitted=payload.automation_permitted,
        active=True,
    )
    db.add(source)
    db.flush()

    record_audit_event(
        db,
        action="source.create",
        resource_type="opportunity_source",
        resource_id=str(source.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"name": source.name, "base_url": source.base_url},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(source)
    return source


def list_sources(db: Session) -> list[OpportunitySource]:
    return list(
        db.scalars(select(OpportunitySource).order_by(OpportunitySource.name.asc())).all()
    )


def delete_source(
    db: Session, *, user: User, source_id: uuid.UUID, correlation_id: str
) -> None:
    source = db.scalar(select(OpportunitySource).where(OpportunitySource.id == source_id))
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    name = source.name
    db.delete(source)
    record_audit_event(
        db,
        action="source.delete",
        resource_type="opportunity_source",
        resource_id=str(source_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"name": name},
        correlation_id=correlation_id,
    )
    db.commit()


def ingest_opportunity(
    db: Session,
    *,
    user: User,
    payload: OpportunityCreate,
    correlation_id: str,
) -> tuple[Opportunity, bool]:
    """Create an opportunity or deterministically merge if a duplicate listing exists."""
    source = None
    if payload.source_id:
        source = db.scalar(
            select(OpportunitySource).where(OpportunitySource.id == payload.source_id)
        )

    fingerprint = compute_dedupe_fingerprint(
        payload.employer_name, payload.title, payload.application_url
    )

    auth_status, app_url_verified, auth_notes = evaluate_authenticity(
        employer_name=payload.employer_name,
        description=payload.description,
        official_url=payload.official_url,
        application_url=payload.application_url,
        source=source,
    )

    existing = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(
            or_(
                Opportunity.dedupe_fingerprint == fingerprint,
                (
                    func.lower(Opportunity.employer_name) == payload.employer_name.strip().lower()
                )
                & (func.lower(Opportunity.title) == payload.title.strip().lower())
                & (Opportunity.work_mode == payload.work_mode),
            )
        )
    )

    now = datetime.now(UTC)
    if existing:
        if len(payload.description.strip()) > len(existing.description):
            existing.description = payload.description.strip()
        if payload.deadline is not None:
            existing.deadline = payload.deadline
        if payload.stipend_amount is not None:
            existing.stipend_amount = payload.stipend_amount
            existing.stipend_currency = payload.stipend_currency
        merged_meta = dict(existing.raw_metadata or {})
        if payload.raw_metadata:
            merged_meta.update(payload.raw_metadata)
        alt_sources = list(merged_meta.get("alternate_sources") or [])
        source_entry = {
            "official_url": payload.official_url.strip(),
            "application_url": payload.application_url.strip(),
            "source_type": payload.source_type,
            "merged_at": now.isoformat(),
        }
        if not any(
            s.get("application_url") == source_entry["application_url"]
            and s.get("official_url") == source_entry["official_url"]
            for s in alt_sources
        ):
            alt_sources.append(source_entry)
        merged_meta["alternate_sources"] = alt_sources
        existing.raw_metadata = merged_meta
        existing.authenticity_status = auth_status
        existing.application_url_verified = app_url_verified
        existing.authenticity_notes = auth_notes
        existing.last_verified_at = now

        if payload.requirements and not existing.requirements:
            for req in payload.requirements:
                db.add(
                    OpportunityRequirement(
                        opportunity_id=existing.id,
                        requirement_type=req.requirement_type.strip().lower(),
                        requirement_text=req.requirement_text.strip(),
                        required_value=req.required_value,
                        verification_status="UNKNOWN",
                    )
                )

        # Invalidate approved preparation packages if opportunity content/requirements changed
        from app.models.application import Application, ApplicationEvent

        approved_apps = list(
            db.scalars(
                select(Application).where(
                    Application.opportunity_id == existing.id,
                    Application.approved_for_preparation_at.is_not(None),
                )
            ).all()
        )
        for app_rec in approved_apps:
            app_rec.approved_for_preparation_at = None
            app_rec.preparation_status = "NEEDS_REVIEW"
            chk = dict(app_rec.review_checklist_json or {})
            chk["approved_for_preparation"] = False
            chk["approval_invalidated_reason"] = (
                "Opportunity details or requirements updated; re-review required."
            )
            app_rec.review_checklist_json = chk
            db.add(
                ApplicationEvent(
                    application_id=app_rec.id,
                    event_type="APPROVAL_INVALIDATED",
                    event_details={"reason": "opportunity_updated"},
                )
            )

        record_audit_event(
            db,
            action="opportunity.dedupe_merged",
            resource_type="opportunity",
            resource_id=str(existing.id),
            outcome="SUCCESS",
            actor_type="user",
            actor_id=str(user.id),
            user_id=user.id,
            details={"employer": existing.employer_name, "title": existing.title},
            correlation_id=correlation_id,
        )
        db.commit()
        db.refresh(existing)
        return existing, True

    opp = Opportunity(
        source_id=source.id if source else None,
        employer_name=payload.employer_name.strip(),
        title=payload.title.strip(),
        description=payload.description.strip(),
        official_url=payload.official_url.strip(),
        application_url=payload.application_url.strip(),
        application_url_verified=app_url_verified,
        location=payload.location.strip(),
        country=payload.country.strip() if payload.country else None,
        work_mode=payload.work_mode,
        internship_type=payload.internship_type,
        stipend_amount=payload.stipend_amount,
        stipend_currency=payload.stipend_currency,
        deadline=payload.deadline,
        source_type=payload.source_type,
        authenticity_status=auth_status,
        authenticity_notes=auth_notes,
        is_sample=payload.is_sample,
        dedupe_fingerprint=fingerprint,
        raw_metadata=payload.raw_metadata,
        last_verified_at=now,
    )
    db.add(opp)
    db.flush()

    for req in payload.requirements:
        db.add(
            OpportunityRequirement(
                opportunity_id=opp.id,
                requirement_type=req.requirement_type.strip().lower(),
                requirement_text=req.requirement_text.strip(),
                required_value=req.required_value,
                verification_status="UNKNOWN",
            )
        )

    record_audit_event(
        db,
        action="opportunity.create",
        resource_type="opportunity",
        resource_id=str(opp.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "employer": opp.employer_name,
            "authenticity_status": opp.authenticity_status,
            "is_sample": opp.is_sample,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(opp)
    return opp, False


def _attach_latest_assessment(
    db: Session, user: User, opp: Opportunity
) -> OpportunityResponse:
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

    summary = None
    if latest_elig or latest_fund:
        summary = OpportunitySummaryAssessment(
            eligibility_status=latest_elig.overall_status if latest_elig else None,
            eligibility_score=latest_elig.score if latest_elig else None,
            funding_status=latest_fund.funding_status if latest_fund else None,
            priority_rank=latest_fund.priority_rank if latest_fund else None,
            net_benefit=latest_fund.net_benefit if latest_fund else None,
            funding_currency=latest_fund.currency if latest_fund else None,
        )

    resp = OpportunityResponse.model_validate(opp)
    resp.latest_assessment = summary
    return resp


def get_opportunity_detail(
    db: Session, *, user: User, opportunity_id: uuid.UUID
) -> OpportunityResponse:
    opp = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(Opportunity.id == opportunity_id)
    )
    if not opp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found."
        )
    return _attach_latest_assessment(db, user, opp)


def search_opportunities(
    db: Session,
    *,
    user: User,
    q: str | None = None,
    work_mode: str | None = None,
    paid_only: bool = False,
    international_only: bool = False,
    government_only: bool = False,
    authenticity_status: str | None = None,
    funding_status: str | None = None,
    domain: str | None = None,
    employer: str | None = None,
    include_samples: bool = True,
    sort_by: str = "discovered_at",
) -> list[OpportunityResponse]:
    stmt = (
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .order_by(desc(Opportunity.discovered_at))
    )

    if not include_samples:
        stmt = stmt.where(Opportunity.is_sample.is_(False))
    if work_mode:
        stmt = stmt.where(Opportunity.work_mode == work_mode)
    if paid_only:
        stmt = stmt.where(Opportunity.stipend_amount.is_not(None), Opportunity.stipend_amount > 0)
    if international_only:
        stmt = stmt.where(
            Opportunity.country.is_not(None),
            func.lower(Opportunity.country) != "india",
        )
    if government_only:
        stmt = stmt.where(Opportunity.internship_type.in_(["government", "aicte", "public_sector"]))
    if authenticity_status:
        stmt = stmt.where(Opportunity.authenticity_status == authenticity_status)
    if employer:
        stmt = stmt.where(Opportunity.employer_name.ilike(f"%{employer.strip()}%"))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Opportunity.title.ilike(pattern),
                Opportunity.employer_name.ilike(pattern),
                Opportunity.description.ilike(pattern),
                Opportunity.location.ilike(pattern),
            )
        )

    opportunities = list(db.scalars(stmt).all())
    results: list[OpportunityResponse] = []

    for opp in opportunities:
        if domain:
            haystack = f" {opp.title.lower()} {opp.description.lower()} "
            if domain == "ai_ml" and not any(k in haystack for k in AI_ML_KEYWORDS):
                continue
            if domain == "software_engineering" and not any(k in haystack for k in SWE_KEYWORDS):
                continue

        resp = _attach_latest_assessment(db, user, opp)
        if funding_status and (
            not resp.latest_assessment or resp.latest_assessment.funding_status != funding_status
        ):
            continue
        results.append(resp)

    if sort_by == "deadline":
        results.sort(
            key=lambda o: (
                o.deadline is None,
                o.deadline or datetime.max.replace(tzinfo=UTC),
            )
        )
    elif sort_by == "stipend_desc":
        results.sort(key=lambda o: (o.stipend_amount or Decimal(-1)), reverse=True)
    elif sort_by == "priority":
        results.sort(
            key=lambda o: (
                o.latest_assessment is None or o.latest_assessment.priority_rank is None,
                o.latest_assessment.priority_rank if o.latest_assessment and o.latest_assessment.priority_rank is not None else 99,
            )
        )

    return results


def verify_opportunity(
    db: Session,
    *,
    user: User,
    opportunity_id: uuid.UUID,
    payload: OpportunityVerifyRequest,
    correlation_id: str,
) -> OpportunityResponse:
    opp = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(Opportunity.id == opportunity_id)
    )
    if not opp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found."
        )

    source = (
        db.scalar(select(OpportunitySource).where(OpportunitySource.id == opp.source_id))
        if opp.source_id
        else None
    )

    if payload.manual_override_status:
        opp.authenticity_status = payload.manual_override_status
        opp.application_url_verified = payload.manual_override_status == "VERIFIED"
        opp.authenticity_notes = payload.notes or f"Manually marked {payload.manual_override_status}."
    else:
        auth_status, app_ok, notes = evaluate_authenticity(
            employer_name=opp.employer_name,
            description=opp.description,
            official_url=opp.official_url,
            application_url=opp.application_url,
            source=source,
        )
        opp.authenticity_status = auth_status
        opp.application_url_verified = app_ok
        opp.authenticity_notes = notes

    opp.last_verified_at = datetime.now(UTC)
    record_audit_event(
        db,
        action="opportunity.verify",
        resource_type="opportunity",
        resource_id=str(opp.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"authenticity_status": opp.authenticity_status},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(opp)
    return _attach_latest_assessment(db, user, opp)


def delete_opportunity(
    db: Session, *, user: User, opportunity_id: uuid.UUID, correlation_id: str
) -> None:
    opp = db.scalar(select(Opportunity).where(Opportunity.id == opportunity_id))
    if not opp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found."
        )
    title = opp.title
    db.delete(opp)
    record_audit_event(
        db,
        action="opportunity.delete",
        resource_type="opportunity",
        resource_id=str(opportunity_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"title": title},
        correlation_id=correlation_id,
    )
    db.commit()


def seed_clearly_labeled_sample_opportunities(
    db: Session, *, user: User, correlation_id: str
) -> list[OpportunityResponse]:
    """Insert clearly marked is_sample=True records covering all policy & testing scenarios."""
    now = datetime.now(UTC)
    samples: list[OpportunityCreate] = [
        OpportunityCreate(
            employer_name="HuggingFace",
            title="[SAMPLE] Generative AI & LLM Engineering Intern",
            description=(
                "SAMPLE RECORD FOR TESTING: Build open-source LLM agent workflows, Python SDKs, "
                "and evaluation pipelines. Open to B.Tech Computer Science / AI & ML undergraduates "
                "graduating in 2028 or 2029. Minimum CGPA 8.0/10. Paid remote global internship."
            ),
            official_url="https://huggingface.co/jobs",
            application_url="https://apply.workable.com/huggingface/j/sample-llm-intern/",
            location="Remote (Global)",
            country="International",
            work_mode="remote",
            internship_type="private",
            stipend_amount=Decimal("2500.00"),
            stipend_currency="USD",
            deadline=now + timedelta(days=20),
            source_type="sample_fixture",
            is_sample=True,
            raw_metadata={
                "sample_scenario": "priority_1_paid_remote_eligible",
                "funding_defaults": {
                    "currency": "USD",
                    "confirmed_stipend": "2500.00",
                    "stipend_is_confirmed": True,
                },
            },
            requirements=[
                {
                    "requirement_type": "degree",
                    "requirement_text": "Pursuing B.Tech or Bachelor's in CS/AI",
                    "required_value": "B.Tech",
                },
                {
                    "requirement_type": "graduation_year",
                    "requirement_text": "Graduating in 2028 or 2029",
                    "required_value": "2028,2029",
                },
                {
                    "requirement_type": "cgpa",
                    "requirement_text": "Minimum CGPA 8.0 on 10-point scale",
                    "required_value": "8.0",
                },
                {
                    "requirement_type": "skills",
                    "requirement_text": "Proficiency in Python and Machine Learning",
                    "required_value": "Python,Machine Learning",
                },
            ],
        ),
        OpportunityCreate(
            employer_name="ETH Zurich AI Center",
            title="[SAMPLE] Fully Funded International AI Research Summer Fellowship",
            description=(
                "SAMPLE RECORD FOR TESTING: Conduct research on LLM reasoning and AI agents. "
                "Fully funded international program covering round-trip flights, housing, visa, "
                "health insurance, and CHF 4,500 stipend. Open to international Computer Science students."
            ),
            official_url="https://ai.ethz.ch/careers",
            application_url="https://ai.ethz.ch/careers/sample-summer-fellowship",
            location="Zurich, Switzerland",
            country="Switzerland",
            work_mode="onsite",
            internship_type="research",
            stipend_amount=Decimal("4500.00"),
            stipend_currency="CHF",
            deadline=now + timedelta(days=30),
            source_type="sample_fixture",
            is_sample=True,
            raw_metadata={
                "sample_scenario": "priority_2_fully_funded_international",
                "funding_defaults": {
                    "currency": "CHF",
                    "confirmed_stipend": "4500.00",
                    "confirmed_travel_support": "1400.00",
                    "confirmed_accommodation_support": "2200.00",
                    "other_confirmed_support": "500.00",
                    "flight_cost": "1200.00",
                    "visa_cost": "250.00",
                    "insurance_cost": "250.00",
                    "accommodation_cost": "2200.00",
                    "food_cost": "1200.00",
                    "local_transport_cost": "200.00",
                    "travel_coverage_confirmed": True,
                    "accommodation_coverage_confirmed": True,
                },
            },
            requirements=[
                {
                    "requirement_type": "degree",
                    "requirement_text": "Undergraduate in Computer Science / AI",
                    "required_value": "B.Tech",
                },
                {
                    "requirement_type": "cgpa",
                    "requirement_text": "Minimum CGPA 8.5",
                    "required_value": "8.5",
                },
                {
                    "requirement_type": "skills",
                    "requirement_text": "Python and Artificial Intelligence",
                    "required_value": "Python,Artificial Intelligence",
                },
            ],
        ),
        OpportunityCreate(
            employer_name="AICTE Digital India Portal",
            title="[SAMPLE] Unpaid AICTE AI Awareness Intern",
            description=(
                "SAMPLE RECORD FOR TESTING: Unpaid government/AICTE internship with zero stipend. "
                "Must be deterministically excluded by priority policy."
            ),
            official_url="https://internship.aicte-india.org/",
            application_url="https://internship.aicte-india.org/sample-unpaid-ai",
            location="Remote (India)",
            country="India",
            work_mode="remote",
            internship_type="aicte",
            stipend_amount=Decimal("0.00"),
            stipend_currency="INR",
            deadline=now + timedelta(days=15),
            source_type="sample_fixture",
            is_sample=True,
            raw_metadata={"sample_scenario": "excluded_unpaid_aicte"},
            requirements=[],
        ),
        OpportunityCreate(
            employer_name="GlobalTech Berlin Lab",
            title="[SAMPLE] Partially Funded International Software Engineering Intern",
            description=(
                "SAMPLE RECORD FOR TESTING: On-site Software Engineering and Backend Python internship "
                "in Berlin. Provides EUR 1,200 stipend; intern covers flights, visa, insurance, and housing."
            ),
            official_url="https://globaltechberlin.de/careers",
            application_url="https://globaltechberlin.de/careers/sample-swe-intern",
            location="Berlin, Germany",
            country="Germany",
            work_mode="onsite",
            internship_type="private",
            stipend_amount=Decimal("1200.00"),
            stipend_currency="EUR",
            deadline=now + timedelta(days=25),
            source_type="sample_fixture",
            is_sample=True,
            raw_metadata={
                "sample_scenario": "priority_5_partially_funded_international",
                "funding_defaults": {
                    "currency": "EUR",
                    "confirmed_stipend": "1200.00",
                    "flight_cost": "900.00",
                    "visa_cost": "150.00",
                    "insurance_cost": "200.00",
                    "accommodation_cost": "1800.00",
                    "food_cost": "600.00",
                    "local_transport_cost": "120.00",
                    "travel_coverage_confirmed": False,
                    "accommodation_coverage_confirmed": False,
                },
            },
            requirements=[
                {
                    "requirement_type": "skills",
                    "requirement_text": "Python and C++",
                    "required_value": "Python,C++",
                }
            ],
        ),
        OpportunityCreate(
            employer_name="Suspicious FastTrack Internships",
            title="[SAMPLE] Guaranteed AI Intern (Pay Registration Fee)",
            description=(
                "SAMPLE RECORD FOR TESTING: Pay a small registration fee of INR 1999 to unlock "
                "guaranteed AI internship certificate."
            ),
            official_url="https://fasttrack-example.invalid/jobs",
            application_url="https://bit.ly/fake-ai-intern",
            location="Remote",
            country="India",
            work_mode="remote",
            internship_type="private",
            stipend_amount=Decimal("15000.00"),
            stipend_currency="INR",
            deadline=now + timedelta(days=10),
            source_type="sample_fixture",
            is_sample=True,
            raw_metadata={"sample_scenario": "rejected_fee_scam"},
            requirements=[],
        ),
    ]

    created: list[OpportunityResponse] = []
    for item in samples:
        opp, _ = ingest_opportunity(db, user=user, payload=item, correlation_id=correlation_id)
        created.append(_attach_latest_assessment(db, user, opp))
    return created
