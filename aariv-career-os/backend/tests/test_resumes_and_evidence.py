"""Phase 5 tests (1-11): Secure Resume Library, PyMuPDF extraction, security checks, and Evidence Registry."""

from __future__ import annotations

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.governance import AuditLog


def _make_text_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_encrypted_pdf(text: str = "Secret resume text") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner123",
        user_pw="user123",
    )
    doc.close()
    return data


def _make_scanned_empty_pdf() -> bytes:
    """Create a structurally valid PDF page with vector drawing only and zero text layer."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200))
    data = doc.tobytes()
    doc.close()
    return data


def _register_user(client: TestClient, email: str) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!2026", "full_name": "Aravind"},
    )
    assert res.status_code == 201


def test_valid_pdf_upload_extraction_privacy_and_duplicate_detection(
    client: TestClient, db_session: Session
) -> None:
    _register_user(client, "resume1@example.com")

    pdf_bytes = _make_text_pdf(
        [
            ("Aravind — B.Tech CSE AI & ML\n"
            "Kalasalingam Academy of Research and Education\n"
            "Skills: Python, C++, FastAPI, Machine Learning, Generative AI, LLMs\n"
            "Project: Built AARIV Career OS autonomous internship platform with PostgreSQL\n"
            "Certification: DeepLearning.AI Generative AI with LLMs"),
            ("Page 2 — Technical Achievements & Open Source Contributions\n"
            "Developed modular LangGraph multi-agent orchestration pipelines and Playwright tests."),
        ]
    )

    upload = client.post(
        "/api/v1/resumes",
        files={"file": ("aravind_resume.pdf", pdf_bytes, "application/pdf")},
        data={"label": "Primary SWE & AI Resume"},
    )
    assert upload.status_code == 201
    body = upload.json()
    assert body["duplicate_detected"] is False
    resume = body["resume"]
    assert resume["version"] == 1
    assert resume["is_active"] is True
    assert resume["page_count"] == 2
    assert resume["extraction_status"] == "EXTRACTED"
    assert resume["extraction_quality"] in {"MEDIUM", "HIGH"}
    assert len(resume["pages"]) == 2
    assert resume["pages"][0]["page_number"] == 1
    assert resume["pages"][1]["page_number"] == 2
    # Security: internal storage file_path MUST NEVER be exposed in API response
    assert "file_path" not in resume

    # Duplicate upload detection (same SHA-256 hash)
    dup = client.post(
        "/api/v1/resumes",
        files={"file": ("copy_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup.status_code == 201
    assert dup.json()["duplicate_detected"] is True
    assert dup.json()["resume"]["id"] == resume["id"]

    # Audit log created and NEVER logs extracted personal resume text
    logs = db_session.scalars(select(AuditLog).where(AuditLog.action == "resume.upload")).all()
    assert len(logs) == 1
    assert "Kalasalingam" not in str(logs[0].details)

    # Evidence provenance check: profile USER_CONFIRMED vs RESUME_EXTRACTED with page numbers
    ev_res = client.get("/api/v1/evidence")
    assert ev_res.status_code == 200
    evidence = ev_res.json()
    profile_confirmed = [
        e for e in evidence if e["source_type"] == "profile" and e["verification_status"] == "USER_CONFIRMED"
    ]
    resume_extracted = [e for e in evidence if e["source_type"] == "resume"]
    assert len(profile_confirmed) >= 1
    assert len(resume_extracted) >= 2
    # Resume-extracted claims must NEVER be auto-promoted to USER_CONFIRMED
    assert all(e["verification_status"] == "RESUME_EXTRACTED" for e in resume_extracted)
    assert any("page_1" in (e["source_field_or_page"] or "") for e in resume_extracted)
    assert any("page_2" in (e["source_field_or_page"] or "") for e in resume_extracted)


def test_invalid_extension_path_traversal_mime_spoofing_oversized_corrupted_and_encrypted(
    client: TestClient,
) -> None:
    _register_user(client, "resumesec@example.com")

    # 2. Invalid file extension
    bad_ext = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.docx", b"not a pdf", "application/pdf")},
    )
    assert bad_ext.status_code == 400

    # Path traversal attempt rejected
    traversal = client.post(
        "/api/v1/resumes",
        files={"file": ("../../etc/passwd.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert traversal.status_code == 400

    # 3. MIME-type spoofing (HTML/script bytes pretending to be application/pdf)
    spoofed = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")},
    )
    assert spoofed.status_code == 400
    assert "signature" in spoofed.json()["detail"].lower()

    # Wrong declared MIME type
    wrong_mime = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.pdf", _make_text_pdf(["Hello"]), "text/plain")},
    )
    assert wrong_mime.status_code == 400

    # 4. Oversized file rejected with 413
    max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
    oversized = client.post(
        "/api/v1/resumes",
        files={"file": ("huge.pdf", b"%PDF-1.4\n" + (b"0" * (max_bytes + 64)), "application/pdf")},
    )
    assert oversized.status_code == 413

    # 5. Corrupted PDF rejected cleanly
    corrupted = client.post(
        "/api/v1/resumes",
        files={"file": ("broken.pdf", b"%PDF-1.4\ncorrupted_binary_garbage_%%%$$$", "application/pdf")},
    )
    assert corrupted.status_code == 400
    assert "corrupted" in corrupted.json()["detail"].lower()

    # 6. Encrypted PDF rejected cleanly
    encrypted = client.post(
        "/api/v1/resumes",
        files={"file": ("locked.pdf", _make_encrypted_pdf(), "application/pdf")},
    )
    assert encrypted.status_code == 400
    assert "encrypted" in encrypted.json()["detail"].lower()


def test_scanned_pdf_marked_incomplete_and_version_selection_replace_delete(
    client: TestClient,
) -> None:
    _register_user(client, "resumev@example.com")

    # 7. Scanned PDF with zero extractable text is marked INCOMPLETE_SCANNED
    scanned_up = client.post(
        "/api/v1/resumes",
        files={"file": ("scanned.pdf", _make_scanned_empty_pdf(), "application/pdf")},
        data={"label": "Scanned Copy"},
    )
    assert scanned_up.status_code == 201
    r1 = scanned_up.json()["resume"]
    assert r1["extraction_status"] == "INCOMPLETE_SCANNED"
    assert r1["extraction_quality"] == "EMPTY_SCANNED"
    assert r1["page_count"] == 1

    # 10. Upload second version (text PDF) & activate v2
    text_pdf = _make_text_pdf(["Aravind — Python & C++ AI/ML Software Engineering Intern Resume"])
    v2_up = client.post(
        "/api/v1/resumes",
        files={"file": ("v2.pdf", text_pdf, "application/pdf")},
        data={"label": "Clean Text Resume"},
    )
    assert v2_up.status_code == 201
    r2 = v2_up.json()["resume"]
    assert r2["version"] == 2
    assert r2["is_active"] is False

    act = client.post(f"/api/v1/resumes/{r2['id']}/activate", json={"approved": True})
    assert act.status_code == 200
    assert act.json()["is_active"] is True
    assert act.json()["approved"] is True

    # Replace v1 with a text PDF
    repl = client.put(
        f"/api/v1/resumes/{r1['id']}/replace",
        files={
            "file": (
                "replaced.pdf",
                _make_text_pdf(["Replaced resume with clean Python and FastAPI text."]),
                "application/pdf",
            )
        },
    )
    assert repl.status_code == 200
    assert repl.json()["extraction_status"] == "EXTRACTED"
    assert repl.json()["version"] == 3

    # Delete r1 cleanly
    assert client.delete(f"/api/v1/resumes/{r1['id']}").status_code == 200
    remaining = client.get("/api/v1/resumes").json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == r2["id"]


def test_unauthorized_cross_user_document_access_blocked(client: TestClient) -> None:
    # User A uploads a resume
    _register_user(client, "user_a@example.com")
    up = client.post(
        "/api/v1/resumes",
        files={"file": ("a_resume.pdf", _make_text_pdf(["User A Private Resume"]), "application/pdf")},
    )
    assert up.status_code == 201
    resume_a_id = up.json()["resume"]["id"]

    # Logout User A, register User B
    assert client.post("/api/v1/auth/logout").status_code == 200
    _register_user(client, "user_b@example.com")

    # 9. User B must NOT be able to view, extract, activate, replace, or delete User A's document
    assert client.get(f"/api/v1/resumes/{resume_a_id}").status_code == 404
    assert client.post(f"/api/v1/resumes/{resume_a_id}/extract").status_code == 404
    assert client.post(f"/api/v1/resumes/{resume_a_id}/activate", json={}).status_code == 404
    assert client.delete(f"/api/v1/resumes/{resume_a_id}").status_code == 404
