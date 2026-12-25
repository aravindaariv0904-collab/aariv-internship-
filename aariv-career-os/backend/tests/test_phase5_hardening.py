"""Pre-Phase-6 Hardening Tests covering all 4 security & lifecycle checks:
1. Encrypted-at-rest document storage, 0o700/0o600 permissions, and secure file deletion.
2. Isolated PyMuPDF subprocess parser (page cap & timeout).
3. Evidence ID ownership, deleted-resume, and MISSING-evidence rejection.
4. Approval invalidation when resume, answer, or opportunity changes.
"""

from __future__ import annotations

import stat
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import Resume
from app.services.resume_service import read_decrypted_resume_bytes


def _make_pdf(text: str, *, num_pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"{text} (Page {i + 1})", fontsize=11)
    raw = doc.tobytes()
    doc.close()
    return raw


def _reg(client: TestClient, email: str) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2026", "full_name": "Aravind"},
    )
    assert res.status_code == 201


def test_encrypted_at_rest_storage_permissions_and_secure_delete(
    client: TestClient, db_session: Session
) -> None:
    _reg(client, "enc@example.com")
    secret_marker = "CONFIDENTIAL_ARAVIND_RESUME_TOKEN_9942"
    pdf_bytes = _make_pdf(secret_marker)

    up = client.post(
        "/api/v1/resumes",
        files={"file": ("private.pdf", pdf_bytes, "application/pdf")},
        data={"label": "Encrypted Resume"},
    )
    assert up.status_code == 201
    resume_id = up.json()["resume"]["id"]

    db_resume = db_session.scalar(select(Resume).where(Resume.id == resume_id))
    assert db_resume is not None
    stored_path = Path(db_resume.file_path)
    assert stored_path.exists()
    assert stored_path.name.endswith(".pdf.enc")

    # Verify strict 0o700 parent dir & 0o600 file permissions
    dir_mode = stat.S_IMODE(stored_path.parent.stat().st_mode)
    file_mode = stat.S_IMODE(stored_path.stat().st_mode)
    assert dir_mode == 0o700
    assert file_mode == 0o600

    # Verify file on disk is actually encrypted (no %PDF- header, no plaintext marker)
    on_disk = stored_path.read_bytes()
    assert not on_disk.startswith(b"%PDF-")
    assert secret_marker.encode("utf-8") not in on_disk

    # Authorized internal decryption recovers exact original PDF bytes
    assert read_decrypted_resume_bytes(db_resume) == pdf_bytes

    # Deletion removes file from disk cleanly
    assert client.delete(f"/api/v1/resumes/{resume_id}").status_code == 200
    assert not stored_path.exists()


def test_isolated_pdf_parser_rejects_excessive_page_count(client: TestClient) -> None:
    _reg(client, "pages@example.com")
    huge_pages_pdf = _make_pdf("Resume content", num_pages=25)
    res = client.post(
        "/api/v1/resumes",
        files={"file": ("too_long.pdf", huge_pages_pdf, "application/pdf")},
    )
    assert res.status_code == 400
    assert "maximum supported resume length" in res.json()["detail"].lower()


def test_evidence_validation_blocks_cross_user_deleted_resume_and_missing_evidence(
    client: TestClient,
) -> None:
    # User A creates an evidence item
    _reg(client, "ev_user_a@example.com")
    ev_a = client.get("/api/v1/evidence").json()
    user_a_evidence_id = ev_a[0]["id"]
    assert client.post("/api/v1/auth/logout").status_code == 200

    # User B registers, uploads a resume, creates a preparation
    _reg(client, "ev_user_b@example.com")
    up_b = client.post(
        "/api/v1/resumes",
        files={"file": ("b.pdf", _make_pdf("Python C++ FastAPI project"), "application/pdf")},
    )
    assert up_b.status_code == 201
    resume_b_id = up_b.json()["resume"]["id"]

    ev_b = client.get("/api/v1/evidence").json()
    resume_ev_id = next(e["id"] for e in ev_b if e["source_type"] == "resume")
    missing_ev_id = next(e["id"] for e in ev_b if e["verification_status"] == "MISSING")

    seeded = client.post("/api/v1/opportunities/seed-samples").json()["items"]
    hf_id = next(i for i in seeded if "HuggingFace" in i["employer_name"])["id"]
    prep = client.post(
        "/api/v1/preparations",
        json={
            "opportunity_id": hf_id,
            "resume_id": resume_b_id,
            "questions": [
                {
                    "question": "List your technical background.",
                    "question_type": "short_text",
                    "is_required": True,
                }
            ],
        },
    ).json()
    prep_id = prep["id"]
    ans_id = prep["answers"][0]["id"]

    # 1. Cross-user evidence ID -> BLOCKED
    cross_res = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{ans_id}",
        json={
            "answer": "Python and C++ development.",
            "supporting_evidence_ids": [user_a_evidence_id],
            "mark_reviewed": True,
        },
    )
    assert cross_res.status_code == 200
    assert cross_res.json()["answers"][0]["draft_status"] == "BLOCKED"

    # 2. MISSING evidence ID -> BLOCKED
    miss_res = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{ans_id}",
        json={
            "answer": "Available this summer.",
            "supporting_evidence_ids": [missing_ev_id],
            "mark_reviewed": True,
        },
    )
    assert miss_res.status_code == 200
    assert miss_res.json()["answers"][0]["draft_status"] == "BLOCKED"

    # 3. Deleted resume evidence ID -> BLOCKED after resume deletion
    assert client.delete(f"/api/v1/resumes/{resume_b_id}").status_code == 200
    del_res = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{ans_id}",
        json={
            "answer": "Python C++ FastAPI project.",
            "supporting_evidence_ids": [resume_ev_id],
            "mark_reviewed": True,
        },
    )
    assert del_res.status_code == 200
    assert del_res.json()["answers"][0]["draft_status"] == "BLOCKED"


def test_approval_invalidated_on_resume_replace_answer_edit_and_opportunity_update(
    client: TestClient,
) -> None:
    _reg(client, "approval_inv@example.com")
    up = client.post(
        "/api/v1/resumes",
        files={"file": ("v1.pdf", _make_pdf("Aravind Python C++ B.Tech CSE"), "application/pdf")},
    )
    assert up.status_code == 201
    resume_id = up.json()["resume"]["id"]
    assert client.post(f"/api/v1/resumes/{resume_id}/activate", json={"approved": True}).status_code == 200

    opp_payload = {
        "employer_name": "Anthropic",
        "title": "AI Safety Engineering Intern",
        "description": "Work on Python LLM safety tooling.",
        "official_url": "https://www.anthropic.com/careers",
        "application_url": "https://boards.greenhouse.io/anthropic/jobs/999",
        "location": "Remote",
        "country": "USA",
        "work_mode": "remote",
        "stipend_amount": "4000.00",
        "stipend_currency": "USD",
    }
    opp_id = client.post("/api/v1/opportunities", json=opp_payload).json()["opportunity"]["id"]

    prep = client.post(
        "/api/v1/preparations",
        json={
            "opportunity_id": opp_id,
            "resume_id": resume_id,
            "questions": [
                {
                    "question": "Summarize your degree and university.",
                    "question_type": "education_experience",
                    "is_required": True,
                }
            ],
        },
    ).json()
    prep_id = prep["id"]
    ans_id = prep["answers"][0]["id"]

    assert client.post(f"/api/v1/preparations/{prep_id}/draft").status_code == 200
    app_ok = client.post(
        f"/api/v1/preparations/{prep_id}/review",
        json={"approve_for_preparation": True},
    )
    assert app_ok.status_code == 200
    assert app_ok.json()["preparation_status"] == "APPROVED_FOR_PREPARATION"

    # 1. Replacing the attached resume MUST invalidate approval
    repl = client.put(
        f"/api/v1/resumes/{resume_id}/replace",
        files={"file": ("v2.pdf", _make_pdf("Aravind Updated Resume v2"), "application/pdf")},
    )
    assert repl.status_code == 200
    after_repl = client.get(f"/api/v1/preparations/{prep_id}").json()
    assert after_repl["approved_for_preparation_at"] is None
    assert after_repl["preparation_status"] == "NEEDS_REVIEW"

    # Re-approve
    assert (
        client.post(
            f"/api/v1/preparations/{prep_id}/review",
            json={"approve_for_preparation": True},
        ).json()["preparation_status"]
        == "APPROVED_FOR_PREPARATION"
    )

    # 2. Editing an answer MUST invalidate approval
    after_edit = client.put(
        f"/api/v1/preparations/{prep_id}/answers/{ans_id}",
        json={"answer": "Pursuing B.Tech in CSE at Kalasalingam Academy, graduating 2029.", "mark_reviewed": True},
    ).json()
    assert after_edit["approved_for_preparation_at"] is None
    assert after_edit["preparation_status"] == "READY_FOR_APPROVAL"

    # Re-approve
    assert (
        client.post(
            f"/api/v1/preparations/{prep_id}/review",
            json={"approve_for_preparation": True},
        ).json()["preparation_status"]
        == "APPROVED_FOR_PREPARATION"
    )

    # 3. Updating/merging opportunity details MUST invalidate approval
    opp_payload["description"] = (
        "Updated requirements: Work on Python LLM safety tooling and distributed evaluation systems."
    )
    assert client.post("/api/v1/opportunities", json=opp_payload).status_code == 201
    after_opp_upd = client.get(f"/api/v1/preparations/{prep_id}").json()
    assert after_opp_upd["approved_for_preparation_at"] is None
    assert after_opp_upd["preparation_status"] == "NEEDS_REVIEW"
