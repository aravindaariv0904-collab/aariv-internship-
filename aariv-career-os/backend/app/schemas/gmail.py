"""Pydantic v2 schemas for Phase 7: Read-Only Gmail OAuth & Recruiter Inbox."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EmailClassification = Literal[
    "APPLICATION_CONFIRMATION",
    "INTERVIEW_INVITATION",
    "ASSESSMENT_INVITE",
    "OFFER_SELECTION",
    "REJECTION",
    "RECRUITER_FOLLOWUP",
    "INTERNSHIP_ALERT",
    "UNRELATED",
]

ResponseStatus = Literal["UNREAD", "REVIEWED", "DRAFT_READY", "COPIED_FOR_MANUAL_SEND", "ARCHIVED"]


class GmailConnectionStatusResponse(BaseModel):
    provider: Literal["gmail"] = "gmail"
    oauth_configured: bool
    connection_status: Literal["NOT_CONNECTED", "PENDING_OAUTH", "CONNECTED", "TOKEN_EXPIRED", "REVOKED"]
    account_email: str | None = None
    granted_scopes: list[str] = Field(default_factory=list)
    read_only_enforced: Literal[True] = True
    outbound_sending_enabled: Literal[False] = False
    last_synced_at: datetime | None = None
    expires_at: datetime | None = None
    last_error: str | None = None


class GmailOAuthStartResponse(BaseModel):
    authorization_url: str
    state_issued: bool = True
    scope: str
    read_only_enforced: Literal[True] = True


class GmailOAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=4, max_length=2000)
    state: str = Field(min_length=8, max_length=512)


class RawEmailInput(BaseModel):
    provider_message_id: str = Field(min_length=1, max_length=255)
    sender: str = Field(min_length=3, max_length=320)
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=20000)
    received_at: datetime | None = None
    is_sample: bool = False


class RecruiterMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID | None
    provider_message_id: str
    sender: str
    subject: str
    message_summary: str
    classification: str
    classification_confidence: Decimal
    matched_employer: str | None
    confirmation_reference_extracted: str | None
    requires_user_action: bool
    prompt_injection_flags: list[str]
    suggested_draft: str | None
    draft_approved_for_copy: bool
    is_sample: bool
    received_at: datetime
    response_status: str
    outbound_sending_enabled: Literal[False] = False
    updated_at: datetime


class RecruiterDraftUpdateRequest(BaseModel):
    suggested_draft: str = Field(max_length=10000)
    response_status: ResponseStatus = "DRAFT_READY"
    draft_approved_for_copy: bool = False


class InboxSyncResponse(BaseModel):
    synced_count: int
    linked_applications_count: int
    prompt_injection_warnings: int
    messages: list[RecruiterMessageResponse]
    note: str
