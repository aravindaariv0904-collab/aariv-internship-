"""Authenticated Resume Library and Career Evidence Registry API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.evidence import CareerEvidence
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.preparation import (
    EvidenceCreateRequest,
    EvidenceItemResponse,
    ResumeActivateRequest,
    ResumeDetailResponse,
    ResumeResponse,
    ResumeUploadResponse,
)
from app.services.audit_service import record_audit_event
from app.services.evidence_service import (
    delete_resume_evidence,
    list_user_evidence,
    sync_resume_evidence,
)
from app.services.resume_service import (
    activate_resume,
    delete_resume,
    get_owned_resume,
    list_user_resumes,
    reextract_resume,
    replace_resume_file,
    serialize_resume_detail,
    upload_resume,
)

router = APIRouter(tags=["resumes_and_evidence"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


@router.get("/resumes", response_model=list[ResumeResponse])
def get_resumes(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResumeResponse]:
    return [ResumeResponse.model_validate(r) for r in list_user_resumes(db, user=user)]


@router.post("/resumes", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def create_resume(
    request: Request,
    file: UploadFile = File(...),
    label: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeUploadResponse:
    raw_bytes = await file.read()
    resume, duplicate = upload_resume(
        db,
        user=user,
        filename=file.filename,
        content_type=file.content_type,
        raw_bytes=raw_bytes,
        label=label,
        correlation_id=_correlation_id(request),
    )
    if not duplicate:
        sync_resume_evidence(db, user=user, resume=resume)
    return ResumeUploadResponse(
        resume=serialize_resume_detail(resume),
        duplicate_detected=duplicate,
        message=(
            f"Duplicate resume detected (matches existing version v{resume.version})."
            if duplicate
            else f"Uploaded resume version v{resume.version} ({resume.extraction_status})."
        ),
    )


@router.get("/resumes/{resume_id}", response_model=ResumeDetailResponse)
def get_resume_detail(
    resume_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeDetailResponse:
    resume = get_owned_resume(db, user=user, resume_id=resume_id)
    return serialize_resume_detail(resume)


@router.post("/resumes/{resume_id}/extract", response_model=ResumeDetailResponse)
def extract_resume_text(
    resume_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeDetailResponse:
    resume = reextract_resume(
        db, user=user, resume_id=resume_id, correlation_id=_correlation_id(request)
    )
    sync_resume_evidence(db, user=user, resume=resume)
    return serialize_resume_detail(resume)


@router.post("/resumes/{resume_id}/activate", response_model=ResumeDetailResponse)
def select_active_resume(
    resume_id: uuid.UUID,
    request: Request,
    payload: ResumeActivateRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeDetailResponse:
    req = payload or ResumeActivateRequest()
    resume = activate_resume(
        db,
        user=user,
        resume_id=resume_id,
        approved=req.approved,
        correlation_id=_correlation_id(request),
    )
    return serialize_resume_detail(resume)


@router.put("/resumes/{resume_id}/replace", response_model=ResumeDetailResponse)
async def replace_resume(
    resume_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeDetailResponse:
    raw_bytes = await file.read()
    resume = replace_resume_file(
        db,
        user=user,
        resume_id=resume_id,
        filename=file.filename,
        content_type=file.content_type,
        raw_bytes=raw_bytes,
        correlation_id=_correlation_id(request),
    )
    sync_resume_evidence(db, user=user, resume=resume)
    return serialize_resume_detail(resume)


@router.delete("/resumes/{resume_id}", response_model=MessageResponse)
def remove_resume(
    resume_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    delete_resume_evidence(db, user=user, resume_id_str=str(resume_id))
    delete_resume(db, user=user, resume_id=resume_id, correlation_id=_correlation_id(request))
    return MessageResponse(message="Resume and associated extracted evidence deleted.")


# --- Career Evidence Registry ---


@router.get("/evidence", response_model=list[EvidenceItemResponse])
def get_evidence(
    category: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EvidenceItemResponse]:
    items = list_user_evidence(
        db,
        user=user,
        category=category,
        source_type=source_type,
        verification_status=verification_status,
        sync_first=True,
    )
    return [EvidenceItemResponse.model_validate(e) for e in items]


@router.post("/evidence", response_model=EvidenceItemResponse, status_code=status.HTTP_201_CREATED)
def add_user_evidence(
    payload: EvidenceCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceItemResponse:
    item = CareerEvidence(
        user_id=user.id,
        claim_text=payload.claim_text.strip(),
        category=payload.category,
        source_type="user_input",
        source_reference_id=str(user.id),
        source_field_or_page=payload.source_field_or_page,
        verification_status=payload.verification_status,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        action="evidence.create",
        resource_type="career_evidence",
        resource_id=str(item.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"category": item.category, "verification_status": item.verification_status},
        correlation_id=_correlation_id(request),
    )
    db.commit()
    db.refresh(item)
    return EvidenceItemResponse.model_validate(item)
