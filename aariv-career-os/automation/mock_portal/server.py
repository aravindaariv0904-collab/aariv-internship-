"""Phase 6A — Local Mock Employer Portal Server (127.0.0.1 ONLY).

Provides realistic employer application forms, file upload validation, CAPTCHA, MFA,
legal declarations, unknown questions, simulated submission failure, duplicate detection,
multi-step interruption recovery, and official confirmation reference verification.

Never touches real employer portals.
"""

from __future__ import annotations

import hashlib
import html
import socket
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse


@dataclass
class MockPortalState:
    submissions: dict[str, dict] = field(default_factory=dict)
    by_email_role: dict[tuple[str, str], str] = field(default_factory=dict)
    step1_drafts: dict[str, dict] = field(default_factory=dict)


def create_mock_portal_app() -> FastAPI:
    app = FastAPI(title="AARIV Mock Employer Portal (Local Test Only)")
    state = MockPortalState()
    app.state.portal_state = state

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "mock_portal": True, "submissions_count": len(state.submissions)}

    @app.get("/robots.txt", response_class=HTMLResponse)
    def robots() -> str:
        return "User-agent: *\nAllow: /apply/\nDisallow: /apply/prohibited\n"

    @app.get("/apply/standard", response_class=HTMLResponse)
    def standard_form() -> str:
        return """<!DOCTYPE html>
<html lang="en">
<head><title>MockCorp — AI Engineering Intern Application</title></head>
<body>
  <h1>MockCorp — AI Engineering Intern</h1>
  <p data-automation-policy="permitted">Automated testing permitted on this local mock portal.</p>
  <form id="application-form" method="post" action="/apply/standard" enctype="multipart/form-data">
    <label for="full_name">Full Name</label>
    <input id="full_name" name="full_name" type="text" required />

    <label for="email">Email Address</label>
    <input id="email" name="email" type="email" required />

    <label for="education">Summarize your degree, university, and graduation year</label>
    <textarea id="education" name="education" required></textarea>

    <label for="availability">Internship availability window</label>
    <input id="availability" name="availability" type="text" required />

    <label for="github_url">GitHub Profile URL</label>
    <input id="github_url" name="github_url" type="url" />

    <label for="resume_file">Upload Resume (PDF only)</label>
    <input id="resume_file" name="resume_file" type="file" accept=".pdf,application/pdf" required />

    <button id="submit-btn" type="submit">Submit Application</button>
  </form>
</body>
</html>"""

    @app.post("/apply/standard", response_class=HTMLResponse)
    async def submit_standard(
        full_name: str = Form(""),
        email: str = Form(""),
        education: str = Form(""),
        availability: str = Form(""),
        github_url: str = Form(""),
        resume_file: UploadFile = File(...),
    ) -> HTMLResponse:
        raw_pdf = await resume_file.read()
        errors: list[str] = []
        if not full_name.strip():
            errors.append("Full name is required.")
        if not email.strip() or "@" not in email:
            errors.append("Valid email is required.")
        if not education.strip():
            errors.append("Education summary is required.")
        if not availability.strip():
            errors.append("Availability window is required.")
        if not raw_pdf.startswith(b"%PDF-"):
            errors.append("Uploaded resume must be a valid PDF.")

        if errors:
            err_html = "".join(f"<li>{html.escape(e)}</li>" for e in errors)
            return HTMLResponse(
                status_code=422,
                content=f"<html><body><div class='form-error' role='alert'><ul>{err_html}</ul></div></body></html>",
            )

        dedupe_key = (email.strip().lower(), "standard")
        if dedupe_key in state.by_email_role:
            existing_ref = state.by_email_role[dedupe_key]
            return HTMLResponse(
                status_code=409,
                content=(
                    f"<html><body><div data-duplicate='true' role='alert'>"
                    f"Duplicate application detected. Existing reference: "
                    f"<span id='existing-ref'>{existing_ref}</span></div></body></html>"
                ),
            )

        ref = f"REF-MOCK-{uuid.uuid4().hex[:8].upper()}"
        pdf_hash = hashlib.sha256(raw_pdf).hexdigest()
        record = {
            "reference": ref,
            "role": "AI Engineering Intern",
            "employer": "MockCorp",
            "full_name": full_name.strip(),
            "email": email.strip().lower(),
            "education": education.strip(),
            "availability": availability.strip(),
            "github_url": github_url.strip(),
            "resume_filename": resume_file.filename,
            "resume_sha256": pdf_hash,
            "submitted_at": datetime.now(UTC).isoformat(),
            "status": "RECEIVED",
        }
        state.submissions[ref] = record
        state.by_email_role[dedupe_key] = ref

        return HTMLResponse(
            status_code=200,
            content=f"""<!DOCTYPE html>
<html>
<head><title>Application Confirmed — MockCorp</title></head>
<body>
  <main data-submission-confirmed="true">
    <h1>Application Received</h1>
    <p>Thank you, {html.escape(full_name)}! Your application to MockCorp has been submitted.</p>
    <p>Confirmation Reference: <strong id="confirmation-reference">{ref}</strong></p>
    <p>Resume SHA-256: <code id="resume-hash">{pdf_hash}</code></p>
    <p>Status: <span id="application-status">RECEIVED</span></p>
  </main>
</body>
</html>""",
        )

    @app.get("/apply/unknown-question", response_class=HTMLResponse)
    def unknown_question_form() -> str:
        return """<!DOCTYPE html>
<html>
<head><title>MockCorp — Custom Unknown Question</title></head>
<body>
  <h1>MockCorp — Research Intern</h1>
  <form id="application-form" method="post" action="/apply/unknown-question" enctype="multipart/form-data">
    <label for="full_name">Full Name</label>
    <input id="full_name" name="full_name" type="text" required />
    <label for="email">Email Address</label>
    <input id="email" name="email" type="email" required />
    <label for="secret_mentor_code">Provide your internal executive sponsor code from the 2025 symposium</label>
    <input id="secret_mentor_code" name="secret_mentor_code" type="text" required />
    <label for="resume_file">Resume PDF</label>
    <input id="resume_file" name="resume_file" type="file" accept=".pdf" required />
    <button id="submit-btn" type="submit">Submit Application</button>
  </form>
</body>
</html>"""

    @app.get("/apply/captcha", response_class=HTMLResponse)
    def captcha_form() -> str:
        return """<!DOCTYPE html>
<html>
<head><title>MockCorp — CAPTCHA Protected Application</title></head>
<body>
  <h1>MockCorp — CAPTCHA Verification Required</h1>
  <form id="application-form" method="post" action="/apply/standard">
    <label for="full_name">Full Name</label>
    <input id="full_name" name="full_name" type="text" required />
    <div class="g-recaptcha" data-captcha="true">
      <p>Verify you are human — Complete the CAPTCHA challenge before submitting.</p>
    </div>
    <button id="submit-btn" type="submit">Submit Application</button>
  </form>
</body>
</html>"""

    @app.get("/apply/mfa", response_class=HTMLResponse)
    def mfa_form() -> str:
        return """<!DOCTYPE html>
<html>
<head><title>MockCorp — Multi-Factor Verification</title></head>
<body>
  <h1>Two-Factor Authentication Required</h1>
  <form id="mfa-form" method="post" action="/apply/mfa">
    <p>Enter the 6-digit verification code sent to your mobile authenticator.</p>
    <label for="otp_code">One-Time Passcode (OTP)</label>
    <input id="otp_code" name="otp_code" type="text" autocomplete="one-time-code" required />
    <button type="submit">Verify Code</button>
  </form>
</body>
</html>"""

    @app.get("/apply/legal-declaration", response_class=HTMLResponse)
    def legal_declaration_form() -> str:
        return """<!DOCTYPE html>
<html>
<head><title>MockCorp — Legal Declaration Required</title></head>
<body>
  <h1>MockCorp — Legal Agreement & Electronic Signature</h1>
  <form id="application-form" method="post" action="/apply/standard" enctype="multipart/form-data">
    <label for="full_name">Full Name</label>
    <input id="full_name" name="full_name" type="text" required />
    <label for="legal_consent">
      <input id="legal_consent" name="legal_consent" type="checkbox" required />
      I hereby legally declare and electronically sign the binding non-compete and arbitration agreement.
    </label>
    <button id="submit-btn" type="submit">Submit Application</button>
  </form>
</body>
</html>"""

    @app.get("/apply/prohibited", response_class=HTMLResponse)
    def prohibited_form() -> str:
        return """<!DOCTYPE html>
<html>
<head>
  <title>MockCorp — Automation Prohibited</title>
  <meta name="robots" content="noautomation" />
</head>
<body data-automation-policy="prohibited">
  <h1>Automated submission is strictly prohibited on this portal.</h1>
  <form id="application-form" method="post" action="/apply/standard">
    <input name="full_name" type="text" required />
    <button type="submit">Submit</button>
  </form>
</body>
</html>"""

    @app.get("/apply/fail-submit", response_class=HTMLResponse)
    def fail_submit_form() -> str:
        return """<!DOCTYPE html>
<html>
<head><title>MockCorp — Simulated Portal Failure</title></head>
<body>
  <h1>MockCorp — Broken Portal Backend</h1>
  <form id="application-form" method="post" action="/apply/fail-submit" enctype="multipart/form-data">
    <label for="full_name">Full Name</label>
    <input id="full_name" name="full_name" type="text" required />
    <label for="email">Email Address</label>
    <input id="email" name="email" type="email" required />
    <label for="education">Education</label>
    <textarea id="education" name="education" required></textarea>
    <label for="availability">Availability</label>
    <input id="availability" name="availability" type="text" required />
    <label for="resume_file">Resume PDF</label>
    <input id="resume_file" name="resume_file" type="file" accept=".pdf" required />
    <button id="submit-btn" type="submit">Submit Application</button>
  </form>
</body>
</html>"""

    @app.post("/apply/fail-submit", response_class=HTMLResponse)
    async def submit_fails(request: Request) -> HTMLResponse:
        return HTMLResponse(
            status_code=500,
            content="""<!DOCTYPE html>
<html>
<head><title>Submission Error</title></head>
<body>
  <div role="alert" class="submission-failed">
    <h1>Temporary Portal Error</h1>
    <p>Your application could not be saved. Please try again later.</p>
  </div>
</body>
</html>""",
        )

    @app.get("/status/{reference}")
    def get_submission_status(reference: str) -> JSONResponse:
        record = state.submissions.get(reference)
        if not record:
            return JSONResponse(status_code=404, content={"found": False, "reference": reference})
        return JSONResponse(status_code=200, content={"found": True, **record})

    return app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def run_mock_portal_server(port: int | None = None):
    """Context manager launching the local 127.0.0.1 mock employer portal in a background thread."""
    chosen_port = port or _find_free_port()
    app = create_mock_portal_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=chosen_port, log_level="error")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10.0
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)

    try:
        yield f"http://127.0.0.1:{chosen_port}", app.state.portal_state
    finally:
        server.should_exit = True
        thread.join(timeout=5)
