"""Typed Pydantic v2 input/output contracts for all Phase 4 LangGraph agents."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(UTC)


AgentStage = Literal["discovery", "verification", "eligibility", "funding", "audit"]
DiscoveryMode = Literal["fixture_safe", "registered_sources"]
JobRunStatus = Literal[
    "SCHEDULED",
    "RUNNING",
    "RETRYING",
    "COMPLETED",
    "FAILED",
    "PAUSED",
    "PARTIAL_RECOVERY",
]


class ExtractedRequirementProvenance(BaseModel):
    requirement_type: str
    requirement_text: str
    required_value: str | None = None
    source_url: str
    source_snippet: str
    extracted_by: str = "deterministic_jd_parser"


class DiscoveredCandidate(BaseModel):
    source_id: uuid.UUID | None = None
    employer_name: str
    title: str
    description: str
    official_url: str
    application_url: str
    location: str = "Remote"
    country: str | None = "India"
    work_mode: Literal["remote", "hybrid", "onsite"] = "remote"
    internship_type: Literal[
        "private", "government", "aicte", "public_sector", "research", "startup"
    ] = "private"
    stipend_amount: Decimal | None = None
    stipend_currency: str | None = None
    deadline: datetime | None = None
    source_type: str = "official_portal"
    is_sample: bool = False
    raw_metadata: dict = Field(default_factory=dict)
    extracted_requirements: list[ExtractedRequirementProvenance] = Field(default_factory=list)
    prompt_injection_flags: list[str] = Field(default_factory=list)


class DiscoveryInput(BaseModel):
    mode: DiscoveryMode = "fixture_safe"
    max_items: int = Field(default=10, ge=1, le=50)
    timeout_seconds: float = Field(default=10.0, ge=0.1, le=60.0)


class DiscoveryOutput(BaseModel):
    candidates: list[DiscoveredCandidate] = Field(default_factory=list)
    sources_checked: int = 0
    prompt_injection_warnings: int = 0
    notes: list[str] = Field(default_factory=list)


class VerificationInput(BaseModel):
    candidates: list[DiscoveredCandidate] = Field(default_factory=list)


class VerifiedOpportunityItem(BaseModel):
    opportunity_id: uuid.UUID
    employer_name: str
    title: str
    authenticity_status: str
    application_url_verified: bool
    duplicate_merged: bool
    prompt_injection_flags: list[str] = Field(default_factory=list)


class VerificationOutput(BaseModel):
    items: list[VerifiedOpportunityItem] = Field(default_factory=list)
    verified_count: int = 0
    rejected_or_suspicious_count: int = 0
    unverified_count: int = 0
    merged_duplicates_count: int = 0


class EligibilityAgentInput(BaseModel):
    opportunity_ids: list[uuid.UUID] = Field(default_factory=list)
    require_confirmed_cgpa: bool = False


class EligibilityAgentItem(BaseModel):
    opportunity_id: uuid.UUID
    assessment_id: uuid.UUID
    overall_status: Literal["PASS", "FAIL", "UNKNOWN"]
    score: Decimal
    blocking_reasons: list[str] = Field(default_factory=list)


class EligibilityAgentOutput(BaseModel):
    items: list[EligibilityAgentItem] = Field(default_factory=list)
    pass_count: int = 0
    fail_count: int = 0
    unknown_count: int = 0


class FundingAgentInput(BaseModel):
    opportunity_ids: list[uuid.UUID] = Field(default_factory=list)


class FundingAgentItem(BaseModel):
    opportunity_id: uuid.UUID
    assessment_id: uuid.UUID
    funding_status: str
    priority_rank: int | None = None
    net_benefit: Decimal
    currency: str
    policy_action: str
    requires_explicit_approval: bool
    excluded: bool


class FundingAgentOutput(BaseModel):
    items: list[FundingAgentItem] = Field(default_factory=list)
    auto_submit_eligible_count: int = 0
    approval_required_count: int = 0
    excluded_count: int = 0


class AuditRecommendation(BaseModel):
    opportunity_id: uuid.UUID
    authenticity_status: str
    eligibility_status: str
    funding_status: str
    advisory_bucket: Literal[
        "QUALIFIES_FOR_PREPARATION",
        "REQUIRES_USER_APPROVAL",
        "MISSING_INFO_OR_UNVERIFIED",
        "REJECTED_OR_EXCLUDED",
    ]
    submission_triggered: bool = False  # Always False in Phase 4


class AuditAgentInput(BaseModel):
    job_id: uuid.UUID
    verified_items: list[VerifiedOpportunityItem] = Field(default_factory=list)
    eligibility_items: list[EligibilityAgentItem] = Field(default_factory=list)
    funding_items: list[FundingAgentItem] = Field(default_factory=list)


class AuditAgentOutput(BaseModel):
    recommendations: list[AuditRecommendation] = Field(default_factory=list)
    policy_violations_detected: list[str] = Field(default_factory=list)
    auto_submit_disabled_verified: bool = True
    external_outreach_disabled_verified: bool = True


class AgentStepTrace(BaseModel):
    stage: AgentStage
    agent_name: str
    status: Literal["COMPLETED", "FAILED", "SKIPPED_FROM_CHECKPOINT", "PAUSED"]
    attempts: int = 1
    duration_ms: int = 0
    summary: dict = Field(default_factory=dict)
    error_code: str | None = None
    timestamp: datetime = Field(default_factory=utcnow)


class PipelineCheckpoint(BaseModel):
    last_completed_stage: AgentStage | None = None
    discovered_candidates: list[dict] = Field(default_factory=list)
    verified_items: list[dict] = Field(default_factory=list)
    eligibility_items: list[dict] = Field(default_factory=list)
    funding_items: list[dict] = Field(default_factory=list)
    traces: list[AgentStepTrace] = Field(default_factory=list)
    prompt_injection_warnings: int = 0
