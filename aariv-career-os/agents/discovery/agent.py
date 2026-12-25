"""Agent 1 — Opportunity Discovery Agent (typed I/O, untrusted-input sanitization, provenance)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.common.schemas import DiscoveredCandidate, DiscoveryInput, DiscoveryOutput
from agents.discovery.connectors import (
    build_safe_fixture_candidates,
    fetch_public_ats_source,
)
from app.models.opportunity import OpportunitySource


def run_discovery_agent(db: Session, payload: DiscoveryInput) -> DiscoveryOutput:
    """Discover internship candidates strictly from safe fixtures or registered official sources."""
    if payload.mode == "fixture_safe":
        candidates = build_safe_fixture_candidates()[: payload.max_items]
        warnings = sum(1 for c in candidates if c.prompt_injection_flags)
        return DiscoveryOutput(
            candidates=candidates,
            sources_checked=1,
            prompt_injection_warnings=warnings,
            notes=[
                "Executed in fixture_safe mode: all candidates are clearly marked is_sample=True."
            ],
        )

    sources = list(
        db.scalars(
            select(OpportunitySource).where(OpportunitySource.active.is_(True))
        ).all()
    )
    if not sources:
        return DiscoveryOutput(
            candidates=[],
            sources_checked=0,
            prompt_injection_warnings=0,
            notes=[
                "No active official sources registered. Add Greenhouse/Lever/official sources in Opportunities first."
            ],
        )

    all_candidates: list[DiscoveredCandidate] = []
    notes: list[str] = []
    for src in sources:
        remaining = payload.max_items - len(all_candidates)
        if remaining <= 0:
            break
        try:
            found, note = fetch_public_ats_source(
                src, timeout_seconds=payload.timeout_seconds, max_items=remaining
            )
            all_candidates.extend(found)
            notes.append(note)
        except (OSError, ValueError, RuntimeError) as exc:
            notes.append(f"Source '{src.name}' unavailable ({type(exc).__name__}); skipped safely.")

    warnings = sum(1 for c in all_candidates if c.prompt_injection_flags)
    return DiscoveryOutput(
        candidates=all_candidates,
        sources_checked=len(sources),
        prompt_injection_warnings=warnings,
        notes=notes,
    )
