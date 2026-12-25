"""Structured Career Evidence Registry synchronizing profile facts and resume-extracted claims.

Distinguishes strictly between:
- USER_CONFIRMED (verified profile facts)
- RESUME_EXTRACTED (page-cited claims from PDF — never auto-promoted to USER_CONFIRMED)
- UNVERIFIED (unconfirmed profile fields, e.g., unconfirmed CGPA)
- MISSING (explicitly absent profile facts so drafts never fabricate them)
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.evidence import CareerEvidence
from app.models.profile import CareerProfile, Certification, Project, Resume, Skill
from app.models.user import User
from app.services.profile_service import get_current_profile

EVIDENCE_UUID_NAMESPACE = uuid.UUID("7f38c4e1-9a4b-4b23-9e87-42b7c219a055")


def _stable_evidence_id(user_id: uuid.UUID, source_type: str, key: str) -> uuid.UUID:
    return uuid.uuid5(EVIDENCE_UUID_NAMESPACE, f"{user_id}:{source_type}:{key}")


SECTION_CATEGORY_HINTS: list[tuple[str, re.Pattern[str]]] = [
    ("education", re.compile(r"\b(b\.?tech|university|academy|college|cgpa|gpa|degree|graduat)", re.IGNORECASE)),
    ("certification", re.compile(r"\b(certif|coursera|deeplearning\.ai|aws certified|nptel)", re.IGNORECASE)),
    ("experience", re.compile(r"\b(intern|experience|worked at|engineer at|research assistant)", re.IGNORECASE)),
    ("project", re.compile(r"\b(project|built|developed|github\.com|implemented|platform|system)", re.IGNORECASE)),
    ("achievement", re.compile(r"\b(hackathon|winner|award|finalist|rank|scholarship|published)", re.IGNORECASE)),
    ("skill", re.compile(r"\b(python|c\+\+|typescript|fastapi|pytorch|tensorflow|sql|docker|llm|machine learning|react|next\.js)", re.IGNORECASE)),
]


def _classify_resume_line(line: str) -> str:
    for category, pattern in SECTION_CATEGORY_HINTS:
        if pattern.search(line):
            return category
    return "other"


def sync_profile_evidence(db: Session, *, user: User) -> list[CareerEvidence]:
    """Rebuild profile-derived CareerEvidence rows with stable deterministic UUIDs."""
    profile: CareerProfile = get_current_profile(db, user)
    skills = list(db.scalars(select(Skill).where(Skill.user_id == user.id)).all())
    projects = list(db.scalars(select(Project).where(Project.user_id == user.id)).all())
    certs = list(db.scalars(select(Certification).where(Certification.user_id == user.id)).all())

    db.execute(
        delete(CareerEvidence).where(
            CareerEvidence.user_id == user.id,
            CareerEvidence.source_type == "profile",
        )
    )

    items: list[CareerEvidence] = []
    v_tag = f"career_profile:v{profile.profile_version}"

    def _add(
        *,
        stable_key: str,
        claim_text: str,
        category: str,
        source_reference_id: str,
        source_field_or_page: str,
        verification_status: str,
    ) -> None:
        items.append(
            CareerEvidence(
                id=_stable_evidence_id(user.id, "profile", stable_key),
                user_id=user.id,
                claim_text=claim_text,
                category=category,
                source_type="profile",
                source_reference_id=source_reference_id,
                source_field_or_page=source_field_or_page,
                verification_status=verification_status,
            )
        )

    # Education (degree + discipline + institution + graduation year)
    spec_part = f" ({profile.specialization})" if profile.specialization else ""
    _add(
        stable_key="profile.education",
        claim_text=(
            f"Pursuing {profile.degree} in {profile.discipline}{spec_part} at "
            f"{profile.institution} ({profile.country}), expected graduation {profile.graduation_year}."
        ),
        category="education",
        source_reference_id=str(profile.id),
        source_field_or_page=f"{v_tag}.education",
        verification_status="USER_CONFIRMED",
    )

    # CGPA — explicitly distinguishes USER_CONFIRMED vs UNVERIFIED vs MISSING
    if profile.cgpa is None:
        _add(
            stable_key="profile.cgpa",
            claim_text="CGPA is not recorded in career profile.",
            category="education",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.cgpa",
            verification_status="MISSING",
        )
    else:
        _add(
            stable_key="profile.cgpa",
            claim_text=f"Recorded CGPA is {profile.cgpa}/{profile.cgpa_scale}.",
            category="education",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.cgpa",
            verification_status=(
                "USER_CONFIRMED" if profile.cgpa_last_confirmed_at is not None else "UNVERIFIED"
            ),
        )

    # Availability
    if profile.availability_window:
        dur = (
            f" ({profile.preferred_internship_duration})"
            if profile.preferred_internship_duration
            else ""
        )
        _add(
            stable_key="profile.availability_window",
            claim_text=f"Available for internship: {profile.availability_window}{dur}.",
            category="other",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.availability_window",
            verification_status="USER_CONFIRMED",
        )
    else:
        _add(
            stable_key="profile.availability_window",
            claim_text="Internship availability dates are not yet specified in profile.",
            category="other",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.availability_window",
            verification_status="MISSING",
        )

    # Links & technical direction
    if profile.github_url:
        _add(
            stable_key="profile.github_url",
            claim_text=f"GitHub profile: {profile.github_url}",
            category="project",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.github_url",
            verification_status="USER_CONFIRMED",
        )
    if profile.portfolio_url:
        _add(
            stable_key="profile.portfolio_url",
            claim_text=f"Portfolio website: {profile.portfolio_url}",
            category="project",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.portfolio_url",
            verification_status="USER_CONFIRMED",
        )
    if profile.technical_interests:
        _add(
            stable_key="profile.technical_interests",
            claim_text=f"Technical focus areas: {', '.join(profile.technical_interests)}.",
            category="skill",
            source_reference_id=str(profile.id),
            source_field_or_page=f"{v_tag}.technical_interests",
            verification_status="USER_CONFIRMED",
        )

    # Skills
    for sk in skills:
        ev_part = f" (evidence: {sk.evidence_url})" if sk.evidence_url else ""
        _add(
            stable_key=f"skill.{sk.id}",
            claim_text=f"Skill: {sk.skill_name} — {sk.proficiency} proficiency{ev_part}.",
            category="skill",
            source_reference_id=str(sk.id),
            source_field_or_page=f"skill:{sk.skill_name}",
            verification_status="USER_CONFIRMED" if sk.verified else "UNVERIFIED",
        )

    # Projects
    for proj in projects:
        techs = f" Technologies: {', '.join(proj.technologies)}." if proj.technologies else ""
        repo = f" Repo: {proj.repository_url}." if proj.repository_url else ""
        _add(
            stable_key=f"project.{proj.id}",
            claim_text=f"Project '{proj.project_name}': {proj.description}{techs}{repo}",
            category="project",
            source_reference_id=str(proj.id),
            source_field_or_page=f"project:{proj.project_name}",
            verification_status=(
                "USER_CONFIRMED" if proj.evidence_status == "verified" else "UNVERIFIED"
            ),
        )

    # Certifications
    for cert in certs:
        issued = f" ({cert.issued_date})" if cert.issued_date else ""
        _add(
            stable_key=f"certification.{cert.id}",
            claim_text=f"Certification: {cert.title} by {cert.issuer}{issued}.",
            category="certification",
            source_reference_id=str(cert.id),
            source_field_or_page=f"certification:{cert.title}",
            verification_status="USER_CONFIRMED" if cert.verified else "UNVERIFIED",
        )

    db.add_all(items)
    db.commit()
    return items


def sync_resume_evidence(db: Session, *, user: User, resume: Resume) -> list[CareerEvidence]:
    """Extract page-referenced RESUME_EXTRACTED claims from a parsed PDF resume.

    Resume-extracted claims are NEVER automatically marked USER_CONFIRMED.
    """
    db.execute(
        delete(CareerEvidence).where(
            CareerEvidence.user_id == user.id,
            CareerEvidence.source_type == "resume",
            CareerEvidence.source_reference_id == str(resume.id),
        )
    )

    if resume.extraction_status != "EXTRACTED":
        db.commit()
        return []

    items: list[CareerEvidence] = []
    seen: set[str] = set()
    for page in resume.extracted_pages_json or []:
        page_num = int(page.get("page_number", 1))
        text = str(page.get("text", ""))
        for raw_line in text.splitlines():
            line = re.sub(r"\s+", " ", raw_line).strip(" •-*\t")
            if len(line) < 12 or len(line) > 300:
                continue
            key = line.lower()
            if key in seen:
                continue
            seen.add(key)
            category = _classify_resume_line(line)
            items.append(
                CareerEvidence(
                    user_id=user.id,
                    claim_text=line,
                    category=category,
                    source_type="resume",
                    source_reference_id=str(resume.id),
                    source_field_or_page=f"resume:v{resume.version}:page_{page_num}",
                    verification_status="RESUME_EXTRACTED",
                )
            )
            if len(items) >= 40:
                break
        if len(items) >= 40:
            break

    db.add_all(items)
    db.commit()
    return items


def delete_resume_evidence(db: Session, *, user: User, resume_id_str: str) -> None:
    db.execute(
        delete(CareerEvidence).where(
            CareerEvidence.user_id == user.id,
            CareerEvidence.source_type == "resume",
            CareerEvidence.source_reference_id == resume_id_str,
        )
    )
    db.commit()


def list_user_evidence(
    db: Session,
    *,
    user: User,
    category: str | None = None,
    source_type: str | None = None,
    verification_status: str | None = None,
    sync_first: bool = True,
) -> list[CareerEvidence]:
    if sync_first:
        sync_profile_evidence(db, user=user)
    stmt = select(CareerEvidence).where(CareerEvidence.user_id == user.id)
    if category:
        stmt = stmt.where(CareerEvidence.category == category)
    if source_type:
        stmt = stmt.where(CareerEvidence.source_type == source_type)
    if verification_status:
        stmt = stmt.where(CareerEvidence.verification_status == verification_status)
    stmt = stmt.order_by(CareerEvidence.source_type.asc(), CareerEvidence.created_at.desc())
    return list(db.scalars(stmt).all())
