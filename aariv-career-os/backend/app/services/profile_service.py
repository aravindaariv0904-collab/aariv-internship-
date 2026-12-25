"""Versioned career profile, skills, projects, and certifications management service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.profile import CareerProfile, Certification, Project, Skill
from app.models.user import User
from app.schemas.profile import (
    CareerProfileUpdate,
    CertificationCreate,
    ProjectCreate,
    SkillCreate,
)
from app.services.audit_service import record_audit_event


def get_current_profile(db: Session, user: User) -> CareerProfile:
    profile = db.scalar(
        select(CareerProfile)
        .where(CareerProfile.user_id == user.id, CareerProfile.is_current.is_(True))
        .order_by(desc(CareerProfile.profile_version))
    )
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Career profile not found.",
        )
    return profile


def get_full_profile_bundle(db: Session, user: User) -> dict:
    current = get_current_profile(db, user)
    total_versions = (
        db.scalar(select(func.count(CareerProfile.id)).where(CareerProfile.user_id == user.id))
        or 1
    )
    skills = db.scalars(
        select(Skill).where(Skill.user_id == user.id).order_by(Skill.skill_name.asc())
    ).all()
    projects = db.scalars(
        select(Project).where(Project.user_id == user.id).order_by(desc(Project.updated_at))
    ).all()
    certifications = db.scalars(
        select(Certification)
        .where(Certification.user_id == user.id)
        .order_by(desc(Certification.updated_at))
    ).all()
    return {
        "profile": current,
        "total_versions": total_versions,
        "skills": list(skills),
        "projects": list(projects),
        "certifications": list(certifications),
    }


def list_profile_versions(db: Session, user: User) -> list[CareerProfile]:
    return list(
        db.scalars(
            select(CareerProfile)
            .where(CareerProfile.user_id == user.id)
            .order_by(desc(CareerProfile.profile_version))
        ).all()
    )


def update_career_profile(
    db: Session,
    *,
    user: User,
    payload: CareerProfileUpdate,
    correlation_id: str,
) -> CareerProfile:
    """Create a new versioned CareerProfile snapshot while marking prior versions non-current."""
    current = get_current_profile(db, user)
    next_version = current.profile_version + 1
    current.is_current = False

    cgpa_confirmed_at = current.cgpa_last_confirmed_at
    if payload.confirm_cgpa_current and payload.cgpa is not None:
        cgpa_confirmed_at = datetime.now(UTC)
    elif payload.cgpa != current.cgpa:
        # Reset confirmation timestamp when CGPA changes unless explicitly confirmed
        cgpa_confirmed_at = datetime.now(UTC) if payload.confirm_cgpa_current else None

    new_profile = CareerProfile(
        user_id=user.id,
        profile_version=next_version,
        is_current=True,
        degree=payload.degree.strip(),
        discipline=payload.discipline.strip(),
        specialization=payload.specialization.strip() if payload.specialization else None,
        institution=payload.institution.strip(),
        country=payload.country.strip(),
        graduation_year=payload.graduation_year,
        cgpa=payload.cgpa,
        cgpa_scale=payload.cgpa_scale,
        cgpa_last_confirmed_at=cgpa_confirmed_at,
        current_academic_year=payload.current_academic_year,
        semester=payload.semester,
        availability_window=payload.availability_window,
        preferred_internship_duration=payload.preferred_internship_duration,
        work_authorization=payload.work_authorization,
        nationality=payload.nationality,
        preferred_roles=[r.strip() for r in payload.preferred_roles if r.strip()],
        preferred_locations=[loc.strip() for loc in payload.preferred_locations if loc.strip()],
        remote_preference=payload.remote_preference,
        primary_language=payload.primary_language,
        dsa_language=payload.dsa_language,
        technical_interests=[i.strip() for i in payload.technical_interests if i.strip()],
        portfolio_url=payload.portfolio_url,
        github_url=payload.github_url,
        linkedin_url=payload.linkedin_url,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        city=payload.city,
        change_note=payload.change_note or f"Updated to version {next_version}",
    )
    db.add(new_profile)
    db.flush()

    record_audit_event(
        db,
        action="profile.update",
        resource_type="career_profile",
        resource_id=str(new_profile.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "previous_version": current.profile_version,
            "new_version": next_version,
            "cgpa_confirmed": payload.confirm_cgpa_current,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(new_profile)
    return new_profile


def add_skill(db: Session, *, user: User, payload: SkillCreate, correlation_id: str) -> Skill:
    normalized = payload.skill_name.strip()
    existing = db.scalar(
        select(Skill).where(
            Skill.user_id == user.id, func.lower(Skill.skill_name) == normalized.lower()
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Skill '{normalized}' already exists.",
        )

    skill = Skill(
        user_id=user.id,
        skill_name=normalized,
        category=payload.category.strip(),
        proficiency=payload.proficiency,
        evidence_url=payload.evidence_url,
        verified=payload.verified,
    )
    db.add(skill)
    db.flush()

    record_audit_event(
        db,
        action="profile.skill.create",
        resource_type="skill",
        resource_id=str(skill.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"skill_name": skill.skill_name},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(skill)
    return skill


def delete_skill(db: Session, *, user: User, skill_id: uuid.UUID, correlation_id: str) -> None:
    skill = db.scalar(select(Skill).where(Skill.id == skill_id, Skill.user_id == user.id))
    if not skill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found.")
    skill_name = skill.skill_name
    db.delete(skill)
    record_audit_event(
        db,
        action="profile.skill.delete",
        resource_type="skill",
        resource_id=str(skill_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"skill_name": skill_name},
        correlation_id=correlation_id,
    )
    db.commit()


def add_project(
    db: Session, *, user: User, payload: ProjectCreate, correlation_id: str
) -> Project:
    project = Project(
        user_id=user.id,
        project_name=payload.project_name.strip(),
        description=payload.description.strip(),
        technologies=[t.strip() for t in payload.technologies if t.strip()],
        repository_url=payload.repository_url,
        portfolio_url=payload.portfolio_url,
        evidence_status=payload.evidence_status,
    )
    db.add(project)
    db.flush()
    record_audit_event(
        db,
        action="profile.project.create",
        resource_type="project",
        resource_id=str(project.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"project_name": project.project_name},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(project)
    return project


def delete_project(
    db: Session, *, user: User, project_id: uuid.UUID, correlation_id: str
) -> None:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    name = project.project_name
    db.delete(project)
    record_audit_event(
        db,
        action="profile.project.delete",
        resource_type="project",
        resource_id=str(project_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"project_name": name},
        correlation_id=correlation_id,
    )
    db.commit()


def add_certification(
    db: Session, *, user: User, payload: CertificationCreate, correlation_id: str
) -> Certification:
    cert = Certification(
        user_id=user.id,
        title=payload.title.strip(),
        issuer=payload.issuer.strip(),
        issued_date=payload.issued_date,
        credential_url=payload.credential_url,
        verified=payload.verified,
    )
    db.add(cert)
    db.flush()
    record_audit_event(
        db,
        action="profile.certification.create",
        resource_type="certification",
        resource_id=str(cert.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"title": cert.title},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(cert)
    return cert


def delete_certification(
    db: Session, *, user: User, certification_id: uuid.UUID, correlation_id: str
) -> None:
    cert = db.scalar(
        select(Certification).where(
            Certification.id == certification_id, Certification.user_id == user.id
        )
    )
    if not cert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Certification not found."
        )
    title = cert.title
    db.delete(cert)
    record_audit_event(
        db,
        action="profile.certification.delete",
        resource_type="certification",
        resource_id=str(certification_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"title": title},
        correlation_id=correlation_id,
    )
    db.commit()
