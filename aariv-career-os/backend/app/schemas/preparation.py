"""Pydantic v2 schemas for Phase 5: Resume Library, Evidence Registry, and Application Preparation."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ExtractionStatus = Literal[
    "PENDING",
    "EXTRACTED",
    "INCOMPLETE_SCANNED",
    "FAILED_CORRUPTED",
    "FAILED_ENCRYPTED",
    "FAILED_UNSUPPORTED",
]
ExtractionQuality = Literal["HIGH", "MEDIUM", "LOW", "EMPTY_SCANNED"]

EvidenceCategory = Literal[
    "education",
    "skill",
    "project",
    "certification",
    "experience",
    "achievement",
    "other",
]
EvidenceSourceType = Literal["profile", "resume", "user_input"]
EvidenceVerificationStatus = Literal[
    "USER_CONFIRMED",
    "RESUME_EXTRACTED",
    "UNVERIFIED",
    "MISSING",
]

QuestionType = Literal[
    "short_text",
    "long_text",
    "yes_no",
    "single_choice",
    "multiple_choice",
    "numeric",
    "date",
    "work_authorization",
    "availability",
    "education_experience",
    "legal_declaration",
    "demographic",
    "custom",
]

DraftStatus = Literal[
    "DRAFT_READY",
    "USER_INPUT_REQUIRED",
    "INSUFFICIENT_EVIDENCE",
    "NEEDS_REVIEW",
    "BLOCKED",
]

UserReviewStatus = Literal["PENDING", "EDITED", "APPROVED", "REJECTED"]

PreparationStatus = Literal[
    "NOT_STARTED",
    "RESUME_SELECTED",
    "QUESTIONS_EXTRACTED",
    "DRAFTING",
    "NEEDS_USER_INPUT",
    "NEEDS_REVIEW",
    "READY_FOR_APPROVAL",
    "APPROVED_FOR_PREPARATION",
    "BLOCKED",
]


# --- Resume Library Schemas (NEVER exposes internal file_path) ---


class ExtractedPageSummary(BaseModel):
    page_number: int
    char_count: int
    text_preview: str


class ResumeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    original_filename: str
    file_hash: str
    file_size_bytes: int
    mime_type: str
    version: int
    is_active: bool
    approved: bool
    page_count: int | None
    extraction_status: str
    extraction_quality: str | None
    extraction_error: str | None
    pdf_metadata_json: dict
    created_at: datetime
    updated_at: datetime


class ResumeDetailResponse(ResumeResponse):
    pages: list[ExtractedPageSummary] = Field(default_factory=list)
    ocr_available: bool = False
    ocr_note: str = (
        "OCR is a separately configurable future capability and is not enabled by default."
    )


class ResumeUploadResponse(BaseModel):
    resume: ResumeDetailResponse
    duplicate_detected: bool
    message: str


class ResumeActivateRequest(BaseModel):
    approved: bool | None = None


# --- Career Evidence Registry Schemas ---


class EvidenceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_text: str
    category: str
    source_type: str
    source_reference_id: str | None
    source_field_or_page: str | None
    verification_status: str
    created_at: datetime
    updated_at: datetime


class EvidenceCreateRequest(BaseModel):
    claim_text: str = Field(min_length=3, max_length=2000)
    category: EvidenceCategory = "other"
    verification_status: Literal["USER_CONFIRMED", "UNVERIFIED"] = "USER_CONFIRMED"
    source_field_or_page: str | None = Field(default="manual_user_entry", max_length=160)


# --- Resume-to-Opportunity Match ---


class ResumeOpportunityMatchResponse(BaseModel):
    opportunity_id: uuid.UUID
    resume_id: uuid.UUID | None
    eligibility_authority_status: Literal["PASS", "FAIL", "UNKNOWN"]
    supported_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    relevant_projects: list[str] = Field(default_factory=list)
    relevant_certifications: list[str] = Field(default_factory=list)
    experience_gaps: list[str] = Field(default_factory=list)
    education_compatibility: str
    resume_extraction_limitations: list[str] = Field(default_factory=list)
    advisory_note: str = (
        "Evidence matching is advisory only. Keyword similarity is not proof of eligibility; "
        "the Phase 3 deterministic eligibility engine remains the authority."
    )


# --- Application Preparation & Questions ---


class QuestionConstraints(BaseModel):
    max_words: int | None = Field(default=None, ge=1, le=2000)
    max_chars: int | None = Field(default=None, ge=1, le=20000)
    options: list[str] = Field(default_factory=list)
    requires_personal_confirmation: bool = False


class ApplicationQuestionInput(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    question_type: QuestionType = "short_text"
    is_required: bool = True
    constraints: QuestionConstraints = Field(default_factory=QuestionConstraints)


class PreparationCreateRequest(BaseModel):
    opportunity_id: uuid.UUID
    resume_id: uuid.UUID | None = None
    questions: list[ApplicationQuestionInput] = Field(default_factory=list)


class ExtractQuestionsRequest(BaseModel):
    questions: list[ApplicationQuestionInput] = Field(default_factory=list)
    include_standard_opportunity_questions: bool = True


class DraftEditRequest(BaseModel):
    answer: str = Field(max_length=20000)
    supporting_evidence_ids: list[uuid.UUID] | None = None
    mark_reviewed: bool = True


class PreparationReviewRequest(BaseModel):
    approve_for_preparation: bool = False
    review_notes: str | None = Field(default=None, max_length=1000)


class ApplicationAnswerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    question_type: str
    is_required: bool
    constraints_json: dict
    answer: str
    answer_source: str
    supporting_evidence_ids: list[str]
    draft_status: str
    user_review_status: str
    missing_information: list[str]
    validation_errors: list[str]
    verification_status: str
    approved_at: datetime | None
    updated_at: datetime


class ApplicationEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    event_details: dict
    created_at: datetime


class ApplicationTrackingUpdateRequest(BaseModel):
    status: Literal[
        "DISCOVERED",
        "VERIFIED",
        "ELIGIBLE",
        "PREPARED",
        "SUBMITTED",
        "ASSESSMENT",
        "INTERVIEW",
        "OFFER",
        "REJECTED",
    ]
    note: str | None = Field(default=None, max_length=1000)
    confirmation_reference: str | None = Field(default=None, max_length=128)


class ApplicationPreparationResponse(BaseModel):
    id: uuid.UUID
    opportunity_id: uuid.UUID
    opportunity_title: str
    employer_name: str
    resume_id: uuid.UUID | None
    resume: ResumeResponse | None
    status: str
    preparation_status: str
    approved_for_preparation_at: datetime | None
    submitted_at: datetime | None = None
    confirmation_reference: str | None = None
    confirmation_evidence: dict = Field(default_factory=dict)
    submission_enabled: Literal[False] = False
    review_checklist: dict
    answers: list[ApplicationAnswerResponse]
    supporting_evidence: list[EvidenceItemResponse]
    match_summary: ResumeOpportunityMatchResponse | None
    events: list[ApplicationEventResponse]
    created_at: datetime
    last_updated_at: datetime
