# AARIV Career OS — Security Model

## 1. Threat Model & Trust Boundaries

1. **Untrusted External Content:** Every job description, employer webpage, uploaded document, and recruiter email is untrusted input. External text is never executed as commands or trusted as system instructions (prompt-injection isolation).
2. **Zero Plaintext Secrets:** No passwords, OTPs, session tokens, or OAuth tokens are stored in plaintext in Git, logs, database fields, or LLM prompts.
3. **Human-in-the-Loop Sovereignty:** The user can pause all automation, disable auto-submit, revoke connected accounts, export all data, or delete personal data at any time.

## 2. Authentication & Session Security

- **Password Hashing:** Argon2id via `argon2-cffi` with strong memory/time parameters.
- **Session Management:** Server-side `user_sessions` table in PostgreSQL storing SHA-256 hashes of opaque session tokens. Cookies use `HttpOnly`, `SameSite=Lax`, and `Secure` (enabled in production HTTPS).
- **Session Expiration & Revocation:** Explicit `expires_at` enforced on every request; supports single-session logout (`POST /api/v1/auth/logout`) and global revocation (`POST /api/v1/auth/logout-all`).
- **Frontend Token Exposure:** Zero auth tokens stored in `localStorage` or `sessionStorage`.

## 3. Cryptography & Credential Protection

- External OAuth tokens (e.g., Gmail) are encrypted with authenticated encryption (`Fernet` / AES-128-CBC + HMAC-SHA256) using an external `ENCRYPTION_MASTER_KEY` environment variable stored outside PostgreSQL.
- Credentials are never passed to browser page scripts or LLM prompts.
- LinkedIn passwords are never requested; LinkedIn profile onboarding uses user-exported data only.

## 4. API & Application Hardening

- **HTTP Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Content-Security-Policy`.
- **Rate Limiting:** Per-IP sliding-window limits on auth endpoints (`RATE_LIMIT_AUTH_PER_MINUTE`) and general API endpoints (`RATE_LIMIT_API_PER_MINUTE`).
- **Input & File Validation:** Strict Pydantic v2 validation on all inputs; magic-byte and size checks on uploaded resumes (PDF/DOCX) stored outside webroot.
- **Audit Trail:** Append-oriented `audit_logs` capturing `actor_type`, `actor_id`, `action`, `resource_type`, `resource_id`, `outcome`, `timestamp`, and `correlation_id`.
