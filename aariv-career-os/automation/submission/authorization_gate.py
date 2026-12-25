"""Phase 6C — Central Deterministic Submission Authorization Gate.

Pure Python security policy gate. LLMs and agents CANNOT override or bypass this function.
Every one of the 12 mandatory conditions must evaluate True for auto-submission to proceed.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class AutoSubmitGateInput(BaseModel):
    opportunity_authenticity_status: str
    application_url_verified: bool
    eligibility_overall_status: str
    funding_category: str
    funding_excluded: bool = False
    funding_requires_explicit_approval: bool = False
    allowed_funding_categories: list[str] = Field(default_factory=list)
    preparation_status: str
    all_answers_verified: bool
    resume_approved: bool
    resume_extraction_status: str
    no_unresolved_fields: bool
    no_unapproved_legal_declarations: bool
    no_duplicate_submission: bool
    portal_automation_permitted: bool
    policy_automation_enabled: bool
    policy_auto_submit_enabled: bool


class AutoSubmitGateDecision(BaseModel):
    allowed: bool
    failed_conditions: list[str] = Field(default_factory=list)
    passed_conditions_count: int = 0
    total_conditions: int = 13


def can_auto_submit(gate_input: AutoSubmitGateInput) -> AutoSubmitGateDecision:
    """Deterministic submission authorization gate enforcing Blueprint Section 9."""
    checks: list[tuple[str, bool]] = [
        (
            "opportunity_authenticity_verified",
            gate_input.opportunity_authenticity_status == "VERIFIED",
        ),
        ("application_url_verified", gate_input.application_url_verified is True),
        ("eligibility_pass", gate_input.eligibility_overall_status == "PASS"),
        (
            "funding_category_allowed",
            gate_input.funding_category in gate_input.allowed_funding_categories,
        ),
        (
            "funding_not_excluded_or_approval_gated",
            (not gate_input.funding_excluded) and (not gate_input.funding_requires_explicit_approval),
        ),
        (
            "preparation_approved",
            gate_input.preparation_status == "APPROVED_FOR_PREPARATION",
        ),
        ("all_answers_verified", gate_input.all_answers_verified is True),
        (
            "resume_approved_and_extracted",
            gate_input.resume_approved is True
            and gate_input.resume_extraction_status == "EXTRACTED",
        ),
        ("no_unresolved_fields", gate_input.no_unresolved_fields is True),
        ("no_unapproved_legal_declarations", gate_input.no_unapproved_legal_declarations is True),
        ("no_duplicate_submission", gate_input.no_duplicate_submission is True),
        ("portal_automation_permitted", gate_input.portal_automation_permitted is True),
        (
            "policy_automation_and_auto_submit_enabled",
            gate_input.policy_automation_enabled is True
            and gate_input.policy_auto_submit_enabled is True,
        ),
    ]

    failed = [name for name, ok in checks if not ok]
    passed = len(checks) - len(failed)
    return AutoSubmitGateDecision(
        allowed=len(failed) == 0,
        failed_conditions=failed,
        passed_conditions_count=passed,
        total_conditions=len(checks),
    )
