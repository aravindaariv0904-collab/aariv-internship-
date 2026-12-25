"""Pydantic v2 schemas for Opportunity Sources, Opportunities, and Requirements."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

WorkMode = Literal["remote", "hybrid", "onsite"]
InternshipType = Literal["private", "government", "aicte", "public_sector", "research", "startup"]
AuthenticityStatus = Literal["VERIFIED", "UNVERIFIED", "SUSPICIOUS", "REJECTED"]


class OpportunitySourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    source_type: Literal["company_portal", "ats", "government", "aicte", "university", "curated"] = (
        "company_portal"
    )
    base_url: str = Field(min_length=8, max_length=500)
    trust_tier: Literal["official", "authorized_ats", "government", "unverified"] = "official"
    automation_permitted: bool = False


class OpportunitySourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_type: str
    base_url: str
    trust_tier: str
    automation_permitted: bool
    active: bool
    last_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OpportunityRequirementInput(BaseModel):
    requirement_type: str = Field(min_length=1, max_length=64)
    requirement_text: str = Field(min_length=1, max_length=1000)
    required_value: str | None = Field(default=None, max_length=255)


class OpportunityRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    requirement_type: str
    requirement_text: str
    required_value: str | None
    verification_status: str
    evidence: str | None


class OpportunityCreate(BaseModel):
    source_id: uuid.UUID | None = None
    employer_name: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=10, max_length=15000)
    official_url: str = Field(min_length=8, max_length=1000)
    application_url: str = Field(min_length=8, max_length=1000)
    location: str = Field(default="Remote", min_length=1, max_length=200)
    country: str | None = Field(default="India", max_length=100)
    work_mode: WorkMode = "remote"
    internship_type: InternshipType = "private"
    stipend_amount: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    stipend_currency: str | None = Field(default="INR", max_length=16)
    deadline: datetime | None = None
    source_type: str = Field(default="official_portal", max_length=64)
    is_sample: bool = False
    raw_metadata: dict = Field(default_factory=dict)
    requirements: list[OpportunityRequirementInput] = Field(default_factory=list)


class OpportunityVerifyRequest(BaseModel):
    manual_override_status: AuthenticityStatus | None = None
    notes: str | None = Field(default=None, max_length=1000)


class OpportunitySummaryAssessment(BaseModel):
    eligibility_status: str | None = None
    eligibility_score: Decimal | None = None
    funding_status: str | None = None
    priority_rank: int | None = None
    net_benefit: Decimal | None = None
    funding_currency: str | None = None


class OpportunityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID | None
    employer_name: str
    title: str
    description: str
    official_url: str
    application_url: str
    application_url_verified: bool
    location: str
    country: str | None
    work_mode: str
    internship_type: str
    stipend_amount: Decimal | None
    stipend_currency: str | None
    deadline: datetime | None
    source_type: str
    authenticity_status: str
    authenticity_notes: str | None
    is_sample: bool
    dedupe_fingerprint: str
    raw_metadata: dict
    discovered_at: datetime
    last_verified_at: datetime | None
    requirements: list[OpportunityRequirementResponse] = Field(default_factory=list)
    latest_assessment: OpportunitySummaryAssessment | None = None


class OpportunityIngestResponse(BaseModel):
    opportunity: OpportunityResponse
    duplicate_merged: bool
    message: str


class OpportunityListResponse(BaseModel):
    total: int
    items: list[OpportunityResponse]
