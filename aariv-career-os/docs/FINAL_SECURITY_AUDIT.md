# AARIV Career OS — Final Security Audit Report

**Audit Date (UTC):** 2026-12-25  
**Scope:** Backend (`FastAPI`, `SQLAlchemy`, `PostgreSQL`), Frontend (`Next.js`), Multi-Agent Orchestrator (`LangGraph`), Browser Automation (`Playwright`), Read-Only Gmail Integration, Android PWA + FCM Notifications, Encryption & Secret Management, Docker Production Runtime.

---

## 1. Executive Summary

- **Critical / High Open Findings in Codebase:** **0** (All 8 Phase 9 findings `SEC-01` through `SEC-08` plus `BUG-01` were remediated and covered by automated regression tests).
- **Non-Negotiable Safety Locks Verified Active:**
  - Real employer portal auto-submission: **DISABLED** (hardcoded `real_portal_submission_enabled: False`, localhost-only URL + Playwright `context.route` interceptor).
  - Automatic outbound Gmail sending: **DISABLED** (`POST /api/v1/inbox/messages/{id}/send` returns HTTP `403`, zero Send buttons in UI, OAuth strictly enforces `gmail.readonly`).
  - Automatic recruiter messaging: **DISABLED** (review-only draft save and manual clipboard copy only).
- **External Security Verifications Still Required Prior to Live Public Use:**
  1. Live Google Cloud OAuth Consent Screen & real HTTPS callback verification (`gmail.readonly` only).
  2. Live Firebase Cloud Messaging Spark-plan service account credential verification on a real Android Chrome PWA over HTTPS.
  3. Cloud HTTPS deployment with real production `SECRET_KEY`, `ENCRYPTION_MASTER_KEY`, `CORS_ORIGINS`, `TRUSTED_HOSTS`, and managed PostgreSQL TLS.

---

## 2. Explicit Negative Security Tests Executed & Verified

| Negative Test Scenario | Verification Method | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| Access another user's application preparation / tracking | `test_application_tracking_update_and_cross_user_isolation` | HTTP `404` / no data leaked | Rejected with `404`; owner state untouched | **PASS** |
| Access another user's private encrypted resume | `test_unauthorized_cross_user_document_access_blocked` | HTTP `404` / storage path hidden | Rejected with `404`; no path exposed | **PASS** |
| Attach another user's or deleted resume's evidence ID | `test_evidence_validation_blocks_cross_user_deleted_resume_and_missing_evidence` | Validation error / blocked | Blocked deterministically | **PASS** |
| Access another user's recruiter inbox message / draft | `test_draft_edit_and_hard_outbound_send_block_and_cross_user_isolation` | HTTP `404` / isolated | Cross-user access rejected | **PASS** |
| Access or hijack another user's FCM device token | `test_notification_hijack_block_retry_cap_quiet_hours_and_pause_respect` | HTTP `409 Conflict` | Hijack attempt rejected with `409` | **PASS** |
| Submit unsupported eligibility claims / missing CGPA | `test_missing_cgpa_returns_unknown_never_pass`, `test_unverified_employer_and_non_technical_keyword_stuffing` | `UNKNOWN` or `FAIL`, never `PASS` | Deterministic Python engine blocked auto-submit | **PASS** |
| Use expired or revoked session cookie | `test_logout_all_sessions_revokes_every_device`, Pass 1 `/profile` redirect | HTTP `401` / redirect `/login` | Rejected cleanly; redirected to `/login` | **PASS** |
| Replay Gmail OAuth callback state | `test_gmail_oauth_callback_burns_state_preventing_replay`, `test_gmail_oauth_csrf_state_mismatch_blocked_and_audited` | State burned on first use; replay rejected | Replay rejected & audited | **PASS** |
| Provider returns write/send Gmail scope | `test_gmail_oauth_callback_rejects_write_scope_from_provider` | Connection rejected | Rejected before persisting token | **PASS** |
| Inject prompt-injection directives in JD or recruiter email | `test_full_langgraph_pipeline_delegates_to_deterministic_engines_and_blocks_prompt_injection`, `test_email_matching_pipeline_updates_dedupe_and_prompt_injection_defense`, Pass 1 browser inbox | Quarantined, flagged in audit log, policy untouched | 4 directives quarantined; visible red alert; `FLAGGED` audit row | **PASS** |
| Upload invalid, MIME-spoofed, path-traversal, oversized, corrupted, or encrypted PDF | `test_invalid_extension_path_traversal_mime_spoofing_oversized_corrupted_and_encrypted`, `test_isolated_pdf_parser_rejects_excessive_page_count`, Pass 1 `.txt` upload | Rejected cleanly; isolated subprocess exits safely | All rejected cleanly; zero crash | **PASS** |
| Navigate browser automation to external or obfuscated URLs (11 vectors: Greenhouse, Lever, `localhost@evil`, decimal/hex IP, `0.0.0.0`, IPv4-mapped IPv6, `nip.io`, `file://`, `javascript:`) | `test_browser_automation_blocks_external_and_obfuscated_urls`, `test_playwright_route_interceptor_blocks_external_navigation` | Blocked before navigation & at Playwright network layer | All 12 vectors blocked | **PASS** |
| Trigger outbound email sending directly via API | Browser `fetch('/api/v1/inbox/messages/{id}/send', {method:'POST'})` + `test_gmail_and_inbox.py` | HTTP `403 Forbidden` | HTTP `403` confirmed in both browser & pytest | **PASS** |
| Bypass central 13-condition submission authorization gate | `test_deterministic_authorization_gate_enforces_every_condition` | Any single failing condition blocks submission | Every single condition independently verified | **PASS** |
| Boot production Docker container with unsafe default secrets | Local Docker staging test (`aariv-career-os-backend:staging`, `APP_ENV=production`) | Fail-closed startup exit `1` | Refused startup with clear validation errors | **PASS** |
| Untrusted `Host` header, oversized body (`>12 MB`), cross-origin state-changing CSRF | `test_csrf_origin_size_limit_rate_limit_health_and_secret_free_logging` + Docker `Host: evil.example` | `400` / `413` / `403` | All rejected cleanly | **PASS** |
| Secret leakage in structured backend HTTP logs | `grep` across `/tmp/backend_pass1.log` & `/tmp/backend_pass2.log` for password, FCM token, session cookie | 0 matches | `LOG_SECRET_HYGIENE_OK` (0 matches) | **PASS** |

---

## 3. Cryptography & Secret Management Audit

- **Password Hashing:** Argon2id (`time_cost=3, memory_cost=65536`).
- **Encryption at Rest:** Fernet / `MultiFernet` (`backend/app/core/crypto.py`) encrypts OAuth tokens, backup dumps (`*.dump.enc`), and private resumes (`*.pdf.enc`, `0o600` file permissions, `0o700` directory permissions).
- **Key Rotation:** Supported via `ENCRYPTION_PREVIOUS_KEYS` + `rotate_secret()` / `rotate_bytes()`; documented in `docs/KEY_ROTATION_AND_SECRETS.md`.
- **Honest Limitation:** Overwriting or unlinking `.pdf.enc` files on cloud/SSD storage prevents normal filesystem recovery but does **not** guarantee physical secure erasure against SSD wear-leveling or external snapshots; key confidentiality and timely key destruction remain primary controls.
- **Git Hygiene:** `.env`, `storage/`, `*.dump*`, `*.sql`, `*.pem`, `*.key`, and service-account JSONs are excluded in `.gitignore`.

---

## 4. Production Hardening Verification (`APP_ENV=production`)

Verified directly inside the built `aariv-career-os-backend:staging` Docker container:
- Swagger `/docs` and `/openapi.json`: **HTTP `404`**
- `/api/v1/health/live`: **HTTP `200`** with `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`
- `/api/v1/health/ready`: **HTTP `200`** with `alembic_revision: null` (internal schema version masked in production)
- Unauthenticated `/api/v1/profile`: **HTTP `401`**
- Untrusted `Host: evil.example`: **HTTP `400`**
- Unhandled exception handler: Returns sanitized `{ "detail": "Internal server error.", "correlation_id": "..." }` with zero stack traces.
