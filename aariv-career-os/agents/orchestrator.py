"""Central LangGraph Multi-Agent Orchestrator for Phase 4.

Coordinates Discovery -> Authenticity -> Eligibility -> Funding -> Policy/Audit
with typed Pydantic contracts, bounded retries, wall-clock timeouts, idempotency,
LangGraph MemorySaver checkpointing, and durable PostgreSQL checkpoint persistence
so interrupted/failed jobs can resume safely from the last completed stage.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from agents.audit.agent import run_audit_agent
from agents.common.resilience import AgentExecutionError, run_with_retry_and_timeout
from agents.common.schemas import (
    AgentStage,
    AgentStepTrace,
    AuditAgentInput,
    DiscoveredCandidate,
    DiscoveryInput,
    DiscoveryMode,
    EligibilityAgentInput,
    EligibilityAgentItem,
    FundingAgentInput,
    FundingAgentItem,
    PipelineCheckpoint,
    VerificationInput,
    VerifiedOpportunityItem,
)
from agents.discovery.agent import run_discovery_agent
from agents.eligibility.agent import run_eligibility_agent
from agents.funding.agent import run_funding_agent
from agents.verification.agent import run_verification_agent
from app.models.governance import AuthorizationPolicy, AutomationJob
from app.models.opportunity import Opportunity
from app.models.user import User
from app.services.audit_service import record_audit_event

STAGE_ORDER: list[AgentStage] = [
    "discovery",
    "verification",
    "eligibility",
    "funding",
    "audit",
]


class OrchestratorGraphState(TypedDict, total=False):
    job_id: str
    mode: DiscoveryMode
    max_items: int
    require_confirmed_cgpa: bool
    checkpoint: dict[str, Any]
    audit_output: dict[str, Any]
    failed: bool
    error_code: str | None
    error_message: str | None


def _stage_already_done(checkpoint: PipelineCheckpoint, stage: AgentStage) -> bool:
    if checkpoint.last_completed_stage is None:
        return False
    return STAGE_ORDER.index(stage) <= STAGE_ORDER.index(checkpoint.last_completed_stage)


def _persist_job_checkpoint(
    db: Session,
    job: AutomationJob,
    checkpoint: PipelineCheckpoint,
    *,
    extra_summary: dict[str, Any] | None = None,
) -> None:
    summary = dict(job.summary or {})
    summary["checkpoint"] = checkpoint.model_dump(mode="json")
    if extra_summary:
        summary.update(extra_summary)
    job.summary = summary
    db.add(job)
    db.commit()


def _check_policy_allows_run(db: Session, user: User, *, respect_pause_gate: bool) -> bool:
    if not respect_pause_gate:
        return True
    policy = db.scalar(
        select(AuthorizationPolicy)
        .where(AuthorizationPolicy.user_id == user.id, AuthorizationPolicy.active.is_(True))
        .order_by(desc(AuthorizationPolicy.policy_version))
    )
    return bool(policy and policy.automation_enabled)


def execute_discovery_workflow(
    db: Session,
    *,
    user: User,
    mode: DiscoveryMode = "fixture_safe",
    max_items: int = 10,
    require_confirmed_cgpa: bool = False,
    idempotency_key: str | None = None,
    max_retries: int = 2,
    timeout_seconds: float = 15.0,
    respect_pause_gate: bool = True,
    correlation_id: str | None = None,
    existing_job: AutomationJob | None = None,
    stage_hooks: dict[str, Callable[[int], None]] | None = None,
) -> AutomationJob:
    """Run or resume the LangGraph Discovery -> Audit workflow with PostgreSQL checkpoints."""
    corr_id = correlation_id or str(uuid.uuid4())
    hooks = stage_hooks or {}

    # 1. Idempotency check on new job creation
    if existing_job is None and idempotency_key:
        prior_jobs = db.scalars(
            select(AutomationJob)
            .where(AutomationJob.user_id == user.id)
            .order_by(desc(AutomationJob.scheduled_at))
            .limit(50)
        ).all()
        for pj in prior_jobs:
            if (pj.summary or {}).get("idempotency_key") == idempotency_key:
                return pj

    # 2. Respect user's pause kill switch
    if not _check_policy_allows_run(db, user, respect_pause_gate=respect_pause_gate):
        job = existing_job or AutomationJob(
            user_id=user.id,
            job_type="DISCOVERY",
            status="PAUSED",
            scheduled_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
            error_code="AUTOMATION_PAUSED_BY_POLICY",
            summary={
                "idempotency_key": idempotency_key,
                "mode": mode,
                "message": "Run blocked because global automation is paused in Authorization Policy.",
                "auto_submit_disabled": True,
            },
        )
        if existing_job is not None:
            job.status = "PAUSED"
            job.error_code = "AUTOMATION_PAUSED_BY_POLICY"
        db.add(job)
        db.flush()
        record_audit_event(
            db,
            action="orchestrator.blocked_paused",
            resource_type="automation_job",
            resource_id=str(job.id),
            outcome="BLOCKED",
            actor_type="agent",
            actor_id="langgraph_orchestrator",
            user_id=user.id,
            details={"mode": mode, "idempotency_key": idempotency_key},
            correlation_id=corr_id,
        )
        db.commit()
        db.refresh(job)
        return job

    # 3. Create or resume AutomationJob record
    now = datetime.now(UTC)
    if existing_job is not None:
        job = existing_job
        job.status = "RETRYING"
        job.retry_count = (job.retry_count or 0) + 1
        job.error_code = None
        if job.started_at is None:
            job.started_at = now
        raw_cp = (job.summary or {}).get("checkpoint")
        checkpoint = PipelineCheckpoint.model_validate(raw_cp) if raw_cp else PipelineCheckpoint()
    else:
        checkpoint = PipelineCheckpoint()
        job = AutomationJob(
            user_id=user.id,
            job_type="DISCOVERY",
            status="RUNNING",
            scheduled_at=now,
            started_at=now,
            retry_count=0,
            summary={
                "idempotency_key": idempotency_key,
                "mode": mode,
                "max_items": max_items,
                "require_confirmed_cgpa": require_confirmed_cgpa,
                "auto_submit_disabled": True,
                "checkpoint": checkpoint.model_dump(mode="json"),
            },
        )
        db.add(job)
        db.commit()
        db.refresh(job)

    # 4. Define LangGraph nodes wrapping each typed agent with retry + timeout + checkpointing
    def discovery_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        cp = PipelineCheckpoint.model_validate(state["checkpoint"])
        if _stage_already_done(cp, "discovery"):
            cp.traces.append(
                AgentStepTrace(
                    stage="discovery",
                    agent_name="DiscoveryAgent",
                    status="SKIPPED_FROM_CHECKPOINT",
                    summary={"recovered_candidates": len(cp.discovered_candidates)},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json")}

        def _exec(attempt: int):
            if "discovery" in hooks:
                hooks["discovery"](attempt)
            return run_discovery_agent(
                db,
                DiscoveryInput(
                    mode=state["mode"],
                    max_items=state["max_items"],
                    timeout_seconds=timeout_seconds,
                ),
            )

        try:
            out, attempts, duration_ms = run_with_retry_and_timeout(
                _exec,
                stage="discovery",
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
            cp.discovered_candidates = [c.model_dump(mode="json") for c in out.candidates]
            cp.prompt_injection_warnings += out.prompt_injection_warnings
            cp.last_completed_stage = "discovery"
            cp.traces.append(
                AgentStepTrace(
                    stage="discovery",
                    agent_name="DiscoveryAgent",
                    status="COMPLETED",
                    attempts=attempts,
                    duration_ms=duration_ms,
                    summary={
                        "candidates": len(out.candidates),
                        "sources_checked": out.sources_checked,
                        "prompt_injection_warnings": out.prompt_injection_warnings,
                        "notes": out.notes,
                    },
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json"), "failed": False}
        except AgentExecutionError as err:
            cp.traces.append(
                AgentStepTrace(
                    stage="discovery",
                    agent_name="DiscoveryAgent",
                    status="FAILED",
                    attempts=err.attempts,
                    error_code=err.error_code,
                    summary={"message": err.message},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {
                **state,
                "checkpoint": cp.model_dump(mode="json"),
                "failed": True,
                "error_code": err.error_code,
                "error_message": err.message,
            }

    def verification_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        if state.get("failed"):
            return state
        cp = PipelineCheckpoint.model_validate(state["checkpoint"])
        if _stage_already_done(cp, "verification"):
            cp.traces.append(
                AgentStepTrace(
                    stage="verification",
                    agent_name="AuthenticityAgent",
                    status="SKIPPED_FROM_CHECKPOINT",
                    summary={"recovered_verified_items": len(cp.verified_items)},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json")}

        candidates = [DiscoveredCandidate.model_validate(c) for c in cp.discovered_candidates]

        def _exec(attempt: int):
            if "verification" in hooks:
                hooks["verification"](attempt)
            return run_verification_agent(
                db,
                user=user,
                payload=VerificationInput(candidates=candidates),
                correlation_id=corr_id,
            )

        try:
            out, attempts, duration_ms = run_with_retry_and_timeout(
                _exec,
                stage="verification",
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
            cp.verified_items = [v.model_dump(mode="json") for v in out.items]
            cp.last_completed_stage = "verification"
            cp.traces.append(
                AgentStepTrace(
                    stage="verification",
                    agent_name="AuthenticityAgent",
                    status="COMPLETED",
                    attempts=attempts,
                    duration_ms=duration_ms,
                    summary={
                        "verified": out.verified_count,
                        "unverified": out.unverified_count,
                        "rejected_or_suspicious": out.rejected_or_suspicious_count,
                        "merged_duplicates": out.merged_duplicates_count,
                    },
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json"), "failed": False}
        except AgentExecutionError as err:
            cp.traces.append(
                AgentStepTrace(
                    stage="verification",
                    agent_name="AuthenticityAgent",
                    status="FAILED",
                    attempts=err.attempts,
                    error_code=err.error_code,
                    summary={"message": err.message},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {
                **state,
                "checkpoint": cp.model_dump(mode="json"),
                "failed": True,
                "error_code": err.error_code,
                "error_message": err.message,
            }

    def eligibility_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        if state.get("failed"):
            return state
        cp = PipelineCheckpoint.model_validate(state["checkpoint"])
        if _stage_already_done(cp, "eligibility"):
            cp.traces.append(
                AgentStepTrace(
                    stage="eligibility",
                    agent_name="EligibilityAgent",
                    status="SKIPPED_FROM_CHECKPOINT",
                    summary={"recovered_eligibility_items": len(cp.eligibility_items)},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json")}

        verified = [VerifiedOpportunityItem.model_validate(v) for v in cp.verified_items]
        opp_ids = [v.opportunity_id for v in verified]

        def _exec(attempt: int):
            if "eligibility" in hooks:
                hooks["eligibility"](attempt)
            return run_eligibility_agent(
                db,
                user=user,
                payload=EligibilityAgentInput(
                    opportunity_ids=opp_ids,
                    require_confirmed_cgpa=state["require_confirmed_cgpa"],
                ),
                correlation_id=corr_id,
            )

        try:
            out, attempts, duration_ms = run_with_retry_and_timeout(
                _exec,
                stage="eligibility",
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
            cp.eligibility_items = [e.model_dump(mode="json") for e in out.items]
            cp.last_completed_stage = "eligibility"
            cp.traces.append(
                AgentStepTrace(
                    stage="eligibility",
                    agent_name="EligibilityAgent",
                    status="COMPLETED",
                    attempts=attempts,
                    duration_ms=duration_ms,
                    summary={
                        "pass": out.pass_count,
                        "fail": out.fail_count,
                        "unknown": out.unknown_count,
                    },
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json"), "failed": False}
        except AgentExecutionError as err:
            cp.traces.append(
                AgentStepTrace(
                    stage="eligibility",
                    agent_name="EligibilityAgent",
                    status="FAILED",
                    attempts=err.attempts,
                    error_code=err.error_code,
                    summary={"message": err.message},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {
                **state,
                "checkpoint": cp.model_dump(mode="json"),
                "failed": True,
                "error_code": err.error_code,
                "error_message": err.message,
            }

    def funding_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        if state.get("failed"):
            return state
        cp = PipelineCheckpoint.model_validate(state["checkpoint"])
        if _stage_already_done(cp, "funding"):
            cp.traces.append(
                AgentStepTrace(
                    stage="funding",
                    agent_name="FundingAgent",
                    status="SKIPPED_FROM_CHECKPOINT",
                    summary={"recovered_funding_items": len(cp.funding_items)},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json")}

        verified = [VerifiedOpportunityItem.model_validate(v) for v in cp.verified_items]
        opp_ids = [v.opportunity_id for v in verified]

        def _exec(attempt: int):
            if "funding" in hooks:
                hooks["funding"](attempt)
            return run_funding_agent(
                db,
                user=user,
                payload=FundingAgentInput(opportunity_ids=opp_ids),
                correlation_id=corr_id,
            )

        try:
            out, attempts, duration_ms = run_with_retry_and_timeout(
                _exec,
                stage="funding",
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
            cp.funding_items = [f.model_dump(mode="json") for f in out.items]
            cp.last_completed_stage = "funding"
            cp.traces.append(
                AgentStepTrace(
                    stage="funding",
                    agent_name="FundingAgent",
                    status="COMPLETED",
                    attempts=attempts,
                    duration_ms=duration_ms,
                    summary={
                        "auto_submit_eligible": out.auto_submit_eligible_count,
                        "approval_required": out.approval_required_count,
                        "excluded": out.excluded_count,
                    },
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {**state, "checkpoint": cp.model_dump(mode="json"), "failed": False}
        except AgentExecutionError as err:
            cp.traces.append(
                AgentStepTrace(
                    stage="funding",
                    agent_name="FundingAgent",
                    status="FAILED",
                    attempts=err.attempts,
                    error_code=err.error_code,
                    summary={"message": err.message},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {
                **state,
                "checkpoint": cp.model_dump(mode="json"),
                "failed": True,
                "error_code": err.error_code,
                "error_message": err.message,
            }

    def audit_node(state: OrchestratorGraphState) -> OrchestratorGraphState:
        if state.get("failed"):
            return state
        cp = PipelineCheckpoint.model_validate(state["checkpoint"])

        verified = [VerifiedOpportunityItem.model_validate(v) for v in cp.verified_items]
        elig = [EligibilityAgentItem.model_validate(e) for e in cp.eligibility_items]
        fund = [FundingAgentItem.model_validate(f) for f in cp.funding_items]

        def _exec(attempt: int):
            if "audit" in hooks:
                hooks["audit"](attempt)
            return run_audit_agent(
                db,
                user=user,
                payload=AuditAgentInput(
                    job_id=job.id,
                    verified_items=verified,
                    eligibility_items=elig,
                    funding_items=fund,
                ),
                correlation_id=corr_id,
            )

        try:
            out, attempts, duration_ms = run_with_retry_and_timeout(
                _exec,
                stage="audit",
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
            cp.last_completed_stage = "audit"
            cp.traces.append(
                AgentStepTrace(
                    stage="audit",
                    agent_name="PolicyAuditAgent",
                    status="COMPLETED",
                    attempts=attempts,
                    duration_ms=duration_ms,
                    summary={
                        "recommendations_count": len(out.recommendations),
                        "auto_submit_disabled_verified": out.auto_submit_disabled_verified,
                        "external_outreach_disabled_verified": out.external_outreach_disabled_verified,
                    },
                )
            )
            _persist_job_checkpoint(
                db,
                job,
                cp,
                extra_summary={"audit_output": out.model_dump(mode="json")},
            )
            return {
                **state,
                "checkpoint": cp.model_dump(mode="json"),
                "audit_output": out.model_dump(mode="json"),
                "failed": False,
            }
        except AgentExecutionError as err:
            cp.traces.append(
                AgentStepTrace(
                    stage="audit",
                    agent_name="PolicyAuditAgent",
                    status="FAILED",
                    attempts=err.attempts,
                    error_code=err.error_code,
                    summary={"message": err.message},
                )
            )
            _persist_job_checkpoint(db, job, cp)
            return {
                **state,
                "checkpoint": cp.model_dump(mode="json"),
                "failed": True,
                "error_code": err.error_code,
                "error_message": err.message,
            }

    # 5. Build and execute LangGraph StateGraph with MemorySaver checkpointer
    graph_builder = StateGraph(OrchestratorGraphState)
    graph_builder.add_node("discovery", discovery_node)
    graph_builder.add_node("verification", verification_node)
    graph_builder.add_node("eligibility", eligibility_node)
    graph_builder.add_node("funding", funding_node)
    graph_builder.add_node("audit", audit_node)

    graph_builder.set_entry_point("discovery")
    graph_builder.add_edge("discovery", "verification")
    graph_builder.add_edge("verification", "eligibility")
    graph_builder.add_edge("eligibility", "funding")
    graph_builder.add_edge("funding", "audit")
    graph_builder.add_edge("audit", END)

    checkpointer = MemorySaver()
    compiled_graph = graph_builder.compile(checkpointer=checkpointer)

    final_state = compiled_graph.invoke(
        {
            "job_id": str(job.id),
            "mode": mode,
            "max_items": max_items,
            "require_confirmed_cgpa": require_confirmed_cgpa,
            "checkpoint": checkpoint.model_dump(mode="json"),
            "failed": False,
            "error_code": None,
            "error_message": None,
        },
        config={"configurable": {"thread_id": str(job.id)}},
    )

    if final_state.get("failed"):
        job.status = "FAILED"
        job.error_code = final_state.get("error_code") or "ORCHESTRATOR_ERROR"
        summary = dict(job.summary or {})
        summary["error_message"] = final_state.get("error_message")
        job.summary = summary
    else:
        job.status = "COMPLETED"
        job.completed_at = datetime.now(UTC)
        job.error_code = None

    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def analyze_existing_opportunity_workflow(
    db: Session,
    *,
    user: User,
    opportunity: Opportunity,
    require_confirmed_cgpa: bool = False,
    correlation_id: str | None = None,
) -> AutomationJob:
    """Run Eligibility -> Funding -> Policy/Audit on an already ingested opportunity."""
    corr_id = correlation_id or str(uuid.uuid4())
    cp = PipelineCheckpoint(
        last_completed_stage="verification",
        verified_items=[
            VerifiedOpportunityItem(
                opportunity_id=opportunity.id,
                employer_name=opportunity.employer_name,
                title=opportunity.title,
                authenticity_status=opportunity.authenticity_status,
                application_url_verified=opportunity.application_url_verified,
                duplicate_merged=False,
                prompt_injection_flags=list(
                    (opportunity.raw_metadata or {}).get("prompt_injection_flags") or []
                ),
            ).model_dump(mode="json")
        ],
    )
    job = AutomationJob(
        user_id=user.id,
        job_type="OPPORTUNITY_ANALYSIS",
        status="RUNNING",
        scheduled_at=datetime.now(UTC),
        started_at=datetime.now(UTC),
        summary={
            "mode": "single_opportunity",
            "opportunity_id": str(opportunity.id),
            "auto_submit_disabled": True,
            "checkpoint": cp.model_dump(mode="json"),
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    return execute_discovery_workflow(
        db,
        user=user,
        mode="fixture_safe",
        require_confirmed_cgpa=require_confirmed_cgpa,
        respect_pause_gate=False,  # User-initiated explicit analysis of a single record
        correlation_id=corr_id,
        existing_job=job,
    )
