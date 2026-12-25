"""Phase 5 tests (12-19): Application Preparation, Evidence-Based Drafting, Validation, States & Review."""

from __future__ import annotations

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.governance import AuditLog


def _make_resume_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            "Aravind — B.Tech CSE (AI & ML), Kalasalingam Academy of Research and Education\n"
            "Graduation Year: 2029 | Languages: Python, C++\n"
            "Skills: Machine Learning, Generative AI, LLMs, FastAPI, PostgreSQL\n"
            "Projects: AARIV Career OS — Built autonomous internship platform with deterministic engines."
        ),
        fontsize=11,
    )
    data = doc.tobytes()
    doc.close()
    return data


def _setup_user_resume_and_opportunity(client: TestClient) -> tuple[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "prep@example.com", "password": "StrongPassword!2026", "full_name": "Aravind"},
    )
    assert reg.status_code == 201

    up = client.post(
        "/api/v1/resumes",
        files={"file": ("aravind.pdf", _make_resume_pdf(), "application/pdf")},
        data={"label": "Primary AI Resume"},
    )
    assert up.status_code == 201
    resume_id = up.json()["resume"]["id"]
    assert client.post(f"/api/v1/resumes/{resume_id}/activate", json={"approved": True}).status_code == 200

    seeded = client.post("/api/v1/opportunities/seed-samples").json()["items"]
    hf = next(i for i in seeded if "HuggingFace" in i["employer_name"])
    return resume_id, hf["id"]


def test_preparation_lifecycle_evidence_drafting_validation_and_approval_without_submission(
    client: TestClient, db_session: Session
) -> None:
    resume_id, opp_id = _setup_user_resume_and_opportunity(client)

    # 17. Create preparation -> RESUME_SELECTED
    prep = client.post(
        "/api/v1/preparations",
        json={"opportunity_id": opp_id, "resume_id": resume_id},
    )
    assert prep.status_code == 201
    prep_body = prep.json()
    prep_id = prep_body["id"]
    assert prep_body["preparation_status"] == "RESUME_SELECTED"
    assert prep_body["submission_enabled"] is False
    # Resume-to-opportunity match reuses Phase 3 eligibility engine authority
    assert prep_body["match_summary"]["eligibility_authority_status"] == "PASS"
    assert "Python" in prep_body["match_summary"]["supported_skills"]

    # Extract structured questions covering education, limited text, missing availability, legal declaration & custom unknown
    q_res = client.post(
        f"/api/v1/preparations/{prep_id}/questions",
        json={
            "include_standard_opportunity_questions": False,
            "questions": [
                {
                    "question": "Summarize your current degree, university, and graduation year.",
                    "question_type": "education_experience",
                    "is_required": True,
                    "constraints": {"max_words": 40, "max_chars": 300},
                },
                {
                    "question": "What is your internship availability window?",
                    "question_type": "availability",
                    "is_required": True,
                },
                {
                    "question": "Do you certify that you are legally authorized to work and do not require visa sponsorship?",
                    "question_type": "legal_declaration",
                    "is_required": True,
                    "constraints": {"requires_personal_confirmation": True},
                },
                {
                    "question": "Describe your favorite research paper from this semester.",
                    "question_type": "custom",
                    "is_required": True,
                },
            ],
        },
    )
    assert q_res.status_code == 200
    assert q_res.json()["preparation_status"] == "QUESTIONS_EXTRACTED"

    # Generate evidence-based drafts
    drafted = client.post(f"/api/v1/preparations/{prep_id}/draft")
    assert drafted.status_code == 200
    d_body = drafted.json()
    assert d_body["preparation_status"] == "NEEDS_USER_INPUT"

    ans_by_type = {a["question_type"]: a for a in d_body["answers"]}

    # Education question is DRAFT_READY with real supporting_evidence_ids
    edu = ans_by_type["education_experience"]
    assert edu["draft_status"] == "DRAFT_READY"
    assert len(edu["supporting_evidence_ids"]) >= 1
    assert "Kalasalingam" in edu["answer"]

    # 13. Missing availability -> INSUFFICIENT_EVIDENCE with clear explanation (never fabricated!)
    avail = ans_by_type["availability"]
    assert avail["draft_status"] == "INSUFFICIENT_EVIDENCE"
    assert avail["answer"] == ""
    assert len(avail["missing_information"]) >= 1

    # 14. Legal declaration -> USER_INPUT_REQUIRED (never inferred!)
    legal = ans_by_type["legal_declaration"]
    assert legal["draft_status"] == "USER_INPUT_REQUIRED"
    assert legal["answer"] == ""

    # Custom unknown question -> INSUFFICIENT_EVIDENCE (never fabricated!)
    custom = ans_by_type["custom"]
    assert custom["draft_status"] == "INSUFFICIENT_EVIDENCE"
    assert custom["answer"] == ""

    # Approval MUST be rejected while answers need user input
    premature_approve = client.post(
        f"/api/v1/preparations/{prep_id}/review",
        json={"approve_for_preparation": True},
    )
    assert premature_approve.status_code == 400

    # 12. Unsupported claim rejection: fabricated experience + PhD + fake metric + wrong CGPA -> BLOCKED
    bad_claim = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{edu['id']}",
        json={
            "answer": (
                "I hold a PhD with 5 years of experience and CGPA of 9.9 and increased revenue by 300%."
            ),
            "mark_reviewed": True,
        },
    )
    assert bad_claim.status_code == 200
    bad_body = bad_claim.json()
    assert bad_body["preparation_status"] == "BLOCKED"
    bad_edu = next(a for a in bad_body["answers"] if a["id"] == edu["id"])
    assert bad_edu["draft_status"] == "BLOCKED"
    assert len(bad_edu["validation_errors"]) >= 3

    # 15. Word and character limit validation -> BLOCKED
    over_limit = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{edu['id']}",
        json={
            "answer": " ".join(["Python"] * 60),
            "mark_reviewed": True,
        },
    )
    assert over_limit.status_code == 200
    over_edu = next(a for a in over_limit.json()["answers"] if a["id"] == edu["id"])
    assert over_edu["draft_status"] == "BLOCKED"
    assert any("word limit" in e.lower() for e in over_edu["validation_errors"])

    # 16. Valid truthful edits resolve every question cleanly
    valid_edu_text = (
        "Pursuing B.Tech in CSE (AI & ML) at Kalasalingam Academy of Research and Education, graduating 2029."
    )
    assert (
        client.put(
            f"/api/v1/preparations/{prep_id}/answers/{edu['id']}",
            json={"answer": valid_edu_text, "mark_reviewed": True},
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/preparations/{prep_id}/answers/{avail['id']}",
            json={"answer": "Available May 2027 to July 2027 (12 weeks remote).", "mark_reviewed": True},
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/preparations/{prep_id}/answers/{legal['id']}",
            json={
                "answer": "Indian citizen; authorized for remote work from India, international onsite requires visa sponsorship.",
                "mark_reviewed": True,
            },
        ).status_code
        == 200
    )
    ready_res = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{custom['id']}",
        json={
            "answer": "Attention Is All You Need and recent LLM agent tool-use papers.",
            "mark_reviewed": True,
        },
    )
    assert ready_res.status_code == 200
    assert ready_res.json()["preparation_status"] == "READY_FOR_APPROVAL"

    # 18. User approves preparation -> APPROVED_FOR_PREPARATION WITHOUT triggering submission
    approved = client.post(
        f"/api/v1/preparations/{prep_id}/review",
        json={"approve_for_preparation": True, "review_notes": "All facts verified personally."},
    )
    assert approved.status_code == 200
    app_body = approved.json()
    assert app_body["preparation_status"] == "APPROVED_FOR_PREPARATION"
    assert app_body["approved_for_preparation_at"] is not None
    assert app_body["status"] == "PREPARED"
    assert app_body["submission_enabled"] is False

    # Confirm in PostgreSQL that submitted_at is STILL None!
    db_app = db_session.scalar(select(Application).where(Application.id == prep_id))
    assert db_app is not None
    assert db_app.submitted_at is None
    assert db_app.status == "PREPARED"
    assert db_app.preparation_status == "APPROVED_FOR_PREPARATION"

    # 19. Audit logs exist for create, drafts, answer edit, and review
    actions = {
        row.action
        for row in db_session.scalars(select(AuditLog)).all()
    }
    assert {
        "preparation.create",
        "preparation.questions_extracted",
        "preparation.drafts_generated",
        "preparation.answer_edit",
        "preparation.review",
    }.issubset(actions)
