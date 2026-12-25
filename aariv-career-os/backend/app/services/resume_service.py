"""Secure private Resume Library storage and isolated PyMuPDF extraction service.

Security invariants:
- Rejects unsupported extensions, MIME spoofing, invalid PDF signatures, oversized files,
  and path traversal attempts.
- Encrypts uploaded PDFs at rest with Fernet authenticated encryption (ENCRYPTION_MASTER_KEY)
  inside 0o700 private directories with 0o600 file permissions and zero public URLs.
- Runs PyMuPDF parsing inside a spawned isolated subprocess with CPU limit, page cap, and timeout.
- Overwrites encrypted files with zero bytes before deletion.
- Invalidates linked APPROVED_FOR_PREPARATION packages whenever a resume is replaced or deleted.
- Never logs extracted PII and never sends resumes to external APIs or LLMs.
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, get_settings
from app.core.crypto import decrypt_bytes, encrypt_bytes
from app.models.application import Application, ApplicationEvent
from app.models.profile import Resume
from app.models.user import User
from app.schemas.preparation import ExtractedPageSummary, ResumeDetailResponse
from app.services.audit_service import record_audit_event
from app.services.pdf_isolated_extractor import (
    MAX_PDF_PAGES,
    PDF_EXTRACTION_TIMEOUT_SECONDS,
    extract_pdf_isolated,
)

PDF_MAGIC_HEADER = b"%PDF-"
ALLOWED_MIME_TYPES = {"application/pdf"}
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _storage_root() -> Path:
    configured = Path(get_settings().document_storage_dir)
    if not configured.is_absolute():
        configured = (PROJECT_ROOT / configured).resolve()
    configured.mkdir(parents=True, exist_ok=True)
    os.chmod(configured, 0o700)
    return configured


def sanitize_original_filename(raw_filename: str | None) -> str:
    """Prevent path traversal and unsafe filenames."""
    if not raw_filename or "\x00" in raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename provided.",
        )
    if ".." in raw_filename or "/" in raw_filename or "\\" in raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsafe filename containing path traversal characters is rejected.",
        )
    cleaned = SAFE_FILENAME_RE.sub("_", raw_filename.strip()).strip("._")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename must contain valid characters.",
        )
    return cleaned[:200]


def validate_pdf_upload(
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
) -> str:
    """Validate extension, declared MIME type, file size, and PDF magic signature."""
    safe_name = sanitize_original_filename(filename)

    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type: only PDF (.pdf) resumes are accepted.",
        )

    declared_mime = (content_type or "").split(";")[0].strip().lower()
    if declared_mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported MIME type '{declared_mime or 'missing'}': expected 'application/pdf'.",
        )

    max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {get_settings().max_upload_size_mb} MB.",
        )

    if not raw_bytes.startswith(PDF_MAGIC_HEADER):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File signature verification failed: uploaded file is not a valid PDF document.",
        )

    return safe_name


def extract_pdf_with_pymupdf(
    raw_bytes: bytes,
    *,
    timeout_seconds: float = PDF_EXTRACTION_TIMEOUT_SECONDS,
    max_pages: int = MAX_PDF_PAGES,
) -> dict:
    """Extract PDF safely inside an isolated subprocess with timeout and page limits."""
    outcome = extract_pdf_isolated(
        raw_bytes, timeout_seconds=timeout_seconds, max_pages=max_pages
    )
    if not outcome.get("ok"):
        err_type = outcome.get("error_type", "CORRUPTED")
        detail = str(outcome.get("detail") or "Corrupted or unreadable PDF document.")
        status_code = (
            status.HTTP_408_REQUEST_TIMEOUT
            if err_type == "TIMEOUT"
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=detail)
    return outcome["result"]


def _write_private_encrypted_pdf(user_id: uuid.UUID, raw_bytes: bytes) -> str:
    """Encrypt PDF bytes at rest with Fernet and write inside 0o700 dir with 0o600 mode."""
    root = _storage_root()
    user_dir = (root / str(user_id)).resolve()
    if root not in user_dir.parents and user_dir != root:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path.")
    user_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(user_dir, 0o700)

    target = (user_dir / f"{uuid.uuid4()}.pdf.enc").resolve()
    if user_dir not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage target."
        )

    encrypted_payload = encrypt_bytes(raw_bytes)
    target.write_bytes(encrypted_payload)
    os.chmod(target, 0o600)
    return str(target)


def read_decrypted_resume_bytes(resume: Resume) -> bytes:
    """Read and authenticate-decrypt a stored private resume PDF into memory."""
    root = _storage_root()
    target = Path(resume.file_path).resolve()
    if root not in target.parents or not target.exists() or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored resume file is unavailable on disk.",
        )
    stored = target.read_bytes()
    if target.name.endswith(".enc"):
        return decrypt_bytes(stored)
    return stored


def _delete_private_pdf(file_path: str) -> None:
    """Zero-overwrite and unlink a private resume file safely inside storage root."""
    root = _storage_root()
    target = Path(file_path).resolve()
    if root in target.parents and target.exists() and target.is_file():
        try:
            size = target.stat().st_size
            with target.open("r+b") as fh:
                fh.write(b"\x00" * size)
                fh.flush()
                os.fsync(fh.fileno())
        except OSError:
            pass
        target.unlink()


def _invalidate_approvals_for_resume(
    db: Session, *, user_id: uuid.UUID, resume_id: uuid.UUID, reason: str
) -> int:
    """Invalidate APPROVED_FOR_PREPARATION packages tied to a replaced/deleted resume."""
    linked_apps = list(
        db.scalars(
            select(Application).where(
                Application.user_id == user_id,
                Application.resume_id == resume_id,
                Application.approved_for_preparation_at.is_not(None),
            )
        ).all()
    )
    for app_rec in linked_apps:
        app_rec.approved_for_preparation_at = None
        app_rec.preparation_status = "NEEDS_REVIEW"
        checklist = dict(app_rec.review_checklist_json or {})
        checklist["approved_for_preparation"] = False
        checklist["approval_invalidated_reason"] = reason
        app_rec.review_checklist_json = checklist
        db.add(
            ApplicationEvent(
                application_id=app_rec.id,
                event_type="APPROVAL_INVALIDATED",
                event_details={"reason": reason, "resume_id": str(resume_id)},
            )
        )
    return len(linked_apps)


def serialize_resume_detail(resume: Resume) -> ResumeDetailResponse:
    pages = [
        ExtractedPageSummary(
            page_number=int(p.get("page_number", 1)),
            char_count=int(p.get("char_count", 0)),
            text_preview=str(p.get("text", ""))[:1200],
        )
        for p in (resume.extracted_pages_json or [])
    ]
    return ResumeDetailResponse(
        id=resume.id,
        label=resume.label,
        original_filename=resume.original_filename,
        file_hash=resume.file_hash,
        file_size_bytes=resume.file_size_bytes,
        mime_type=resume.mime_type,
        version=resume.version,
        is_active=resume.is_active,
        approved=resume.approved,
        page_count=resume.page_count,
        extraction_status=resume.extraction_status,
        extraction_quality=resume.extraction_quality,
        extraction_error=resume.extraction_error,
        pdf_metadata_json=resume.pdf_metadata_json or {},
        created_at=resume.created_at,
        updated_at=resume.updated_at,
        pages=pages,
    )


def upload_resume(
    db: Session,
    *,
    user: User,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
    label: str | None,
    correlation_id: str,
) -> tuple[Resume, bool]:
    safe_name = validate_pdf_upload(
        filename=filename, content_type=content_type, raw_bytes=raw_bytes
    )
    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    existing = db.scalar(
        select(Resume).where(Resume.user_id == user.id, Resume.file_hash == file_hash)
    )
    if existing:
        record_audit_event(
            db,
            action="resume.duplicate_detected",
            resource_type="resume",
            resource_id=str(existing.id),
            outcome="SUCCESS",
            actor_type="user",
            actor_id=str(user.id),
            user_id=user.id,
            details={"version": existing.version, "file_hash_prefix": file_hash[:12]},
            correlation_id=correlation_id,
        )
        db.commit()
        return existing, True

    extraction = extract_pdf_with_pymupdf(raw_bytes)
    private_path = _write_private_encrypted_pdf(user.id, raw_bytes)

    max_ver = (
        db.scalar(select(func.max(Resume.version)).where(Resume.user_id == user.id)) or 0
    )
    has_active = bool(
        db.scalar(select(Resume.id).where(Resume.user_id == user.id, Resume.is_active.is_(True)))
    )

    resume = Resume(
        user_id=user.id,
        label=(label.strip() if label and label.strip() else safe_name[:-4])[:160],
        original_filename=safe_name,
        file_path=private_path,
        file_hash=file_hash,
        file_size_bytes=len(raw_bytes),
        mime_type="application/pdf",
        extracted_text=extraction["extracted_text"],
        extracted_pages_json=extraction["pages"],
        pdf_metadata_json=extraction["pdf_metadata"],
        page_count=extraction["page_count"],
        extraction_status=extraction["extraction_status"],
        extraction_quality=extraction["extraction_quality"],
        extraction_error=extraction["extraction_error"],
        version=max_ver + 1,
        is_active=not has_active,
        approved=False,
    )
    db.add(resume)
    db.flush()

    record_audit_event(
        db,
        action="resume.upload",
        resource_type="resume",
        resource_id=str(resume.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "version": resume.version,
            "file_hash_prefix": file_hash[:12],
            "page_count": resume.page_count,
            "extraction_status": resume.extraction_status,
            "extraction_quality": resume.extraction_quality,
            "encrypted_at_rest": True,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(resume)
    return resume, False


def get_owned_resume(db: Session, *, user: User, resume_id: uuid.UUID) -> Resume:
    resume = db.scalar(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id)
    )
    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found."
        )
    return resume


def list_user_resumes(db: Session, *, user: User) -> list[Resume]:
    return list(
        db.scalars(
            select(Resume)
            .where(Resume.user_id == user.id)
            .order_by(desc(Resume.version))
        ).all()
    )


def reextract_resume(
    db: Session, *, user: User, resume_id: uuid.UUID, correlation_id: str
) -> Resume:
    resume = get_owned_resume(db, user=user, resume_id=resume_id)
    decrypted_bytes = read_decrypted_resume_bytes(resume)
    extraction = extract_pdf_with_pymupdf(decrypted_bytes)
    resume.extracted_text = extraction["extracted_text"]
    resume.extracted_pages_json = extraction["pages"]
    resume.pdf_metadata_json = extraction["pdf_metadata"]
    resume.page_count = extraction["page_count"]
    resume.extraction_status = extraction["extraction_status"]
    resume.extraction_quality = extraction["extraction_quality"]
    resume.extraction_error = extraction["extraction_error"]

    record_audit_event(
        db,
        action="resume.extract",
        resource_type="resume",
        resource_id=str(resume.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "version": resume.version,
            "extraction_status": resume.extraction_status,
            "page_count": resume.page_count,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(resume)
    return resume


def activate_resume(
    db: Session,
    *,
    user: User,
    resume_id: uuid.UUID,
    approved: bool | None,
    correlation_id: str,
) -> Resume:
    target = get_owned_resume(db, user=user, resume_id=resume_id)
    all_resumes = list_user_resumes(db, user=user)
    for item in all_resumes:
        item.is_active = item.id == target.id

    if approved is not None:
        target.approved = approved

    record_audit_event(
        db,
        action="resume.activate",
        resource_type="resume",
        resource_id=str(target.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"version": target.version, "approved": target.approved},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(target)
    return target


def replace_resume_file(
    db: Session,
    *,
    user: User,
    resume_id: uuid.UUID,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
    correlation_id: str,
) -> Resume:
    existing = get_owned_resume(db, user=user, resume_id=resume_id)
    safe_name = validate_pdf_upload(
        filename=filename, content_type=content_type, raw_bytes=raw_bytes
    )
    extraction = extract_pdf_with_pymupdf(raw_bytes)
    new_hash = hashlib.sha256(raw_bytes).hexdigest()
    new_path = _write_private_encrypted_pdf(user.id, raw_bytes)
    old_path = existing.file_path

    max_ver = (
        db.scalar(select(func.max(Resume.version)).where(Resume.user_id == user.id)) or 0
    )
    existing.original_filename = safe_name
    existing.file_path = new_path
    existing.file_hash = new_hash
    existing.file_size_bytes = len(raw_bytes)
    existing.extracted_text = extraction["extracted_text"]
    existing.extracted_pages_json = extraction["pages"]
    existing.pdf_metadata_json = extraction["pdf_metadata"]
    existing.page_count = extraction["page_count"]
    existing.extraction_status = extraction["extraction_status"]
    existing.extraction_quality = extraction["extraction_quality"]
    existing.extraction_error = extraction["extraction_error"]
    existing.version = max_ver + 1
    existing.approved = False

    invalidated = _invalidate_approvals_for_resume(
        db,
        user_id=user.id,
        resume_id=existing.id,
        reason=f"Attached resume replaced with v{existing.version}; re-approval required.",
    )

    record_audit_event(
        db,
        action="resume.replace",
        resource_type="resume",
        resource_id=str(existing.id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={
            "new_version": existing.version,
            "file_hash_prefix": new_hash[:12],
            "extraction_status": existing.extraction_status,
            "invalidated_preparations": invalidated,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    _delete_private_pdf(old_path)
    db.refresh(existing)
    return existing


def delete_resume(
    db: Session, *, user: User, resume_id: uuid.UUID, correlation_id: str
) -> None:
    target = get_owned_resume(db, user=user, resume_id=resume_id)
    old_path = target.file_path
    was_active = target.is_active
    version = target.version

    invalidated = _invalidate_approvals_for_resume(
        db,
        user_id=user.id,
        resume_id=target.id,
        reason=f"Attached resume v{version} was deleted; re-selection and approval required.",
    )

    db.delete(target)
    db.flush()

    if was_active:
        latest = db.scalar(
            select(Resume)
            .where(Resume.user_id == user.id)
            .order_by(desc(Resume.version))
            .limit(1)
        )
        if latest:
            latest.is_active = True

    record_audit_event(
        db,
        action="resume.delete",
        resource_type="resume",
        resource_id=str(resume_id),
        outcome="SUCCESS",
        actor_type="user",
        actor_id=str(user.id),
        user_id=user.id,
        details={"deleted_version": version, "invalidated_preparations": invalidated},
        correlation_id=correlation_id,
    )
    db.commit()
    _delete_private_pdf(old_path)
