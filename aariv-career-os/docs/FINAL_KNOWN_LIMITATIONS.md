# AARIV Career OS — Final Known Limitations & External Prerequisites

**Last Updated (UTC):** 2026-12-25

This document draws a strict, honest boundary between what is **implemented and verified locally**, what is **mock-tested**, what is **intentionally locked disabled for safety**, and what **requires external user-owned configuration before live cloud operation**.

---

## 1. Intentionally Disabled Safety Boundaries (Do Not Enable Without Separate Review)

| Capability | Current State | Enforcement Mechanism |
|---|---|---|
| **Real Employer Portal Auto-Submission** | **DISABLED** | `real_portal_submission_enabled: False`, localhost-only URL guard (`assert_local_mock_url`), and Playwright `context.route` external network blocker (`automation/browser/browser_manager.py`). Only the local mock employer portal is reachable. |
| **Automatic Outbound Gmail Sending** | **DISABLED** | OAuth strictly validates `gmail.readonly` only; `POST /api/v1/inbox/messages/{id}/send` returns HTTP `403 Forbidden`; UI provides Save Draft and Copy Draft only with zero Send buttons. |
| **Automatic Recruiter Messaging / Outreach** | **DISABLED** | Communication agent drafts review-only messages; no automated sending path exists. |

---

## 2. External Provider Configurations Required Before Live Production Use

| External Capability | Current Verification State | What Is Required From the User |
|---|---|---|
| **Live Gmail Account OAuth & Sync** | Verified via unit/integration tests + sample inbox messages (`15/15` pytest + browser E2E); **not yet verified against a live Google account over HTTPS** | Create Google Cloud OAuth 2.0 Web Client (`gmail.readonly` scope only), configure HTTPS redirect URI, populate `GMAIL_OAUTH_CLIENT_ID` & `GMAIL_OAUTH_CLIENT_SECRET`, and perform one live connect/sync/refresh/disconnect verification (`docs/GMAIL_SETUP.md`). |
| **Live Physical Android PWA Push via FCM** | Verified via unit/integration tests, static PWA manifest/SW (`HTTP 200`), and browser E2E (`LOGGED_LOCAL_ONLY`); **not yet verified on a physical Android phone over HTTPS** | Configure Firebase Spark-plan project & service account (`FCM_PROJECT_ID`, `FCM_CLIENT_EMAIL`, `FCM_PRIVATE_KEY` + public VAPID key), install the HTTPS Vercel PWA on Android Chrome, grant notification permission, and verify live lock-screen delivery (`docs/FIREBASE_FCM_SETUP.md`). |
| **Cloud Staging & Production Hosting** | Verified via local Production Docker container (`APP_ENV=production`) + Next.js production build (`15/15` routes); **cloud URLs not yet provisioned** | Link GitHub repo to Vercel Hobby (frontend) + Render Free (backend Docker) + Neon Free PostgreSQL (`pgvector`), inject production secrets, and run end-to-end smoke checks on staging HTTPS URLs (`docs/FINAL_DEPLOYMENT_GUIDE.md`). |
| **Persistent Private Resume Storage on Cloud Free Tier** | Verified locally with Fernet-encrypted `.pdf.enc` files (`0o600` file / `0o700` dir permissions) | Render Free local container disk is **ephemeral** across deploys/restarts. Before relying on cloud-hosted resume uploads long-term, connect a free private object bucket (Cloudflare R2 Free 10 GB or Backblaze B2 Free) for `.pdf.enc` blobs. |

---

## 3. Infrastructure & Technical Caveats

- **Free-Tier Sleep & Cold Starts:** Render Free sleeps after 15 minutes of inactivity and Neon Free scales to zero after 5 minutes; first request after idle incurs 15–60 seconds wake-up latency. Free tiers do not guarantee uninterrupted 24/7 execution; job states and checkpoints are stored in PostgreSQL for safe recovery.
- **Physical Erasure Honesty:** Overwriting and deleting `.pdf.enc` files removes normal filesystem access, but SSD wear-leveling and cloud snapshots prevent guaranteeing physical secure erasure; protecting/rotating `ENCRYPTION_MASTER_KEY` is the primary cryptographic safeguard.
- **OCR for Scanned PDFs:** Scanned image-only PDFs are accurately detected and marked incomplete (`EMPTY_OR_SCANNED`) rather than fabricated; optional OCR remains a separately configurable future capability.
- **LinkedIn Integration:** Supported via user-provided / exported profile data only; LinkedIn passwords are never requested and LinkedIn access controls are never bypassed.
- **Live Opportunity Feeds:** Built-in sample fixtures are explicitly labeled `SAMPLE — NOT A REAL LISTING` and never presented as real vacancies; live external career-portal ingestion requires configuring official employer/government sources in the Source Registry.
