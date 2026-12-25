"""Phase 4 Automation & LangGraph Orchestration API endpoints."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.governance import AutomationJob
from app.models.opportunity import Opportunity
from app.models.user import User
from app.schemas.automation import (
    AnalyzeOpportunityRequest,
    AutomationJobResponse,
    DiscoveryRunRequest,
)

# Ensure top-level `agents/` package is importable regardless of uvicorn cwd
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from agents.orchestrator import (
    analyze_existing_opportunity_workflow,
    execute_discovery_workflow,
)

router = APIRouter(prefix="/automation", tags=["automation"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


@router.get("/jobs", response_model=list[AutomationJobResponse])
def list_automation_jobs(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AutomationJobResponse]:
    jobs = db.scalars(
        select(AutomationJob)
        .where(AutomationJob.user_id == user.id)
        .order_by(desc(AutomationJob.scheduled_at))
        .limit(limit)
    ).all()
    return [AutomationJobResponse.model_validate(j) for j in jobs]


@router.get("/jobs/{job_id}", response_model=AutomationJobResponse)
def get_automation_job(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationJobResponse:
    job = db.scalar(
        select(AutomationJob).where(
            AutomationJob.id == job_id, AutomationJob.user_id == user.id
        )
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Automation job not found."
        )
    return AutomationJobResponse.model_validate(job)


@router.post("/runs/discovery", response_model=AutomationJobResponse)
def trigger_discovery_run(
    payload: DiscoveryRunRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationJobResponse:
    """Execute the LangGraph Discovery -> Authenticity -> Eligibility -> Funding -> Audit graph.

    Respects the user's global automation pause kill switch. Auto-submission remains disabled.
    """
    job = execute_discovery_workflow(
        db,
        user=user,
        mode=payload.mode,
        max_items=payload.max_items,
        require_confirmed_cgpa=payload.require_confirmed_cgpa,
        idempotency_key=payload.idempotency_key,
        max_retries=payload.max_retries,
        timeout_seconds=payload.timeout_seconds,
        respect_pause_gate=True,
        correlation_id=_correlation_id(request),
    )
    return AutomationJobResponse.model_validate(job)


@router.post("/runs/{job_id}/resume", response_model=AutomationJobResponse)
def resume_automation_job(
    job_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationJobResponse:
    """Resume a FAILED, PAUSED, or interrupted job from its saved PostgreSQL checkpoint."""
    job = db.scalar(
        select(AutomationJob).where(
            AutomationJob.id == job_id, AutomationJob.user_id == user.id
        )
    )
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Automation job not found."
        )
    if job.status == "COMPLETED":
        return AutomationJobResponse.model_validate(job)

    summary = job.summary or {}
    mode = summary.get("mode", "fixture_safe")
    if mode not in {"fixture_safe", "registered_sources"}:
        mode = "fixture_safe"

    resumed = execute_discovery_workflow(
        db,
        user=user,
        mode=mode,
        max_items=int(summary.get("max_items", 10)),
        require_confirmed_cgpa=bool(summary.get("require_confirmed_cgpa", False)),
        respect_pause_gate=True,
        correlation_id=_correlation_id(request),
        existing_job=job,
    )
    return AutomationJobResponse.model_validate(resumed)


@router.post("/analyze/{opportunity_id}", response_model=AutomationJobResponse)
def analyze_single_opportunity(
    opportunity_id: uuid.UUID,
    request: Request,
    payload: AnalyzeOpportunityRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationJobResponse:
    opp = db.scalar(
        select(Opportunity)
        .options(selectinload(Opportunity.requirements))
        .where(Opportunity.id == opportunity_id)
    )
    if not opp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found."
        )

    req = payload or AnalyzeOpportunityRequest()
    job = analyze_existing_opportunity_workflow(
        db,
        user=user,
        opportunity=opp,
        require_confirmed_cgpa=req.require_confirmed_cgpa,
        correlation_id=_correlation_id(request),
    )
    return AutomationJobResponse.model_validate(job)
