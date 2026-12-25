# AARIV Career OS — Free-Tier Production Deployment Guide

**Deployment Status:** Deployment manifests implemented and locally verified; **not yet deployed to external cloud providers** (requires user cloud account creation & secret provisioning).

---

## 1. Free-Tier-First Architecture

```text
Android Chrome PWA / Desktop Browser (HTTPS)
        │  Same-Origin /api/v1/* proxy (HttpOnly Secure SameSite=Lax cookie)
        ▼
Vercel Hobby (Free) — Next.js 15 Frontend + PWA Manifest + FCM Service Worker
        │  HTTPS Backend Proxy
        ▼
Render Free Web Service (Docker) — Stateless FastAPI + LangGraph Backend
        │
        ├── Neon Free PostgreSQL 16 + pgvector (Persistent state, audit trail, embeddings)
        ├── Encrypted Private Document Storage (S3-compatible free tier e.g. Cloudflare R2 / Backblaze B2, or encrypted DB/external bucket — NEVER Render ephemeral disk!)
        ├── GitHub Actions Free Cron (Scheduled discovery & proactive deadline scans)
        ├── Gmail API (Read-Only OAuth 2.0 `gmail.readonly`; outbound sending disabled)
        └── Firebase Cloud Messaging (Free Spark Plan — Android PWA Push)
```

---

## 2. Provider Selection & Honest Free-Tier Limitations

| Layer | Recommended Free-Tier Provider | Free-Tier Limits & Caveats | Mitigation Built into AARIV Career OS |
|---|---|---|---|
| **Frontend** | Vercel Hobby (Free, no credit card) | Non-commercial personal use; serverless function timeouts | Next.js static prerendering (`15/15` routes) + PWA assets (`manifest.webmanifest`, `firebase-messaging-sw.js`) |
| **Backend API** | Render Free Web Service (`infrastructure/deployment/render.yaml`) | **Sleeps after 15 min idle** (30–60s cold start); **512 MB RAM**; **ephemeral filesystem** (wiped on redeploy/restart) | Stateless FastAPI (`1` worker, `<150 MB` RSS); persistent state in PostgreSQL; checkpointed LangGraph jobs recover safely after restart |
| **PostgreSQL + pgvector** | Neon Free Tier (or Supabase Free Tier) | Storage cap (`0.5 GB` Neon), compute-hour limits, auto-suspend after inactivity | `pool_pre_ping=True`, small pool (`pool_size=5`), encrypted `pg_dump` backups via `infrastructure/backup/backup_postgres.sh` |
| **Document Storage (Resumes)** | Cloudflare R2 / Backblaze B2 Free Tier (or persistent encrypted store) | **CRITICAL LIMITATION:** Local `./storage/documents` works in local dev/Docker, NOT on ephemeral free containers like Render Free! | Do NOT rely on Render Free local disk for permanent resume storage; configure external private object storage or persistent volume before production resume uploads |
| **Scheduled Jobs** | GitHub Actions Free Cron (2,000 min/month private; unlimited public) | Cron jitter (5–15 min delay); not guaranteed real-time | Idempotency keys + PostgreSQL `automation_jobs` tracking last successful run & retries |
| **Browser Automation (Playwright)** | On-demand local/CI worker (mock portals only) | Free 512 MB web containers cannot reliably run persistent Chromium fleets | Playwright remains **mock-portal-only** (`REAL_PORTAL_DISABLED`) and runs on-demand, never as an always-on paid worker |
| **Push Notifications** | Firebase Cloud Messaging (Free Spark Plan) | Best-effort delivery; browser/OS battery savers may delay background push | All notifications stored durably in PostgreSQL with delivery status & one-click retry |

---

## 3. Required Production Environment Variables

Configure via your hosting provider's secret manager (NEVER commit `.env`):

```env
APP_ENV=production
FRONTEND_URL=https://<your-frontend-domain>
BACKEND_URL=https://<your-api-domain>
CORS_ORIGINS=https://<your-frontend-domain>
ALLOWED_HOSTS=<your-api-domain>
DATABASE_URL=postgresql+psycopg://<user>:<strong-password>@<neon-host>/<db>?sslmode=require

SESSION_SECRET_KEY=<64-char-random-secret>
ENCRYPTION_MASTER_KEY=<fernet-key-generated-by-cryptography>
ENCRYPTION_PREVIOUS_KEYS=
SESSION_COOKIE_SECURE=true
SESSION_EXPIRE_HOURS=24
SINGLE_USER_REGISTRATION_LOCK=true
MAX_REQUEST_BODY_MB=8
OUTBOUND_EMAIL_ENABLED=false

# Optional Read-Only Gmail OAuth (docs/GMAIL_SETUP.md)
GMAIL_OAUTH_CLIENT_ID=
GMAIL_OAUTH_CLIENT_SECRET=
GMAIL_OAUTH_REDIRECT_URI=https://<your-frontend-domain>/inbox?oauth=gmail

# Optional Free Spark-Plan FCM (docs/FIREBASE_FCM_SETUP.md)
FCM_PROJECT_ID=
FCM_SERVICE_ACCOUNT_PATH=/etc/secrets/fcm-service-account.json
FCM_VAPID_PUBLIC_KEY=
```

Startup **fails closed** (`RuntimeError`) if `APP_ENV=production` is launched with default `SESSION_SECRET_KEY`, missing/invalid `ENCRYPTION_MASTER_KEY`, `SESSION_COOKIE_SECURE=false`, wildcard CORS `*`, HTTP `FRONTEND_URL`, local dev DB password, or `OUTBOUND_EMAIL_ENABLED=true`.

---

## 4. Step-by-Step Deployment Procedure

1. **Provision PostgreSQL (`pgvector`):** Create a Neon Free PostgreSQL 16 database and enable extensions `pgcrypto` and `vector`.
2. **Run Pre-Deploy Backup & Alembic Migrations:**
   ```bash
   cd backend
   DATABASE_URL="postgresql+psycopg://..." ./.venv/bin/alembic -c ../database/alembic.ini upgrade head
   ```
3. **Deploy Backend (`infrastructure/deployment/Dockerfile.backend` / `render.yaml`):**
   - Set all required secrets in Render Environment / Secret Files.
   - Verify `GET https://<api>/api/v1/health/live` returns `200` and `GET https://<api>/api/v1/health/ready` returns `{"status":"ready","database_connected":true,"pgvector_available":true}` (note: `alembic_revision` is intentionally masked on public `/health/ready` in production).
4. **Deploy Frontend (`frontend/` + `infrastructure/deployment/vercel.json`):**
   - Set `BACKEND_INTERNAL_URL=https://<your-api-domain>` in Vercel project environment variables.
   - Verify `https://<frontend>/manifest.webmanifest`, `https://<frontend>/firebase-messaging-sw.js`, and login flow over HTTPS.
5. **Configure OAuth & FCM Callbacks:**
   - Add `https://<your-frontend-domain>/inbox?oauth=gmail` as Authorized Redirect URI in Google Cloud Console (`gmail.readonly` scope only).
   - Register your Android Chrome PWA device from **Notifications** after installing via **Add to Home screen**.
6. **Lock Registration:** After registering your personal owner account, keep `SINGLE_USER_REGISTRATION_LOCK=true`.

---

## 5. Rollback Strategy

- **Application Rollback:** Redeploy the previous known-good Git commit/Docker image on Vercel and Render.
- **Database Rollback Policy:** **NEVER automatically run `alembic downgrade` on production after an error.** Always take a pre-migration encrypted backup (`infrastructure/backup/backup_postgres.sh`), roll back the application binary if compatible, or restore the pre-migration backup into a fresh database and verify before cutover (see `docs/BACKUP_AND_RESTORE.md` and `docs/DISASTER_RECOVERY.md`).
