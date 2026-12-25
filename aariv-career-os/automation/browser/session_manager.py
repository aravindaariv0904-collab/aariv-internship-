"""Phase 6B — Recoverable browser session checkpoint manager."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.governance import AutomationJob

BrowserStep = Literal[
    "INITIALIZED",
    "PAGE_LOADED",
    "FORM_INSPECTED",
    "FIELDS_MAPPED",
    "RESUME_UPLOADED",
    "SUBMIT_ATTEMPTED",
    "VERIFIED",
    "HANDOFF_REQUIRED",
    "FAILED",
]


class BrowserSessionCheckpoint(BaseModel):
    step: BrowserStep = "INITIALIZED"
    portal_url: str = ""
    mapped_fields: dict[str, str] = Field(default_factory=dict)
    resume_sha256_uploaded: str | None = None
    submit_clicked: bool = False
    confirmation_reference: str | None = None
    last_error: str | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def save_browser_checkpoint(
    db: Session, job: AutomationJob, checkpoint: BrowserSessionCheckpoint
) -> None:
    checkpoint.updated_at = datetime.now(UTC)
    summary = dict(job.summary or {})
    summary["browser_checkpoint"] = checkpoint.model_dump(mode="json")
    job.summary = summary
    db.add(job)
    db.commit()


def load_browser_checkpoint(job: AutomationJob) -> BrowserSessionCheckpoint | None:
    raw = (job.summary or {}).get("browser_checkpoint")
    if not raw:
        return None
    return BrowserSessionCheckpoint.model_validate(raw)
