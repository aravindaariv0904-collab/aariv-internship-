"""Phase 6B — Zero-disk-trace in-memory decrypted PDF upload manager for Playwright.

Decrypts the approved encrypted `.pdf.enc` resume strictly into memory, verifies its
SHA-256 hash matches PostgreSQL `resume.file_hash`, and supplies the buffer directly
to Playwright `set_input_files` so decrypted PDF bytes never touch temporary disk storage.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from playwright.sync_api import Page

from app.models.profile import Resume
from app.services.resume_service import read_decrypted_resume_bytes


def upload_resume_to_input(page: Page, *, field_selector: str, resume: Resume) -> str:
    """Verify SHA-256 and upload decrypted resume strictly via in-memory Playwright file payload."""
    raw_pdf = read_decrypted_resume_bytes(resume)
    actual_hash = hashlib.sha256(raw_pdf).hexdigest()
    if actual_hash != resume.file_hash:
        raise ValueError(
            "Decrypted resume SHA-256 does not match stored database file_hash; aborting upload."
        )

    safe_name = Path(resume.original_filename).name
    if not safe_name.lower().endswith(".pdf"):
        safe_name = "resume.pdf"

    page.locator(field_selector).set_input_files(
        {
            "name": safe_name,
            "mimeType": "application/pdf",
            "buffer": raw_pdf,
        }
    )
    return actual_hash
