"""Phase 6B — Modular Portal Adapter base interface and typed result schemas."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field

from app.models.profile import Resume

SubmissionOutcome = Literal[
    "SUBMITTED_VERIFIED",
    "HANDOFF_CAPTCHA",
    "HANDOFF_MFA",
    "HANDOFF_LEGAL_DECLARATION",
    "HANDOFF_UNKNOWN_QUESTION",
    "HANDOFF_AUTOMATION_PROHIBITED",
    "DUPLICATE_DETECTED",
    "SUBMISSION_FAILED",
    "SESSION_INTERRUPTED",
    "POLICY_DENIED",
    "REAL_PORTAL_DISABLED",
]


class PortalApplicationPayload(BaseModel):
    portal_url: str
    full_name: str
    email: str
    github_url: str | None = None
    approved_answers: dict[str, str] = Field(default_factory=dict)
    expected_resume_sha256: str


class SubmissionAttemptResult(BaseModel):
    outcome: SubmissionOutcome
    verified_submitted: bool = False
    confirmation_reference: str | None = None
    portal_status: str | None = None
    resume_hash_verified: bool = False
    mapped_fields: dict[str, str] = Field(default_factory=dict)
    unknown_fields: list[str] = Field(default_factory=list)
    verification_signals: list[str] = Field(default_factory=list)
    reason: str


class BasePortalAdapter(ABC):
    adapter_name: str = "base"

    @abstractmethod
    def supports_url(self, url: str) -> bool:
        """Return True if this adapter handles the given portal URL."""

    @abstractmethod
    def execute_submission(
        self,
        *,
        payload: PortalApplicationPayload,
        resume: Resume,
        on_step: Callable[[str, dict], None] | None = None,
    ) -> SubmissionAttemptResult:
        """Run controlled browser workflow and return typed outcome."""
