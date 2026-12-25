"""Isolated PyMuPDF PDF extraction worker with resource limits and wall-clock timeout.

Runs inside a spawned subprocess so malformed or adversarial PDFs cannot crash or stall
the FastAPI API worker.
"""

from __future__ import annotations

import multiprocessing
import queue
import re
import resource
from typing import Any

import pymupdf

CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\ufeff]")
MAX_PDF_PAGES = 20
PDF_EXTRACTION_TIMEOUT_SECONDS = 10.0


def _subprocess_extract(raw_bytes: bytes, max_pages: int, out_queue: multiprocessing.Queue) -> None:
    """Child process entrypoint: applies CPU time limit and parses PDF with PyMuPDF."""
    try:
        # Limit child CPU time (seconds) to protect host from decompression / rendering bombs
        resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    except (ValueError, OSError):
        pass

    try:
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception:  # noqa: BLE001
        out_queue.put({"ok": False, "error_type": "CORRUPTED", "detail": "Corrupted or unreadable PDF document."})
        return

    try:
        if doc.is_encrypted or doc.needs_pass:
            out_queue.put(
                {
                    "ok": False,
                    "error_type": "ENCRYPTED",
                    "detail": (
                        "Encrypted or password-protected PDF detected. "
                        "Please upload an unlocked PDF resume."
                    ),
                }
            )
            return

        page_count = doc.page_count
        if page_count == 0:
            out_queue.put({"ok": False, "error_type": "EMPTY_DOC", "detail": "PDF contains zero pages."})
            return
        if page_count > max_pages:
            out_queue.put(
                {
                    "ok": False,
                    "error_type": "TOO_MANY_PAGES",
                    "detail": f"PDF exceeds maximum supported resume length of {max_pages} pages.",
                }
            )
            return

        pages: list[dict[str, Any]] = []
        full_chunks: list[str] = []
        total_chars = 0

        for idx in range(page_count):
            page = doc.load_page(idx)
            raw_text = page.get_text("text") or ""
            clean_text = CONTROL_CHAR_RE.sub("", raw_text).strip()
            char_count = len(clean_text)
            total_chars += char_count
            pages.append(
                {
                    "page_number": idx + 1,
                    "char_count": char_count,
                    "text": clean_text,
                }
            )
            if clean_text:
                full_chunks.append(clean_text)

        raw_meta = doc.metadata or {}
        safe_meta = {
            "page_count": page_count,
            "format": str(raw_meta.get("format") or "PDF"),
            "title": str(raw_meta.get("title") or "")[:200],
            "creator": str(raw_meta.get("creator") or "")[:200],
            "producer": str(raw_meta.get("producer") or "")[:200],
            "total_characters": total_chars,
        }

        if total_chars == 0:
            extraction_status = "INCOMPLETE_SCANNED"
            extraction_quality = "EMPTY_SCANNED"
            extraction_error = (
                "No extractable text found (likely a scanned image PDF). "
                "Upload a text-based PDF or enable optional OCR in a future phase."
            )
        elif total_chars < 100:
            extraction_status = "EXTRACTED"
            extraction_quality = "LOW"
            extraction_error = (
                "Very limited text extracted (<100 chars). Verify the PDF is not partially scanned."
            )
        elif total_chars < 400:
            extraction_status = "EXTRACTED"
            extraction_quality = "MEDIUM"
            extraction_error = None
        else:
            extraction_status = "EXTRACTED"
            extraction_quality = "HIGH"
            extraction_error = None

        out_queue.put(
            {
                "ok": True,
                "result": {
                    "page_count": page_count,
                    "pages": pages,
                    "extracted_text": "\n\n".join(full_chunks),
                    "pdf_metadata": safe_meta,
                    "extraction_status": extraction_status,
                    "extraction_quality": extraction_quality,
                    "extraction_error": extraction_error,
                },
            }
        )
    finally:
        doc.close()


def extract_pdf_isolated(
    raw_bytes: bytes,
    *,
    timeout_seconds: float = PDF_EXTRACTION_TIMEOUT_SECONDS,
    max_pages: int = MAX_PDF_PAGES,
) -> dict[str, Any]:
    """Run PyMuPDF extraction in a spawned child process with strict timeout and termination."""
    ctx = multiprocessing.get_context("spawn")
    out_queue: multiprocessing.Queue = ctx.Queue(maxsize=1)
    proc = ctx.Process(
        target=_subprocess_extract,
        args=(raw_bytes, max_pages, out_queue),
        daemon=True,
    )
    proc.start()
    try:
        payload = out_queue.get(timeout=timeout_seconds)
    except queue.Empty:
        proc.terminate()
        proc.join(timeout=2)
        if proc.is_alive():
            proc.kill()
        return {
            "ok": False,
            "error_type": "TIMEOUT",
            "detail": f"PDF parser exceeded safety timeout ({timeout_seconds}s) and was terminated.",
        }
    finally:
        proc.join(timeout=2)
        if proc.is_alive():
            proc.kill()
    return payload
