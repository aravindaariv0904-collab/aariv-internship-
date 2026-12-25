"""Pydantic v2 schemas for deterministic Eligibility and Funding assessments."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RequirementState = Literal["PASS", "FAIL", "UNKNOWN"]
FundingStatus = Literal[
    "PAID_REMOTE",
    "FULLY_FUNDED",
    "PAID_GOVERNMENT",
    "PAID_ONSITE",
    "PARTIALLY_FUNDED",
    "UNFUNDED_TRAVEL_REQUIRED",
    "UNPAID_EXCLUDED",
    "FUNDING_UNKNOWN",
]
FundingPolicyAction = Literal[
    "AUTO_SUBMIT_ELIGIBLE",
    "AUTO_SUBMIT_IF_LOGISTICS_OK",
    "REQUEST_APPROVAL",
    "MANUAL_APPROVAL_ONLY",
    "REJECT",
]


class CriterionEvaluation(BaseModel):
    criterion: str
    status: RequirementState
    material: bool = True
    required: str | None = None
    observed: str | None = None
    evidence: str


class EligibilityEvaluationRequest(BaseModel):
    require_confirmed_cgpa: bool = False


class EligibilityAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    opportunity_id: uuid.UUID
    user_id: uuid.UUID
    profile_version: int
    overall_status: RequirementState
    score: Decimal
    criteria: list[CriterionEvaluation]
    missing_information: list[str]
    blocking_reasons: list[str]
    assessed_at: datetime


class FundingCalculationInput(BaseModel):
    currency: str = Field(default="INR", min_length=3, max_length=16)
    work_mode: Literal["remote", "hybrid", "onsite"] = "remote"
    country: str = Field(default="India", max_length=100)
    internship_type: Literal["private", "government", "aicte", "public_sector", "research", "startup"] = (
        "private"
    )
    stipend_is_confirmed: bool = True
    confirmed_stipend: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    confirmed_travel_support: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    confirmed_accommodation_support: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    other_confirmed_support: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    flight_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    visa_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    insurance_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    accommodation_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    food_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    local_transport_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    other_mandatory_cost: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    travel_coverage_confirmed: bool = False
    accommodation_coverage_confirmed: bool = False
    location_matches_preference: bool = True
    funding_source_note: str | None = Field(default=None, max_length=300)
    unverified_assumptions: list[str] = Field(default_factory=list)


class FundingCalculationResult(BaseModel):
    currency: str
    total_confirmed_support: Decimal
    unavoidable_expenses: Decimal
    net_financial_benefit: Decimal
    funding_status: FundingStatus
    priority_rank: int | None
    policy_action: FundingPolicyAction
    requires_explicit_approval: bool
    excluded: bool
    assumptions: list[str]
    reasoning: str


class FundingAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    opportunity_id: uuid.UUID
    currency: str
    stipend_total: Decimal
    travel_support: Decimal
    accommodation_support: Decimal
    other_support: Decimal
    visa_cost: Decimal
    insurance_cost: Decimal
    travel_cost: Decimal
    living_cost: Decimal
    other_cost: Decimal
    net_benefit: Decimal
    funding_status: str
    priority_rank: int | None
    policy_action: FundingPolicyAction
    requires_explicit_approval: bool
    excluded: bool
    assumptions: list[str]
    reasoning: str
    assessed_at: datetime
