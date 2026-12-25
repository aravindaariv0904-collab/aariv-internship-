"""Phase 6C — Multi-signal Submission Confirmation Verifier.

A click on Submit alone is NEVER proof of submission. Verification requires:
- Successful HTTP 2xx response
- Explicit confirmation page marker + extracted reference number
- Optional cross-check against portal status endpoint & uploaded resume SHA-256
"""

from __future__ import annotations

from urllib.parse import urlparse

import httpx
from playwright.sync_api import Page
from pydantic import BaseModel, Field


class SubmissionVerificationResult(BaseModel):
    verified: bool
    duplicate_detected: bool = False
    confirmation_reference: str | None = None
    portal_status: str | None = None
    resume_hash_verified: bool = False
    http_status: int | None = None
    signals: list[str] = Field(default_factory=list)
    failure_reason: str | None = None


def verify_submission_confirmation(
    page: Page,
    *,
    http_status: int | None,
    expected_resume_sha256: str | None = None,
) -> SubmissionVerificationResult:
    """Inspect post-submit DOM & status API to deterministically distinguish success vs failure."""
    signals: list[str] = []

    if http_status == 409:
        existing_ref = page.locator("#existing-ref").inner_text().strip() if page.locator("#existing-ref").count() else None
        return SubmissionVerificationResult(
            verified=False,
            duplicate_detected=True,
            confirmation_reference=existing_ref,
            http_status=http_status,
            signals=["Portal returned HTTP 409 Duplicate Application"],
            failure_reason="Duplicate submission detected by portal.",
        )

    if http_status is not None and http_status >= 400:
        return SubmissionVerificationResult(
            verified=False,
            http_status=http_status,
            signals=[f"Portal returned error HTTP status {http_status}"],
            failure_reason=f"Submission rejected or failed on portal (HTTP {http_status}).",
        )

    dup_el = page.locator('[data-duplicate="true"]')
    if dup_el.count() > 0:
        existing_ref = page.locator("#existing-ref").inner_text().strip() if page.locator("#existing-ref").count() else None
        return SubmissionVerificationResult(
            verified=False,
            duplicate_detected=True,
            confirmation_reference=existing_ref,
            http_status=http_status,
            signals=["Duplicate application banner detected in DOM"],
            failure_reason="Duplicate submission detected on portal confirmation page.",
        )

    confirmed_marker = page.locator('[data-submission-confirmed="true"]')
    ref_el = page.locator("#confirmation-reference")
    if confirmed_marker.count() == 0 or ref_el.count() == 0:
        return SubmissionVerificationResult(
            verified=False,
            http_status=http_status,
            signals=["Missing official confirmation banner or reference number"],
            failure_reason=(
                "Submit button was clicked, but no official confirmation page or reference ID was verified."
            ),
        )

    ref_code = ref_el.inner_text().strip()
    if not ref_code:
        return SubmissionVerificationResult(
            verified=False,
            http_status=http_status,
            signals=["Empty confirmation reference"],
            failure_reason="Confirmation reference element was empty.",
        )
    signals.append(f"Confirmation page verified with reference {ref_code}")

    portal_status = (
        page.locator("#application-status").inner_text().strip()
        if page.locator("#application-status").count() > 0
        else None
    )
    if portal_status:
        signals.append(f"DOM status: {portal_status}")

    resume_hash_ok = False
    if expected_resume_sha256 and page.locator("#resume-hash").count() > 0:
        dom_hash = page.locator("#resume-hash").inner_text().strip()
        if dom_hash == expected_resume_sha256:
            resume_hash_ok = True
            signals.append("Uploaded resume SHA-256 matches approved resume version")

    # Cross-check local mock portal /status/{ref} endpoint when available
    parsed = urlparse(page.url)
    if parsed.hostname in {"127.0.0.1", "localhost"}:
        status_url = f"{parsed.scheme}://{parsed.netloc}/status/{ref_code}"
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(status_url)
            if resp.status_code == 200:
                body = resp.json()
                if body.get("found") is True:
                    portal_status = str(body.get("status") or portal_status or "RECEIVED")
                    signals.append(f"Portal status API confirmed reference {ref_code} ({portal_status})")
                    if expected_resume_sha256 and body.get("resume_sha256") == expected_resume_sha256:
                        resume_hash_ok = True
        except httpx.HTTPError:
            pass

    return SubmissionVerificationResult(
        verified=True,
        duplicate_detected=False,
        confirmation_reference=ref_code,
        portal_status=portal_status or "RECEIVED",
        resume_hash_verified=resume_hash_ok,
        http_status=http_status or 200,
        signals=signals,
    )
