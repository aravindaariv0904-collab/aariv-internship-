# AARIV Career OS — Agent Workflows & Orchestration Boundaries (Phase 4)

## 1. Strict Authority Separation

LangGraph (`agents/orchestrator.py`) coordinates multi-agent execution, state checkpointing, retries, and failure recovery. It **never** duplicates or overrides the deterministic Python authority engines built in Phases 2 and 3:

| Stage | Agent | Delegates Strictly To | Authority Boundary |
|---|---|---|---|
| 1 | `DiscoveryAgent` (`agents/discovery/agent.py`) | Safe read-only public ATS JSON connectors (`Greenhouse`/`Lever`) or clearly labeled `fixture_safe` samples | Sanitizes all untrusted input, quarantines prompt injections, preserves verbatim requirement snippets & `source_url` |
| 2 | `AuthenticityAgent` (`agents/verification/agent.py`) | Phase 2 `opportunity_service.ingest_opportunity` | Deduplicates & verifies employer/ATS domains; preserves `alternate_sources` |
| 3 | `EligibilityAgent` (`agents/eligibility/agent.py`) | Phase 3 `eligibility_engine.run_and_persist_eligibility_assessment` | Deterministic `PASS`/`FAIL`/`UNKNOWN`; never promotes `UNKNOWN` to `PASS` |
| 4 | `FundingAgent` (`agents/funding/agent.py`) | Phase 3 `funding_engine.run_and_persist_funding_assessment` | Exact Decimal math; enforces Priority 1–6 and unpaid government/AICTE exclusion |
| 5 | `PolicyAuditAgent` (`agents/audit/agent.py`) | `audit_service.record_audit_event` | Advisory classification only; verifies `submission_triggered=False` & `external_outreach_disabled_verified=True` |

## 2. Typed Contracts & Untrusted Input Defense

- Every node accepts and returns validated Pydantic v2 schemas (`agents/common/schemas.py`).
- External HTML, job descriptions, and feed fields pass through `sanitize_untrusted_text` (`agents/common/sanitization.py`) before parsing.
- Detected prompt-injection patterns (`ignore previous instructions`, `override policy`, `force eligibility PASS`, `auto-submit`, system-role spoofing, credential exfiltration) are redacted and recorded in `audit_logs` (`agent.prompt_injection_quarantined`).

## 3. Resilience, Checkpointing & Free-Tier Recovery

- Each node runs inside `run_with_retry_and_timeout` (`agents/common/resilience.py`) with configurable `max_retries` and wall-clock `timeout_seconds`.
- LangGraph compiles with `MemorySaver` (`thread_id = str(job.id)`), and after every stage a durable `PipelineCheckpoint` is persisted to PostgreSQL (`automation_jobs.summary["checkpoint"]`).
- If a free-tier worker sleeps, times out, or fails mid-run, `POST /api/v1/automation/runs/{job_id}/resume` reloads the checkpoint from PostgreSQL, skips completed stages (`SKIPPED_FROM_CHECKPOINT`), and finishes only the remaining stages.
- `idempotency_key` deduplicates repeated discovery triggers cleanly.
- If the user's `AuthorizationPolicy.automation_enabled` is `False`, discovery orchestration aborts immediately with `status="PAUSED"` and `error_code="AUTOMATION_PAUSED_BY_POLICY"`.

## 4. Disabled Capabilities (By Design in Phase 4)

- Automatic application submission: **DISABLED** (Phase 6)
- Recruiter email / Gmail outreach: **DISABLED** (Phase 7)
- External account credential access: **DISABLED**
