# AARIV Career OS

**Personal Autonomous AI Internship Discovery, Application & Career Management Platform**

AARIV Career OS is an isolated, cloud-first, free-tier career operations platform designed to discover legitimate internships, verify employer authenticity, deterministically evaluate eligibility and funding, prepare evidence-backed applications, submit qualifying applications under explicit policy gates, track recruiter communication, and notify the user.

## Architecture Overview

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS (`frontend/`)
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic (`backend/`)
- **Database:** PostgreSQL 16 + `pgvector` (`database/`)
- **Multi-Agent Orchestration:** LangGraph (`agents/`)
- **Browser Automation:** Playwright with modular portal adapters (`automation/`)
- **Infrastructure & Monitoring:** Free-tier deployment configs and health tracking (`infrastructure/`)

## Key Principles

1. **Deterministic Control:** Eligibility (`PASS`/`FAIL`/`UNKNOWN`), funding math, duplicate prevention, and auto-submission authorization are governed by deterministic Python code—never overridden by an LLM.
2. **Evidence & Integrity:** No fabricated skills, experience, or CGPA. Unverified actions are never reported as successful.
3. **Security First:** Argon2id password hashing, HttpOnly server-tracked sessions, authenticated encryption for external OAuth tokens, prompt-injection boundaries, and immutable-style audit logs.
4. **Zero-Cost Cloud Constraint:** Designed for free-tier cloud hosting with transparent job monitoring, safe recovery from service sleep/interruption, and local development parity.

## Quick Start (Local Development)

### 1. Start PostgreSQL (pgvector)
```bash
docker compose up -d postgres
```

### 2. Configure Environment
```bash
cp .env.example .env
# Edit .env with local secrets if desired
```

### 3. Run Backend & Migrations
```bash
cd backend
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"
alembic -c ../database/alembic.ini upgrade head
uvicorn app.main:app --reload --port 8000
```

### 4. Run Frontend
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Documentation

- [Product Requirements (PRD)](docs/PRD.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Security Model](docs/SECURITY_MODEL.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
