"""Authenticated Application Preparation, Question Handling, Drafting & Review API router."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.preparation import (
    ApplicationPreparationResponse,
    ApplicationTrackingUpdateRequest,
    DraftEditRequest,
    ExtractQuestionsRequest,
    PreparationCreateRequest,
    PreparationReviewRequest,
)
from app.services.preparation_service import (
    create_or_get_preparation,
    edit_draft_answer,
    extract_or_add_questions,
    generate_drafts_for_preparation,
    get_owned_preparation,
    list_user_preparations,
    review_and_approve_preparation,
    update_application_tracking,
    validate_preparation_evidence,
)

router = APIRouter(prefix="/preparations", tags=["preparations"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


@router.get("", response_model=list[ApplicationPreparationResponse])
def get_preparations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationPreparationResponse]:
    return list_user_preparations(db, user=user)


@router.post("", response_model=ApplicationPreparationResponse, status_code=status.HTTP_201_CREATED)
def create_preparation(
    payload: PreparationCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return create_or_get_preparation(
        db, user=user, payload=payload, correlation_id=_correlation_id(request)
    )


@router.get("/{application_id}", response_model=ApplicationPreparationResponse)
def read_preparation(
    application_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    from app.services.preparation_service import _serialize_preparation

    app_record = get_owned_preparation(db, user=user, application_id=application_id)
    return _serialize_preparation(db, user=user, app_record=app_record)


@router.post("/{application_id}/questions", response_model=ApplicationPreparationResponse)
def add_or_extract_questions(
    application_id: uuid.UUID,
    payload: ExtractQuestionsRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return extract_or_add_questions(
        db,
        user=user,
        application_id=application_id,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.post("/{application_id}/draft", response_model=ApplicationPreparationResponse)
def draft_answers(
    application_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return generate_drafts_for_preparation(
        db, user=user, application_id=application_id, correlation_id=_correlation_id(request)
    )


@router.put("/{application_id}/answers/{answer_id}", response_model=ApplicationPreparationResponse)
def update_draft_answer(
    application_id: uuid.UUID,
    answer_id: uuid.UUID,
    payload: DraftEditRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return edit_draft_answer(
        db,
        user=user,
        application_id=application_id,
        answer_id=answer_id,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.post("/{application_id}/validate", response_model=ApplicationPreparationResponse)
def validate_preparation(
    application_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return validate_preparation_evidence(
        db, user=user, application_id=application_id, correlation_id=_correlation_id(request)
    )


@router.post("/{application_id}/review", response_model=ApplicationPreparationResponse)
def review_preparation(
    application_id: uuid.UUID,
    payload: PreparationReviewRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return review_and_approve_preparation(
        db,
        user=user,
        application_id=application_id,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.patch("/{application_id}/tracking", response_model=ApplicationPreparationResponse)
def patch_application_tracking(
    application_id: uuid.UUID,
    payload: ApplicationTrackingUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationPreparationResponse:
    return update_application_tracking(
        db,
        user=user,
        application_id=application_id,
        new_status=payload.status,
        note=payload.note,
        confirmation_reference=payload.confirmation_reference,
        correlation_id=_correlation_id(request),
    )
