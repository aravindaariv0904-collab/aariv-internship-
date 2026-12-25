"""Phase 6 (6A, 6B, 6C) End-to-End Playwright Mock-Portal & Authorization Gate Tests.

Strictly runs against local 127.0.0.1 mock employer portals only. Zero real portals touched.
Proves all 8 required Phase 6 behaviors + full deterministic authorization gate coverage.
"""

from __future__ import annotations

import hashlib

import pymupdf
from automation.mock_portal.server import run_mock_portal_server
from automation.submission.authorization_gate import AutoSubmitGateInput, can_auto_submit
from automation.submission.executor import execute_mock_portal_submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.governance import AuthorizationPolicy
from app.models.user import User


def _make_resume_pdf(tag: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            f"Aravind — B.Tech CSE AI & ML — Version {tag}\n"
            "Kalasalingam Academy of Research and Education, Graduation 2029\n"
            "Skills: Python, C++, Machine Learning, Generative AI, LLMs, FastAPI, PostgreSQL"
        ),
        fontsize=11,
    )
    raw = doc.tobytes()
    doc.close()
    return raw


def _prepare_approved_application(
    client: TestClient,
    db_session: Session,
    *,
    email: str = "phase6@example.com",
    enable_auto_submit: bool = True,
) -> tuple[User, str, str]:
    """Register user, upload+approve resume, create verified eligible+funded opp & approved prep."""
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2026", "full_name": "Aravind"},
    )
    assert reg.status_code == 201

    # Enable automation policy (including auto_submit ONLY for mock-portal test!)
    pol = client.put(
        "/api/v1/policy",
        json={
            "automation_enabled": True,
            "auto_submit_enabled": enable_auto_submit,
            "allowed_opportunity_categories": ["PAID_REMOTE", "FULLY_FUNDED", "PAID_GOVERNMENT"],
        },
    )
    assert pol.status_code == 200

    # Upload & approve two resume versions to prove the EXACT approved version (v2) is uploaded
    pdf_v1 = _make_resume_pdf("V1_OLD")
    pdf_v2 = _make_resume_pdf("V2_APPROVED_TARGET")
    expected_v2_hash = hashlib.sha256(pdf_v2).hexdigest()

    assert (
        client.post(
            "/api/v1/resumes",
            files={"file": ("v1.pdf", pdf_v1, "application/pdf")},
            data={"label": "Old Resume"},
        ).status_code
        == 201
    )
    up2 = client.post(
        "/api/v1/resumes",
        files={"file": ("aravind_v2.pdf", pdf_v2, "application/pdf")},
        data={"label": "Approved AI Resume v2"},
    )
    assert up2.status_code == 201
    resume_v2_id = up2.json()["resume"]["id"]
    assert client.post(f"/api/v1/resumes/{resume_v2_id}/activate", json={"approved": True}).status_code == 200

    # Create verified opportunity + run Phase 3 eligibility & funding engines
    opp_res = client.post(
        "/api/v1/opportunities",
        json={
            "employer_name": "MockCorp",
            "title": "AI Engineering Intern",
            "description": "Build Python LLM systems and software engineering pipelines.",
            "official_url": "https://mockcorp.example/careers",
            "application_url": "https://mockcorp.example/careers/apply",
            "location": "Remote",
            "country": "India",
            "work_mode": "remote",
            "internship_type": "private",
            "stipend_amount": "40000.00",
            "stipend_currency": "INR",
        },
    )
    assert opp_res.status_code == 201
    opp_id = opp_res.json()["opportunity"]["id"]

    # Mark VERIFIED explicitly for mock-portal test
    assert (
        client.post(
            f"/api/v1/opportunities/{opp_id}/verify",
            json={"manual_override_status": "VERIFIED", "notes": "Local mock portal test fixture."},
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/opportunities/{opp_id}/evaluate-eligibility").json()["overall_status"] == "PASS"
    assert client.post(f"/api/v1/opportunities/{opp_id}/evaluate-funding").json()["funding_status"] == "PAID_REMOTE"

    # Create Phase 5 preparation with approved answers matching mock portal fields
    prep = client.post(
        "/api/v1/preparations",
        json={
            "opportunity_id": opp_id,
            "resume_id": resume_v2_id,
            "questions": [
                {
                    "question": "Summarize your degree, university, and graduation year",
                    "question_type": "education_experience",
                    "is_required": True,
                },
                {
                    "question": "Internship availability window",
                    "question_type": "availability",
                    "is_required": True,
                },
            ],
        },
    ).json()
    prep_id = prep["id"]
    assert client.post(f"/api/v1/preparations/{prep_id}/draft").status_code == 200
    avail_ans = next(a for a in client.get(f"/api/v1/preparations/{prep_id}").json()["answers"] if a["question_type"] == "availability")
    assert (
        client.put(
            f"/api/v1/preparations/{prep_id}/answers/{avail_ans['id']}",
            json={"answer": "May 2027 - July 2027 (12 weeks remote)", "mark_reviewed": True},
        ).status_code
        == 200
    )
    rev = client.post(
        f"/api/v1/preparations/{prep_id}/review",
        json={"approve_for_preparation": True},
    )
    assert rev.status_code == 200
    assert rev.json()["preparation_status"] == "APPROVED_FOR_PREPARATION"

    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user, prep_id, expected_v2_hash


def test_deterministic_authorization_gate_enforces_every_condition() -> None:
    valid = AutoSubmitGateInput(
        opportunity_authenticity_status="VERIFIED",
        application_url_verified=True,
        eligibility_overall_status="PASS",
        funding_category="PAID_REMOTE",
        funding_excluded=False,
        funding_requires_explicit_approval=False,
        allowed_funding_categories=["PAID_REMOTE", "FULLY_FUNDED", "PAID_GOVERNMENT"],
        preparation_status="APPROVED_FOR_PREPARATION",
        all_answers_verified=True,
        resume_approved=True,
        resume_extraction_status="EXTRACTED",
        no_unresolved_fields=True,
        no_unapproved_legal_declarations=True,
        no_duplicate_submission=True,
        portal_automation_permitted=True,
        policy_automation_enabled=True,
        policy_auto_submit_enabled=True,
    )
    assert can_auto_submit(valid).allowed is True

    # Each failure condition independently denies auto-submit
    for field_override, expected_failure in [
        ({"opportunity_authenticity_status": "UNVERIFIED"}, "opportunity_authenticity_verified"),
        ({"eligibility_overall_status": "UNKNOWN"}, "eligibility_pass"),
        ({"funding_category": "PARTIALLY_FUNDED", "funding_requires_explicit_approval": True}, "funding_category_allowed"),
        ({"funding_category": "UNPAID_EXCLUDED", "funding_excluded": True}, "funding_not_excluded_or_approval_gated"),
        ({"resume_approved": False}, "resume_approved_and_extracted"),
        ({"resume_extraction_status": "INCOMPLETE_SCANNED"}, "resume_approved_and_extracted"),
        ({"preparation_status": "NEEDS_REVIEW"}, "preparation_approved"),
        ({"portal_automation_permitted": False}, "portal_automation_permitted"),
        ({"policy_automation_enabled": False}, "policy_automation_and_auto_submit_enabled"),
        ({"policy_auto_submit_enabled": False}, "policy_automation_and_auto_submit_enabled"),
    ]:
        decision = can_auto_submit(valid.model_copy(update=field_override))
        assert decision.allowed is False
        assert expected_failure in decision.failed_conditions


def test_mock_portal_successful_submission_exact_resume_and_duplicate_prevention(
    client: TestClient, db_session: Session
) -> None:
    user, prep_id, expected_v2_hash = _prepare_approved_application(client, db_session)

    with run_mock_portal_server() as (base_url, portal_state):
        # 1. Real Playwright execution against local 127.0.0.1 mock portal
        result, job = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/standard",
        )
        assert result.outcome == "SUBMITTED_VERIFIED"
        assert result.verified_submitted is True
        assert result.confirmation_reference is not None
        assert result.confirmation_reference.startswith("REF-MOCK-")
        assert result.resume_hash_verified is True
        assert job.status == "COMPLETED"

        # Verify mock portal actually received the EXACT v2 resume SHA-256 and mapped answers
        stored = portal_state.submissions[result.confirmation_reference]
        assert stored["resume_sha256"] == expected_v2_hash
        assert "Kalasalingam" in stored["education"]
        assert "May 2027" in stored["availability"]

        # Verify PostgreSQL recorded SUBMITTED + confirmation_reference
        db_session.expire_all()
        db_app = db_session.scalar(select(Application).where(Application.id == prep_id))
        assert db_app is not None
        assert db_app.status == "SUBMITTED"
        assert db_app.submitted_at is not None
        assert db_app.confirmation_reference == result.confirmation_reference

        # 2. Repeated execution MUST be blocked as DUPLICATE_DETECTED (zero second submission!)
        dup_result, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/standard",
        )
        assert dup_result.outcome == "DUPLICATE_DETECTED"
        assert dup_result.verified_submitted is False
        assert len(portal_state.submissions) == 1


def test_mock_portal_handoffs_unknown_captcha_mfa_legal_prohibited_and_failed_submit(
    client: TestClient, db_session: Session
) -> None:
    user, prep_id, _ = _prepare_approved_application(client, db_session, email="handoffs@example.com")

    with run_mock_portal_server() as (base_url, portal_state):
        # Unknown required question -> stops before submit
        r_unk, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/unknown-question",
        )
        assert r_unk.outcome == "HANDOFF_UNKNOWN_QUESTION"
        assert r_unk.verified_submitted is False
        assert any("secret_mentor_code" in f for f in r_unk.unknown_fields)

        # CAPTCHA -> immediate handoff
        r_cap, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/captcha",
        )
        assert r_cap.outcome == "HANDOFF_CAPTCHA"
        assert r_cap.verified_submitted is False

        # MFA -> immediate handoff
        r_mfa, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/mfa",
        )
        assert r_mfa.outcome == "HANDOFF_MFA"

        # Legal declaration / e-signature -> immediate handoff
        r_leg, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/legal-declaration",
        )
        assert r_leg.outcome == "HANDOFF_LEGAL_DECLARATION"

        # Portal prohibits automation -> immediate handoff
        r_proh, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/prohibited",
        )
        assert r_proh.outcome == "HANDOFF_AUTOMATION_PROHIBITED"

        # Failed submit (HTTP 500 error page after clicking Submit) -> NEVER reported as SUBMITTED!
        r_fail, fail_job = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/fail-submit",
        )
        assert r_fail.outcome == "SUBMISSION_FAILED"
        assert r_fail.verified_submitted is False
        assert fail_job.status == "FAILED"

        # Real external employer portal -> strictly blocked by REAL_PORTAL_DISABLED!
        r_real, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override="https://boards.greenhouse.io/anthropic/jobs/123",
        )
        assert r_real.outcome == "REAL_PORTAL_DISABLED"
        assert r_real.verified_submitted is False

        # Verify application is STILL NOT marked submitted and zero portal submissions occurred
        db_session.expire_all()
        db_app = db_session.scalar(select(Application).where(Application.id == prep_id))
        assert db_app is not None
        assert db_app.status == "PREPARED"
        assert db_app.submitted_at is None
        assert len(portal_state.submissions) == 0


def test_session_interruption_recovery_and_paused_policy_enforcement(
    client: TestClient, db_session: Session
) -> None:
    user, prep_id, _ = _prepare_approved_application(client, db_session, email="recover@example.com")

    with run_mock_portal_server() as (base_url, portal_state):
        # 1. Simulate worker crash right after RESUME_UPLOADED (before Submit)
        r_int, interrupted_job = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/standard",
            interrupt_after_step="RESUME_UPLOADED",
        )
        assert r_int.outcome == "SESSION_INTERRUPTED"
        assert interrupted_job.status == "FAILED"
        assert interrupted_job.summary["browser_checkpoint"]["step"] == "RESUME_UPLOADED"
        assert len(portal_state.submissions) == 0

        # 2. Pause automation -> resuming MUST be denied by policy gate
        policy = db_session.scalar(
            select(AuthorizationPolicy).where(
                AuthorizationPolicy.user_id == user.id, AuthorizationPolicy.active.is_(True)
            )
        )
        assert policy is not None
        policy.automation_enabled = False
        db_session.commit()

        r_paused, _ = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/standard",
            existing_job=interrupted_job,
        )
        assert r_paused.outcome == "POLICY_DENIED"
        assert len(portal_state.submissions) == 0

        # 3. Re-enable policy and resume interrupted job -> completes cleanly ONCE
        policy.automation_enabled = True
        db_session.commit()

        r_recovered, recovered_job = execute_mock_portal_submission(
            db_session,
            user=user,
            application_id=prep_id,  # type: ignore[arg-type]
            portal_url_override=f"{base_url}/apply/standard",
            existing_job=interrupted_job,
        )
        assert r_recovered.outcome == "SUBMITTED_VERIFIED"
        assert r_recovered.verified_submitted is True
        assert recovered_job.status == "COMPLETED"
        assert recovered_job.retry_count == 2
        assert len(portal_state.submissions) == 1
