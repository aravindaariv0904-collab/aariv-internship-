"""Phase 7 — Authenticated Read-Only Gmail Integration & Recruiter Inbox API Router."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.gmail import (
    GmailConnectionStatusResponse,
    GmailOAuthCallbackRequest,
    GmailOAuthStartResponse,
    InboxSyncResponse,
    RawEmailInput,
    RecruiterDraftUpdateRequest,
    RecruiterMessageResponse,
)
from app.services.gmail_service import (
    complete_gmail_oauth_callback,
    disconnect_gmail,
    get_gmail_status,
    ingest_classified_emails,
    list_recruiter_messages,
    seed_sample_recruiter_emails,
    start_gmail_oauth,
    sync_live_gmail_messages,
    update_recruiter_draft,
)

router = APIRouter(tags=["gmail_and_inbox"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


# --- Read-Only Gmail OAuth Management ---


@router.get("/integrations/gmail/status", response_model=GmailConnectionStatusResponse)
def gmail_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailConnectionStatusResponse:
    return get_gmail_status(db, user=user)


@router.post("/integrations/gmail/oauth/start", response_model=GmailOAuthStartResponse)
def gmail_oauth_start(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailOAuthStartResponse:
    return start_gmail_oauth(db, user=user, correlation_id=_correlation_id(request))


@router.post("/integrations/gmail/callback", response_model=GmailConnectionStatusResponse)
def gmail_oauth_callback(
    payload: GmailOAuthCallbackRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailConnectionStatusResponse:
    return complete_gmail_oauth_callback(
        db,
        user=user,
        code=payload.code,
        state=payload.state,
        correlation_id=_correlation_id(request),
    )


@router.post("/integrations/gmail/disconnect", response_model=GmailConnectionStatusResponse)
def gmail_disconnect(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailConnectionStatusResponse:
    return disconnect_gmail(db, user=user, correlation_id=_correlation_id(request))


@router.post("/integrations/gmail/sync", response_model=InboxSyncResponse)
def gmail_sync(
    request: Request,
    max_results: int = Query(default=10, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InboxSyncResponse:
    msgs, linked, pi_warnings = sync_live_gmail_messages(
        db, user=user, correlation_id=_correlation_id(request), max_results=max_results
    )
    return InboxSyncResponse(
        synced_count=len(msgs),
        linked_applications_count=linked,
        prompt_injection_warnings=pi_warnings,
        messages=[RecruiterMessageResponse.model_validate(m) for m in msgs],
        note="Synced via read-only Gmail API. Outbound email sending remains disabled.",
    )


# --- Recruiter Inbox (Draft-Only Mode) ---


@router.get("/inbox/messages", response_model=list[RecruiterMessageResponse])
def get_inbox_messages(
    classification: str | None = Query(default=None),
    action_required_only: bool = Query(default=False),
    include_samples: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecruiterMessageResponse]:
    return list_recruiter_messages(
        db,
        user=user,
        classification=classification,
        action_required_only=action_required_only,
        include_samples=include_samples,
    )


@router.post("/inbox/seed-samples", response_model=InboxSyncResponse)
def load_sample_recruiter_emails(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InboxSyncResponse:
    msgs, linked, pi_warnings = seed_sample_recruiter_emails(
        db, user=user, correlation_id=_correlation_id(request)
    )
    return InboxSyncResponse(
        synced_count=len(msgs),
        linked_applications_count=linked,
        prompt_injection_warnings=pi_warnings,
        messages=[RecruiterMessageResponse.model_validate(m) for m in msgs],
        note="Loaded clearly labeled SAMPLE recruiter messages (is_sample=True) for offline verification.",
    )


@router.post("/inbox/ingest", response_model=InboxSyncResponse)
def ingest_raw_emails(
    payload: list[RawEmailInput],
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InboxSyncResponse:
    msgs, linked, pi_warnings = ingest_classified_emails(
        db, user=user, raw_emails=payload, correlation_id=_correlation_id(request)
    )
    return InboxSyncResponse(
        synced_count=len(msgs),
        linked_applications_count=linked,
        prompt_injection_warnings=pi_warnings,
        messages=[RecruiterMessageResponse.model_validate(m) for m in msgs],
        note="Classified and linked emails in read-only mode.",
    )


@router.put("/inbox/messages/{message_id}/draft", response_model=RecruiterMessageResponse)
def edit_recruiter_draft(
    message_id: uuid.UUID,
    payload: RecruiterDraftUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecruiterMessageResponse:
    return update_recruiter_draft(
        db,
        user=user,
        message_id=message_id,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.post("/inbox/messages/{message_id}/send")
def block_outbound_email_send(
    message_id: uuid.UUID,
    _: User = Depends(get_current_user),
) -> None:
    """Hard safety block: outbound recruiter email sending is strictly disabled in Phase 7."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            f"Outbound email sending is disabled in Phase 7 (strict read-only Gmail mode). "
            f"Copy your reviewed draft for message {message_id} and send manually if desired."
        ),
    )
