# AARIV Career OS — Operations Runbook

## 1. Health & Readiness Monitoring

| Endpoint | Auth | Purpose | Safe for Public Uptime Ping? |
|---|---|---|---|
| `GET /api/v1/health/live` | Public | FastAPI process liveness (no DB query) | Yes |
| `GET /api/v1/health/ready` | Public | PostgreSQL + `pgvector` check (`alembic_revision` hidden in `production`) | Yes |
| `GET /api/v1/system/readiness-audit` | Authenticated | Full 11-check live readiness audit (`PASS` / `WARNING` / `NOT_CONFIGURED` / `NOT_TESTED` / `FAIL` / `BLOCKED`) | No (owner session required) |

## 2. Structured Logging Policy

- HTTP access logs (`aariv.http`) emit single-line JSON with: `timestamp`, `correlation_id`, `method`, `path`, `status_code`, `duration_ms`.
- **Never logged:** passwords, session cookies, `Authorization` headers, OAuth tokens, raw FCM tokens, resume text, or recruiter email bodies.
- Unhandled exceptions return `HTTP 500` with `{"detail": "An unexpected internal error occurred.", "correlation_id": "..."}` — match `correlation_id` in server logs to diagnose without exposing stack traces to clients.

## 3. Common Failure Modes & Recovery

| Failure | Observable Behavior | Operator Recovery |
|---|---|---|
| **Database Unavailable** | `/health/ready` returns `503 Database connectivity check failed.` | Check Neon/Docker Postgres status; verify `DATABASE_URL`; `pool_pre_ping=True` auto-recovers connections once DB returns. |
| **Gmail OAuth Token Expired** | `GET /integrations/gmail/status` shows `TOKEN_EXPIRED`; sync returns `401`. | Reconnect read-only Gmail in **Recruiter Inbox**. |
| **Gmail Quota / API Unavailable** | Sync returns HTTP error; existing DB messages remain intact. | Retry after backoff; never auto-sends or drops stored recruiter records. |
| **FCM Push Failure / Unregistered Device** | Notification saved in PostgreSQL with `FAILED` + `last_delivery_error`; `404 UNREGISTERED` auto-deactivates stale device. | Click **Retry Push** (up to 5 attempts) or re-register Android Chrome PWA token in **Notifications**. |
| **Browser Automation Failure / CAPTCHA / MFA** | Stops immediately, saves checkpoint, hands off to human. | Review in dashboard; real employer portals remain disabled (`REAL_PORTAL_DISABLED`). |
| **AI Agent Timeout / Retry Exhaustion** | Job marked `FAILED` in `automation_jobs` with last completed checkpoint stage. | Click **Resume from Checkpoint** in **Automation Center** after transient issue resolves. |

## 4. Routine Maintenance Schedule

- **Daily:** Automated encrypted backup (`infrastructure/backup/backup_postgres.sh`).
- **Weekly:** Isolated restore test (`infrastructure/backup/restore_verify.sh`) + review **Security & Settings → Production Readiness Audit** and `audit_logs`.
- **Quarterly:** Confirm CGPA / academic profile freshness; rotate `SESSION_SECRET_KEY` and `ENCRYPTION_MASTER_KEY` per `docs/DISASTER_RECOVERY.md`.
