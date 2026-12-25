# AARIV Career OS — Final Production Deployment Guide (Free-Tier First)

**Last Verified (UTC):** 2026-12-25  
**Current Deployment Verification State:** Local Production Docker Container (`APP_ENV=production`) + Next.js Production Build verified. External cloud provider cutover awaits user-owned Vercel, Render, Neon, Google Cloud OAuth, and Firebase Spark accounts.

---

## 1. Recommended Zero-Cost Architecture

| Component | Recommended Free Provider | Purpose & Limits |
|---|---|---|
| **Frontend (Web + Android PWA)** | **Vercel Hobby** (`frontend/`, `infrastructure/deployment/vercel.json`) | Automatic HTTPS, global CDN, serves Next.js 15 + `/manifest.webmanifest` + `/firebase-messaging-sw.js` |
| **Backend API** | **Render Free Web Service** (`infrastructure/deployment/render.yaml` + `Dockerfile.backend`) | Dockerized FastAPI (`--workers 1`), `512 MB` RAM (measured RSS: `218.6 MB`). Spins down after 15 min idle. |
| **Database** | **Neon Free PostgreSQL 16 + `pgvector`** (or Supabase Free) | `0.5 GB` storage, TLS required (`sslmode=require`), automatic PITR/branching |
| **Private Resume Storage** | **Cloudflare R2 Free (10 GB) / Backblaze B2 Free** (recommended for production) | Render Free local disk is **ephemeral** across deploys/restarts. Keep encrypted `.pdf.enc` files in private external object storage once deployed beyond local/persistent disk. |
| **Read-Only Email** | **Google Cloud OAuth** (`gmail.readonly` only) | Free; register exact production HTTPS callback URL `https://<backend-domain>/api/v1/inbox/gmail/callback` |
| **Android Push** | **Firebase Cloud Messaging (Spark Plan)** | Free unlimited FCM HTTP v1 push delivery; register PWA under HTTPS Vercel domain |
| **Scheduled Discovery** | **GitHub Actions Cron** (free tier) or external cron calling authenticated health/discovery trigger | Resilient to Render sleep; tracks last successful run in PostgreSQL `automation_jobs` |

> **Honest Free-Tier Notice:** Free-tier cloud hosting does **not** guarantee 24/7 uninterrupted uptime, instant wake-up, or persistent local container storage. All workflow checkpoints, audit records, and job recovery metadata are stored in PostgreSQL so missed jobs recover cleanly.

---

## 2. Verified Production Container Behavior

Locally built and verified from [`infrastructure/deployment/Dockerfile.backend`](../infrastructure/deployment/Dockerfile.backend) + [`infrastructure/deployment/entrypoint.sh`](../infrastructure/deployment/entrypoint.sh):
1. Refuses startup (fail-closed exit `1`) if `APP_ENV=production` is missing strong `SECRET_KEY`, `ENCRYPTION_MASTER_KEY`, HTTPS `FRONTEND_URL`, `SESSION_COOKIE_SECURE=true`, or non-default `DATABASE_URL`.
2. Runs forward-only `alembic upgrade head` automatically on boot (never auto-downgrades on error).
3. Disables `/docs` and `/openapi.json` (`404`), masks `alembic_revision` on `/api/v1/health/ready`, enforces `TrustedHostMiddleware` (`400` on untrusted `Host`), and sets `HSTS` + security headers.

---

## 3. Required Production Environment Variables

Configure via provider secret stores (never commit `.env`; see [`.env.example`](../.env.example)):

**Backend (Render):**
- `APP_ENV=production`
- `DATABASE_URL=postgresql+psycopg://<user>:<pass>@<neon-host>/<db>?sslmode=require`
- `SECRET_KEY=<generate with: python3 -c "import secrets; print(secrets.token_urlsafe(48))">`
- `ENCRYPTION_MASTER_KEY=<generate with: python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">`
- `ENCRYPTION_PREVIOUS_KEYS=` *(populate during key rotation only)*
- `FRONTEND_URL=https://<your-vercel-app>.vercel.app`
- `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
- `TRUSTED_HOSTS=<your-render-service>.onrender.com`
- `SESSION_COOKIE_SECURE=true`
- `SESSION_COOKIE_SAMESITE=none` *(required if frontend & backend are on different domains; use `lax` if routed under same custom domain)*
- `GMAIL_OAUTH_CLIENT_ID`, `GMAIL_OAUTH_CLIENT_SECRET`, `GMAIL_OAUTH_REDIRECT_URI=https://<your-render-service>.onrender.com/api/v1/inbox/gmail/callback`
- `FCM_PROJECT_ID`, `FCM_CLIENT_EMAIL`, `FCM_PRIVATE_KEY`

**Frontend (Vercel):**
- `NEXT_PUBLIC_API_BASE_URL=https://<your-render-service>.onrender.com`
- `NEXT_PUBLIC_FIREBASE_*` *(optional public Web Push VAPID/project identifiers; never put private keys in `NEXT_PUBLIC_*`)*

---

## 4. Step-by-Step Cloud Cutover & Rollback

1. **Provision Neon PostgreSQL** and run `CREATE EXTENSION IF NOT EXISTS vector;`.
2. **Deploy Backend on Render** using `infrastructure/deployment/render.yaml` (Docker runtime). Verify `GET /api/v1/health/live` (`200`) and `GET /api/v1/health/ready` (`200`).
3. **Deploy Frontend on Vercel** targeting `frontend/`. Verify `/login`, `/manifest.webmanifest`, and `/firebase-messaging-sw.js` return `200`.
4. **Configure Gmail Read-Only OAuth** (`docs/GMAIL_SETUP.md`) with exact HTTPS redirect URI and test real read-only sync + disconnect.
5. **Configure Firebase Spark FCM** (`docs/FIREBASE_FCM_SETUP.md`) and test real Android Chrome PWA push notification delivery.
6. **Pre-Migration Backup & Rollback:** Always run `./infrastructure/backup/backup_postgres.sh` before schema upgrades. If a deployment fails, roll back the Render/Vercel release to the previous commit and restore the pre-migration encrypted dump via `./infrastructure/backup/restore_verify.sh` into a staging DB before promoting (see `docs/BACKUP_AND_RESTORE.md` and `docs/DISASTER_RECOVERY.md`).
