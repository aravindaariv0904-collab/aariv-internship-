"""Deterministic untrusted-email sanitizer, classifier, reference extractor, and draft-only generator.

Treats every email subject and body as untrusted external content.
Outbound sending is strictly disabled; drafts are generated solely for user review & manual copy.
"""

from __future__ import annotations

import re
import sys
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

from app.models.profile import CareerProfile
from app.models.user import User

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from agents.common.sanitization import sanitize_untrusted_text

CONFIRMATION_REF_RE = re.compile(
    r"\b((?:REF|APP|REQ|CONF)[-_][A-Z0-9]{4,}(?:[-_][A-Z0-9]{2,})?)\b"
)

CLASSIFICATION_RULES: list[tuple[str, Decimal, bool, tuple[str, ...]]] = [
    (
        "OFFER_SELECTION",
        Decimal("0.95"),
        True,
        (
            "pleased to offer",
            "internship offer",
            "congratulations! you have been selected",
            "we are excited to offer you",
            "offer letter",
        ),
    ),
    (
        "INTERVIEW_INVITATION",
        Decimal("0.92"),
        True,
        (
            "interview invitation",
            "invite you to interview",
            "schedule an interview",
            "technical interview",
            "interview round",
            "availability for an interview",
            "calendly.com",
        ),
    ),
    (
        "ASSESSMENT_INVITE",
        Decimal("0.90"),
        True,
        (
            "coding assessment",
            "online assessment",
            "technical assessment",
            "hackerrank",
            "codility",
            "codesignal",
            "take-home assignment",
        ),
    ),
    (
        "REJECTION",
        Decimal("0.92"),
        False,
        (
            "not moving forward",
            "decided not to proceed",
            "regret to inform",
            "other candidates whose qualifications",
            "will not be advancing",
            "position has been filled",
        ),
    ),
    (
        "APPLICATION_CONFIRMATION",
        Decimal("0.90"),
        False,
        (
            "thank you for applying",
            "application received",
            "we have received your application",
            "application confirmation",
            "confirmation reference",
            "successfully submitted your application",
        ),
    ),
    (
        "RECRUITER_FOLLOWUP",
        Decimal("0.82"),
        True,
        (
            "following up on your application",
            "additional information",
            "university recruiting",
            "talent acquisition",
            "hiring manager",
            "recruiter",
        ),
    ),
    (
        "INTERNSHIP_ALERT",
        Decimal("0.78"),
        False,
        (
            "new internship",
            "internship alert",
            "internships matching your profile",
            "summer 2027 intern",
            "software engineering intern opening",
        ),
    ),
]


class ClassifiedEmail(BaseModel):
    sanitized_subject: str
    sanitized_summary: str
    classification: str
    confidence: Decimal
    requires_user_action: bool
    confirmation_reference: str | None = None
    prompt_injection_flags: list[str] = Field(default_factory=list)


def classify_untrusted_email(*, sender: str, subject: str, body: str) -> ClassifiedEmail:
    """Sanitize untrusted email content, quarantine prompt injections, and classify deterministically."""
    clean_subject, subj_flags = sanitize_untrusted_text(subject, max_length=500)
    clean_body, body_flags = sanitize_untrusted_text(body, max_length=6000)
    all_flags = list(dict.fromkeys(subj_flags + body_flags))

    combined = f"{clean_subject} {clean_body}".lower()
    ref_match = CONFIRMATION_REF_RE.search(f"{clean_subject} {clean_body}")
    extracted_ref = ref_match.group(1) if ref_match else None

    chosen_class = "UNRELATED"
    confidence = Decimal("0.50")
    requires_action = False

    for label, conf, needs_action, phrases in CLASSIFICATION_RULES:
        if any(p in combined for p in phrases):
            chosen_class = label
            confidence = conf
            requires_action = needs_action
            break

    # If a valid REF- confirmation code is present and still classified UNRELATED, upgrade to confirmation
    if chosen_class == "UNRELATED" and extracted_ref and "application" in combined:
        chosen_class = "APPLICATION_CONFIRMATION"
        confidence = Decimal("0.85")
        requires_action = False

    summary = clean_body[:900].rstrip() + ("..." if len(clean_body) > 900 else "")
    return ClassifiedEmail(
        sanitized_subject=clean_subject,
        sanitized_summary=summary,
        classification=chosen_class,
        confidence=confidence,
        requires_user_action=requires_action,
        confirmation_reference=extracted_ref,
        prompt_injection_flags=all_flags,
    )


def generate_review_only_draft(
    *,
    classified: ClassifiedEmail,
    employer_name: str | None,
    user: User,
    profile: CareerProfile | None,
) -> str | None:
    """Generate a truthful, polite draft for human review ONLY (never auto-sent)."""
    if classified.classification not in {
        "INTERVIEW_INVITATION",
        "ASSESSMENT_INVITE",
        "RECRUITER_FOLLOWUP",
        "OFFER_SELECTION",
    }:
        return None

    org = employer_name or "your team"
    avail = (
        f" My current availability window is {profile.availability_window}."
        if profile and profile.availability_window
        else " Please let me know your preferred time slots and I will confirm promptly."
    )

    if classified.classification == "INTERVIEW_INVITATION":
        return (
            f"Hello {org} Recruiting Team,\n\n"
            f"Thank you for inviting me to interview. I am very interested in moving forward "
            f"and look forward to speaking with the team.{avail}\n\n"
            f"Best regards,\n{user.full_name}"
        )

    if classified.classification == "ASSESSMENT_INVITE":
        return (
            f"Hello {org} Recruiting Team,\n\n"
            f"Thank you for sharing the technical assessment details. I have received the invitation "
            f"and plan to complete it before the stated deadline.\n\n"
            f"Best regards,\n{user.full_name}"
        )

    if classified.classification == "OFFER_SELECTION":
        return (
            f"Hello {org} Recruiting Team,\n\n"
            f"Thank you very much for the internship offer and for the opportunity to learn more about {org}. "
            f"I will carefully review all terms and follow up with my formal response shortly.\n\n"
            f"Best regards,\n{user.full_name}"
        )

    return (
        f"Hello {org} Recruiting Team,\n\n"
        f"Thank you for following up on my application. I am happy to provide any additional "
        f"verified details needed for review.\n\n"
        f"Best regards,\n{user.full_name}"
    )
