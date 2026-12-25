# AARIV Career OS — Database Schema Specification

PostgreSQL 16 with `pgcrypto` and `pgvector` extensions. All schema changes are managed via Alembic migrations in `database/migrations/`.

## Core Tables

| Table | Purpose | Key Constraints |
|---|---|---|
| `users` | Account identity & Argon2id hash | UUID PK, unique `email` |
| `user_sessions` | Server-tracked sessions for expiry & logout-all | UUID PK, FK `user_id`, unique `token_hash`, index on `expires_at` |
| `career_profiles` | Versioned editable user profile | UUID PK, FK `user_id`, unique `(user_id, profile_version)` |
| `skills` | Verified technical skills & evidence links | UUID PK, FK `user_id`, unique `(user_id, skill_name)` |
| `projects` | Portfolio projects & repository evidence | UUID PK, FK `user_id` |
| `certifications` | Academic/technical certifications | UUID PK, FK `user_id` |
| `resumes` | Private object storage references & approval state | UUID PK, FK `user_id`, `file_hash`, `approved` |
| `opportunity_sources` | Registry of official career portals & feeds | UUID PK, unique `base_url` |
| `opportunities` | Discovered internship listings & authenticity status | UUID PK, FK `source_id`, unique `dedupe_fingerprint` |
| `opportunity_requirements` | Structured requirements extracted per opportunity | UUID PK, FK `opportunity_id` |
| `eligibility_assessments` | Deterministic `PASS`/`FAIL`/`UNKNOWN` results & evidence | UUID PK, FK `opportunity_id`, FK `user_id` |
| `funding_assessments` | Stipend, costs, `net_benefit`, classification, assumptions | UUID PK, FK `opportunity_id` |
| `applications` | Application pipeline state & confirmation evidence | UUID PK, FK `opportunity_id`, FK `user_id`, **UNIQUE `(user_id, opportunity_id)`**, unique `idempotency_key` |
| `application_answers` | Evidence-mapped form answers & approval state | UUID PK, FK `application_id` |
| `application_events` | Timeline events for every state transition | UUID PK, FK `application_id` |
| `connected_accounts` | OAuth provider metadata & encrypted token references | UUID PK, FK `user_id`, unique `(user_id, provider, provider_account_id)` |
| `recruiter_messages` | Linked Gmail correspondence & draft replies | UUID PK, FK `user_id`, nullable FK `application_id`, unique `(user_id, provider_message_id)` |
| `notifications` | Persistent notification history & deep-link target | UUID PK, FK `user_id` |
| `audit_logs` | Immutable-style action & policy audit records | UUID PK, nullable FK `user_id`, index `(timestamp, correlation_id)` |
| `automation_jobs` | Scheduled/worker job tracking, retries, errors | UUID PK, FK `user_id`, index `(job_type, status)` |
| `authorization_policies` | Versioned auto-submit rules & kill switch | UUID PK, FK `user_id`, unique `(user_id, policy_version)` |
| `device_tokens` | Android FCM device tokens & preferences | UUID PK, FK `user_id`, unique `fcm_token` |

All timestamp columns use `TIMESTAMP WITH TIME ZONE` in UTC.
