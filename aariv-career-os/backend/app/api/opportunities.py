"""Opportunity Sources and Opportunities API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.opportunity import (
    OpportunityCreate,
    OpportunityIngestResponse,
    OpportunityListResponse,
    OpportunityResponse,
    OpportunitySourceCreate,
    OpportunitySourceResponse,
    OpportunityVerifyRequest,
)
from app.services.opportunity_service import (
    create_source,
    delete_opportunity,
    delete_source,
    get_opportunity_detail,
    ingest_opportunity,
    list_sources,
    search_opportunities,
    seed_clearly_labeled_sample_opportunities,
    verify_opportunity,
)

router = APIRouter(tags=["opportunities"])


def _correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


# --- Official Source Registry ---


@router.get("/sources", response_model=list[OpportunitySourceResponse])
def get_sources(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OpportunitySourceResponse]:
    return [OpportunitySourceResponse.model_validate(s) for s in list_sources(db)]


@router.post("/sources", response_model=OpportunitySourceResponse, status_code=status.HTTP_201_CREATED)
def add_source(
    payload: OpportunitySourceCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunitySourceResponse:
    source = create_source(db, user=user, payload=payload, correlation_id=_correlation_id(request))
    return OpportunitySourceResponse.model_validate(source)


@router.delete("/sources/{source_id}", response_model=MessageResponse)
def remove_source(
    source_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    delete_source(db, user=user, source_id=source_id, correlation_id=_correlation_id(request))
    return MessageResponse(message="Opportunity source removed.")


# --- Opportunities CRUD, Search, Verification, Deduplication ---


@router.get("/opportunities", response_model=OpportunityListResponse)
def list_opportunities(
    q: str | None = Query(default=None),
    work_mode: str | None = Query(default=None),
    paid_only: bool = Query(default=False),
    international_only: bool = Query(default=False),
    government_only: bool = Query(default=False),
    authenticity_status: str | None = Query(default=None),
    funding_status: str | None = Query(default=None),
    domain: str | None = Query(default=None),
    employer: str | None = Query(default=None),
    include_samples: bool = Query(default=True),
    sort_by: str = Query(default="discovered_at"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityListResponse:
    items = search_opportunities(
        db,
        user=user,
        q=q,
        work_mode=work_mode,
        paid_only=paid_only,
        international_only=international_only,
        government_only=government_only,
        authenticity_status=authenticity_status,
        funding_status=funding_status,
        domain=domain,
        employer=employer,
        include_samples=include_samples,
        sort_by=sort_by,
    )
    return OpportunityListResponse(total=len(items), items=items)


@router.post(
    "/opportunities",
    response_model=OpportunityIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_or_merge_opportunity(
    payload: OpportunityCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityIngestResponse:
    opp, merged = ingest_opportunity(
        db, user=user, payload=payload, correlation_id=_correlation_id(request)
    )
    detail = get_opportunity_detail(db, user=user, opportunity_id=opp.id)
    return OpportunityIngestResponse(
        opportunity=detail,
        duplicate_merged=merged,
        message=(
            "Duplicate listing detected and merged while preserving source provenance."
            if merged
            else "Opportunity recorded with deterministic authenticity verification."
        ),
    )


@router.post("/opportunities/seed-samples", response_model=OpportunityListResponse)
def seed_sample_opportunities(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityListResponse:
    items = seed_clearly_labeled_sample_opportunities(
        db, user=user, correlation_id=_correlation_id(request)
    )
    return OpportunityListResponse(total=len(items), items=items)


@router.get("/opportunities/{opportunity_id}", response_model=OpportunityResponse)
def read_opportunity(
    opportunity_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityResponse:
    return get_opportunity_detail(db, user=user, opportunity_id=opportunity_id)


@router.post("/opportunities/{opportunity_id}/verify", response_model=OpportunityResponse)
def reverify_opportunity(
    opportunity_id: uuid.UUID,
    payload: OpportunityVerifyRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OpportunityResponse:
    return verify_opportunity(
        db,
        user=user,
        opportunity_id=opportunity_id,
        payload=payload,
        correlation_id=_correlation_id(request),
    )


@router.delete("/opportunities/{opportunity_id}", response_model=MessageResponse)
def remove_opportunity(
    opportunity_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    delete_opportunity(
        db, user=user, opportunity_id=opportunity_id, correlation_id=_correlation_id(request)
    )
    return MessageResponse(message="Opportunity removed.")
