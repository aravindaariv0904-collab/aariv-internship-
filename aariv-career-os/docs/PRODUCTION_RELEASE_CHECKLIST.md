# AARIV Career OS — Production Release Checklist

Status Legend: `[x]` Verified locally/automated | `[ ]` Pending external cloud/provider configuration before live cutover

---

## 1. Codebase, Architecture & Safety Gates (Verified)

- [x] Phases 0–8 implemented and independently verified.
- [x] Strict project isolation inside `aariv-career-os/` (zero unrelated projects modified).
- [x] Real employer portal submission strictly disabled (`assert_local_mock_url` + Playwright `context.route` + `REAL_PORTAL_DISABLED`).
- [x] Outbound recruiter email sending strictly disabled (`gmail.readonly` only + `POST /inbox/messages/{id}/send` returns `403`).
- [x] Notification Agent cannot mutate `AuthorizationPolicy`; lock-screen push payloads redact sensitive recruiter content.
- [x] Production startup fails closed on unsafe defaults (`SESSION_SECRET_KEY`, `ENCRYPTION_MASTER_KEY`, `SESSION_COOKIE_SECURE`, `CORS_ORIGINS`, HTTPS `FRONTEND_URL`).
- [x] MultiFernet encryption key rotation implemented and tested.
- [x] CSRF Origin protection, request-size limit (`413`), auth rate limiting (`429`), and secret-free JSON request logging verified.
- [x] Cross-user isolation verified across Profile, Resumes, Evidence, Preparations, Inbox, Devices, and Notifications.
- [x] Encrypted PostgreSQL backup created and isolated restore verified against separate test database (`aariv_career_os_restore_test`).
- [x] Performance benchmark executed and documented in `docs/PERFORMANCE_REPORT.md`.

## 2. Pre-Cutover Cloud & External Provider Actions (User-Owned)

- [ ] Provision free-tier managed PostgreSQL + `pgvector` (e.g., Neon Free Tier) with non-default password and `sslmode=require`.
- [ ] Configure external private encrypted object storage (e.g., Cloudflare R2 / Backblaze B2 Free Tier) if hosting backend on ephemeral free containers (Render Free).
- [ ] Deploy FastAPI backend (`APP_ENV=production`, `SESSION_COOKIE_SECURE=true`, `SINGLE_USER_REGISTRATION_LOCK=true`) and Next.js frontend over HTTPS.
- [ ] Configure real free Google Cloud read-only Gmail OAuth credentials (`docs/GMAIL_SETUP.md`) and verify live OAuth connect, token refresh, sync, and revocation against a real Gmail account.
- [ ] Configure free Spark-plan Firebase Cloud Messaging credentials (`docs/FIREBASE_FCM_SETUP.md`) and verify live push delivery on a physical Android Chrome PWA device.
- [ ] Confirm `GET /api/v1/system/readiness-audit` reports `PASS` on all production checks after cloud cutover.
