# AARIV Career OS — System Architecture

## 1. High-Level Layers

```text
Next.js Dashboard (React + TypeScript + Tailwind CSS)
        │  HttpOnly Session Cookie (/api/v1/* via same-origin proxy)
        ▼
FastAPI Backend (Python 3.12 + Pydantic v2 + SQLAlchemy 2.0)
  ├── Security Middleware (Headers, Rate Limit, Session Auth, Audit Logger)
  ├── Core Domain Services (Profile, Opportunities, Eligibility, Funding, Policy)
  ├── LangGraph Orchestrator (agents/ — narrowly scoped typed agents)
  └── Playwright Automation Engine (automation/ — modular portal adapters)
        │
        ├── PostgreSQL 16 + pgvector (Persistent state, audit trail, embeddings)
        ├── Private Object / File Storage (Uploaded resumes & confirmation artifacts)
        ├── Gmail API (OAuth 2.0, read-only default)
        └── Firebase Cloud Messaging (Android push notifications)
```

## 2. Deterministic vs. AI Boundaries

| Responsibility | Execution Engine |
|---|---|
| Authentication, RBAC, session invalidation | Deterministic Python (FastAPI + PostgreSQL) |
| Eligibility evaluation (`PASS`/`FAIL`/`UNKNOWN`) | Deterministic Python rule engine |
| Funding math & `net_financial_benefit` | Deterministic Python decimal arithmetic |
| Duplicate application prevention | PostgreSQL unique constraint + idempotency keys |
| Auto-submission gate (`can_auto_submit`) | Deterministic Policy Service (LLM cannot bypass) |
| Semantic JD parsing & evidence-grounded drafting | Optional small free-tier LLM with strict Pydantic schemas |

## 3. Free-Tier Cloud Deployment Strategy

- **Frontend:** Vercel Hobby / Cloudflare Pages (free static/SSR tier, no credit card required).
- **Backend:** Render / Koyeb / Fly / Railway free-tier container or Cloud Run free tier (stateless FastAPI app; all state persisted in PostgreSQL).
- **Database:** Neon / Supabase free-tier PostgreSQL with `pgvector` support.
- **Scheduled Discovery:** GitHub Actions cron or free external cron pinging an authenticated worker endpoint, with PostgreSQL `automation_jobs` recording `scheduled_at`, `started_at`, `completed_at`, `retry_count`, and `error_code`.
- **Browser Automation:** On-demand worker execution (never relying on an always-on paid browser fleet); missed/interrupted runs recover safely via idempotency keys and database state.
- **Notifications:** Firebase Cloud Messaging (free).

## 4. Module Boundaries

- `frontend/`: UI, forms, API client, TypeScript types. Never holds raw secrets or OAuth tokens.
- `backend/`: HTTP API, auth, business services, repositories, SQLAlchemy models, tests.
- `agents/`: LangGraph graphs & typed Pydantic agent nodes. Calls backend policy/audit services; never bypasses authorization.
- `automation/`: Playwright browser/session management, portal adapters (`base`, `greenhouse`, `lever`, `workday`, `generic`), form validator, submission verifier.
- `database/`: Alembic configuration, versioned migrations, SQL extension setup, sample seed scripts.
- `infrastructure/`: Deployment manifests, health/quota monitoring scripts, security configs.
