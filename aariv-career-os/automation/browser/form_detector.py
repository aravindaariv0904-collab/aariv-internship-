"""Phase 6B — DOM Form Detector for fields, CAPTCHA, MFA, legal declarations, and automation policy."""

from __future__ import annotations

from playwright.sync_api import Page
from pydantic import BaseModel, Field

CAPTCHA_TEXT_SIGNALS = (
    "verify you are human",
    "complete the captcha",
    "i'm not a robot",
    "recaptcha",
    "hcaptcha",
    "cloudflare turnstile",
)

MFA_TEXT_SIGNALS = (
    "two-factor authentication",
    "multi-factor",
    "one-time passcode",
    "6-digit verification code",
    "enter verification code",
    "authenticator app",
)

LEGAL_CHECKBOX_SIGNALS = (
    "legally declare",
    "electronically sign",
    "electronic signature",
    "non-compete",
    "arbitration agreement",
    "binding agreement",
)


class DetectedField(BaseModel):
    name: str
    field_id: str | None = None
    tag: str
    input_type: str
    label: str
    required: bool = False


class FormInspectionResult(BaseModel):
    url: str
    page_title: str
    automation_prohibited: bool = False
    captcha_detected: bool = False
    mfa_detected: bool = False
    legal_declaration_detected: bool = False
    has_file_upload: bool = False
    has_submit_button: bool = False
    fields: list[DetectedField] = Field(default_factory=list)
    detection_notes: list[str] = Field(default_factory=list)


def inspect_portal_form(page: Page) -> FormInspectionResult:
    """Inspect live Playwright DOM to classify blockers and enumerate required application fields."""
    raw = page.evaluate(
        """() => {
            const bodyText = (document.body?.innerText || "").toLowerCase();
            const title = document.title || "";
            const robotsMeta = Array.from(document.querySelectorAll('meta[name="robots"]'))
                .map(m => (m.getAttribute('content') || '').toLowerCase());
            const policyAttr = (
                document.body?.getAttribute('data-automation-policy') ||
                document.querySelector('[data-automation-policy]')?.getAttribute('data-automation-policy') ||
                ""
            ).toLowerCase();

            const hasCaptchaDom = Boolean(
                document.querySelector('.g-recaptcha, [data-captcha="true"], .h-captcha, .cf-turnstile, iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="turnstile"]')
            );

            const hasMfaDom = Boolean(
                document.querySelector('input[autocomplete="one-time-code"], input[name*="otp"], input[name*="mfa"], input[name*="2fa"], #mfa-form')
            );

            const fields = [];
            const elements = document.querySelectorAll('form input, form textarea, form select');
            for (const el of elements) {
                const type = (el.getAttribute('type') || el.tagName.toLowerCase()).toLowerCase();
                if (['hidden', 'submit', 'button', 'reset'].includes(type)) continue;
                const name = el.getAttribute('name') || el.id || '';
                let labelText = '';
                if (el.id) {
                    const lbl = document.querySelector(`label[for="${el.id}"]`);
                    if (lbl) labelText = (lbl.innerText || '').trim();
                }
                if (!labelText && el.closest('label')) {
                    labelText = (el.closest('label').innerText || '').trim();
                }
                if (!labelText) {
                    labelText = (el.getAttribute('aria-label') || el.getAttribute('placeholder') || name).trim();
                }
                fields.push({
                    name,
                    field_id: el.id || null,
                    tag: el.tagName.toLowerCase(),
                    input_type: type,
                    label: labelText,
                    required: Boolean(el.required || el.getAttribute('aria-required') === 'true'),
                });
            }

            const hasSubmit = Boolean(
                document.querySelector('form button[type="submit"], form input[type="submit"], #submit-btn')
            );

            return {
                title,
                bodyText,
                robotsMeta,
                policyAttr,
                hasCaptchaDom,
                hasMfaDom,
                hasSubmit,
                fields,
            };
        }"""
    )

    body_text = str(raw["bodyText"])
    notes: list[str] = []

    automation_prohibited = (
        raw["policyAttr"] == "prohibited"
        or any("noautomation" in m for m in raw["robotsMeta"])
        or "automated submission is strictly prohibited" in body_text
    )
    if automation_prohibited:
        notes.append("Portal explicitly prohibits automated submission.")

    captcha_detected = bool(raw["hasCaptchaDom"]) or any(s in body_text for s in CAPTCHA_TEXT_SIGNALS)
    if captcha_detected:
        notes.append("CAPTCHA challenge detected; immediate human handoff required.")

    mfa_detected = bool(raw["hasMfaDom"]) or any(s in body_text for s in MFA_TEXT_SIGNALS)
    if mfa_detected:
        notes.append("MFA/OTP challenge detected; immediate human handoff required.")

    fields = [DetectedField.model_validate(f) for f in raw["fields"]]
    legal_detected = False
    for f in fields:
        if f.input_type == "checkbox" and any(sig in f.label.lower() for sig in LEGAL_CHECKBOX_SIGNALS):
            legal_detected = True
            notes.append(f"Mandatory legal/e-signature declaration detected on field '{f.name}'.")

    has_file_upload = any(f.input_type == "file" for f in fields)

    return FormInspectionResult(
        url=page.url,
        page_title=str(raw["title"]),
        automation_prohibited=automation_prohibited,
        captcha_detected=captcha_detected,
        mfa_detected=mfa_detected,
        legal_declaration_detected=legal_detected,
        has_file_upload=has_file_upload,
        has_submit_button=bool(raw["hasSubmit"]),
        fields=fields,
        detection_notes=notes,
    )
