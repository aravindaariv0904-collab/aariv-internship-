"""Phase 6B — Concrete Playwright Adapter for Local Mock Employer Portals (127.0.0.1 only)."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlparse

from app.models.profile import Resume
from automation.browser.browser_manager import (
    ALLOWED_MOCK_HOSTS,
    assert_local_mock_url,
    open_isolated_browser_page,
)
from automation.browser.form_detector import DetectedField, inspect_portal_form
from automation.browser.submission_verifier import verify_submission_confirmation
from automation.browser.upload_manager import upload_resume_to_input
from automation.portal_adapters.base_adapter import (
    BasePortalAdapter,
    PortalApplicationPayload,
    SubmissionAttemptResult,
)


def _match_field_value(field: DetectedField, payload: PortalApplicationPayload) -> str | None:
    """Deterministically map a detected DOM form field strictly to verified profile/approved answers."""
    key_haystack = f"{field.name} {field.label}".lower()

    if "full_name" in field.name.lower() or "full name" in field.label.lower():
        return payload.full_name
    if field.input_type == "email" or "email" in key_haystack:
        return payload.email
    if "github" in key_haystack:
        return payload.github_url or ""

    # Match against explicitly approved Phase 5 answers by semantic topic or exact question match
    for q_text, ans_text in payload.approved_answers.items():
        q_low = q_text.lower()
        if (
            ("education" in key_haystack or "degree" in key_haystack or "university" in key_haystack)
            and any(k in q_low for k in ("degree", "education", "university", "graduation"))
        ):
            return ans_text
        if (
            ("availability" in key_haystack or "available" in key_haystack)
            and any(k in q_low for k in ("availab", "start", "duration"))
        ):
            return ans_text
        if field.label.lower().strip() in q_low or q_low in field.label.lower().strip():
            return ans_text

    return None


class MockPortalAdapter(BasePortalAdapter):
    adapter_name = "mock_portal_adapter"

    def supports_url(self, url: str) -> bool:
        host = (urlparse(url.strip()).hostname or "").lower()
        return host in ALLOWED_MOCK_HOSTS

    def execute_submission(
        self,
        *,
        payload: PortalApplicationPayload,
        resume: Resume,
        on_step: Callable[[str, dict], None] | None = None,
    ) -> SubmissionAttemptResult:
        assert_local_mock_url(payload.portal_url)
        step_cb = on_step or (lambda _step, _data: None)

        with open_isolated_browser_page(timeout_ms=15000) as page:
            resp = page.goto(payload.portal_url, wait_until="domcontentloaded")
            step_cb("PAGE_LOADED", {"url": page.url, "status": resp.status if resp else None})

            inspection = inspect_portal_form(page)
            step_cb("FORM_INSPECTED", {"fields_count": len(inspection.fields)})

            # 1. Hard safety handoffs (never bypass!)
            if inspection.automation_prohibited:
                return SubmissionAttemptResult(
                    outcome="HANDOFF_AUTOMATION_PROHIBITED",
                    reason="Portal prohibits automation; handed off for manual application.",
                )
            if inspection.captcha_detected:
                return SubmissionAttemptResult(
                    outcome="HANDOFF_CAPTCHA",
                    reason="CAPTCHA detected; stopped immediately for human intervention.",
                )
            if inspection.mfa_detected:
                return SubmissionAttemptResult(
                    outcome="HANDOFF_MFA",
                    reason="MFA/OTP verification required; stopped immediately for human intervention.",
                )
            if inspection.legal_declaration_detected:
                return SubmissionAttemptResult(
                    outcome="HANDOFF_LEGAL_DECLARATION",
                    reason="Unapproved legal declaration / e-signature detected; stopped for user confirmation.",
                )

            # 2. Detect & validate field mappings BEFORE touching the form
            mapped: dict[str, str] = {}
            unknown_required: list[str] = []
            file_field: DetectedField | None = None

            for field in inspection.fields:
                if field.input_type == "file":
                    file_field = field
                    continue
                val = _match_field_value(field, payload)
                if val is None or (field.required and not val.strip()):
                    if field.required:
                        unknown_required.append(f"{field.name} ({field.label})")
                else:
                    mapped[field.name] = val

            if unknown_required:
                return SubmissionAttemptResult(
                    outcome="HANDOFF_UNKNOWN_QUESTION",
                    mapped_fields=mapped,
                    unknown_fields=unknown_required,
                    reason=(
                        f"Stopped before submission: unknown or unmapped required field(s): "
                        f"{', '.join(unknown_required)}."
                    ),
                )

            # 3. Fill all mapped fields
            for field in inspection.fields:
                if field.input_type == "file" or field.name not in mapped:
                    continue
                selector = f"#{field.field_id}" if field.field_id else f'[name="{field.name}"]'
                page.locator(selector).fill(mapped[field.name])

            step_cb("FIELDS_MAPPED", {"mapped_fields": list(mapped.keys())})

            # 4. Upload approved encrypted resume version via ephemeral wiped temp file
            uploaded_hash: str | None = None
            if file_field is not None:
                selector = (
                    f"#{file_field.field_id}"
                    if file_field.field_id
                    else f'[name="{file_field.name}"]'
                )
                uploaded_hash = upload_resume_to_input(
                    page, field_selector=selector, resume=resume
                )
                step_cb("RESUME_UPLOADED", {"resume_sha256": uploaded_hash})

            # 5. Submit form and capture real HTTP response + confirmation DOM
            step_cb("SUBMIT_ATTEMPTED", {"portal_url": payload.portal_url})
            with page.expect_navigation(wait_until="domcontentloaded") as nav_info:
                page.locator('#submit-btn, button[type="submit"], input[type="submit"]').first.click()
            nav_resp = nav_info.value
            http_status = nav_resp.status if nav_resp else None

            # 6. Multi-signal confirmation verification (a click alone is NEVER proof!)
            verification = verify_submission_confirmation(
                page,
                http_status=http_status,
                expected_resume_sha256=uploaded_hash or payload.expected_resume_sha256,
            )

            if verification.duplicate_detected:
                return SubmissionAttemptResult(
                    outcome="DUPLICATE_DETECTED",
                    verified_submitted=False,
                    confirmation_reference=verification.confirmation_reference,
                    mapped_fields=mapped,
                    verification_signals=verification.signals,
                    reason=verification.failure_reason or "Duplicate submission detected.",
                )

            if not verification.verified:
                return SubmissionAttemptResult(
                    outcome="SUBMISSION_FAILED",
                    verified_submitted=False,
                    mapped_fields=mapped,
                    verification_signals=verification.signals,
                    reason=verification.failure_reason or "Submission could not be verified.",
                )

            step_cb(
                "VERIFIED",
                {"confirmation_reference": verification.confirmation_reference},
            )
            return SubmissionAttemptResult(
                outcome="SUBMITTED_VERIFIED",
                verified_submitted=True,
                confirmation_reference=verification.confirmation_reference,
                portal_status=verification.portal_status,
                resume_hash_verified=verification.resume_hash_verified,
                mapped_fields=mapped,
                verification_signals=verification.signals,
                reason="Application submitted and independently verified on local mock portal.",
            )
