"""Career profile, version history, skills, projects, and certifications API router."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.profile import (
    CareerProfileResponse,
    CareerProfileUpdate,
    CertificationCreate,
    CertificationResponse,
    FullCareerProfileResponse,
    ProjectCreate,
    ProjectResponse,
    SkillCreate,
    SkillResponse,
)
from app.services.profile_service import (
    add_certification,
    add_project,
    add_skill,
    delete_certification,
    delete_project,
    delete_skill,
    get_full_profile_bundle,
    list_profile_versions,
    update_career_profile,
)

router = APIRouter(prefix="/profile", tags=["profile"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


@router.get("", response_model=FullCareerProfileResponse)
def read_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FullCareerProfileResponse:
    bundle = get_full_profile_bundle(db, user)
    return FullCareerProfileResponse(
        profile=CareerProfileResponse.model_validate(bundle["profile"]),
        total_versions=bundle["total_versions"],
        skills=[SkillResponse.model_validate(s) for s in bundle["skills"]],
        projects=[ProjectResponse.model_validate(p) for p in bundle["projects"]],
        certifications=[CertificationResponse.model_validate(c) for c in bundle["certifications"]],
    )


@router.put("", response_model=CareerProfileResponse)
def edit_profile(
    payload: CareerProfileUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareerProfileResponse:
    updated = update_career_profile(
        db, user=user, payload=payload, correlation_id=_correlation_id(request)
    )
    return CareerProfileResponse.model_validate(updated)


@router.get("/versions", response_model=list[CareerProfileResponse])
def read_profile_versions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CareerProfileResponse]:
    versions = list_profile_versions(db, user)
    return [CareerProfileResponse.model_validate(v) for v in versions]


@router.post("/skills", response_model=SkillResponse, status_code=status.HTTP_201_CREATED)
def create_skill(
    payload: SkillCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SkillResponse:
    skill = add_skill(db, user=user, payload=payload, correlation_id=_correlation_id(request))
    return SkillResponse.model_validate(skill)


@router.delete("/skills/{skill_id}", response_model=MessageResponse)
def remove_skill(
    skill_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    delete_skill(db, user=user, skill_id=skill_id, correlation_id=_correlation_id(request))
    return MessageResponse(message="Skill removed.")


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = add_project(db, user=user, payload=payload, correlation_id=_correlation_id(request))
    return ProjectResponse.model_validate(project)


@router.delete("/projects/{project_id}", response_model=MessageResponse)
def remove_project(
    project_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    delete_project(db, user=user, project_id=project_id, correlation_id=_correlation_id(request))
    return MessageResponse(message="Project removed.")


@router.post(
    "/certifications", response_model=CertificationResponse, status_code=status.HTTP_201_CREATED
)
def create_certification(
    payload: CertificationCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CertificationResponse:
    cert = add_certification(db, user=user, payload=payload, correlation_id=_correlation_id(request))
    return CertificationResponse.model_validate(cert)


@router.delete("/certifications/{certification_id}", response_model=MessageResponse)
def remove_certification(
    certification_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    delete_certification(
        db, user=user, certification_id=certification_id, correlation_id=_correlation_id(request)
    )
    return MessageResponse(message="Certification removed.")
