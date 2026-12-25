# AARIV Career OS — Disaster Recovery & Key Management Guide

## 1. Recovery Objectives (Free-Tier Realistic Targets)

- **RPO (Recovery Point Objective):** Up to 24 hours (daily encrypted `pg_dump` schedule).
- **RTO (Recovery Time Objective):** 30–60 minutes (provision fresh free-tier PostgreSQL + restore latest `.dump.enc` + redeploy stateless Render/Vercel services).

## 2. Encryption Key Loss Limitation (Critical)

- `ENCRYPTION_MASTER_KEY` (Fernet) protects:
  1. Encrypted Gmail OAuth tokens in `connected_accounts.encrypted_token_reference`.
  2. Encrypted resume PDFs (`*.pdf.enc`) in private document storage.
  3. Encrypted PostgreSQL backups (`*.dump.enc`).
- **If `ENCRYPTION_MASTER_KEY` is permanently lost:**
  - Encrypted backups and encrypted `.pdf.enc` resumes **cannot be decrypted**.
  - Users must reconnect Gmail OAuth (generating new tokens under a new master key) and re-upload resumes.
- **Mitigation:** Store `ENCRYPTION_MASTER_KEY` in an offline password manager / encrypted vault separate from the database and hosting provider.

## 3. Zero-Downtime Fernet Key Rotation Procedure

1. Generate a new Fernet key:
   ```bash
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. Set `ENCRYPTION_PREVIOUS_KEYS=<old_key>` and `ENCRYPTION_MASTER_KEY=<new_key>` in your secret manager and restart the backend (`MultiFernet` transparently decrypts existing secrets with `<old_key>` and encrypts new writes with `<new_key>`).
3. Run a re-encryption pass calling `rotate_secret()` on `connected_accounts.encrypted_token_reference` and `rotate_bytes()` on stored `*.pdf.enc` files, and take a fresh encrypted DB backup under `<new_key>`.
4. Once all stored artifacts and active backups are rotated, remove `<old_key>` from `ENCRYPTION_PREVIOUS_KEYS`.

## 4. Incident Playbooks

| Scenario | Immediate Action | Recovery Steps |
|---|---|---|
| **Suspected Account or OAuth Compromise** | Click **Sign Out All Devices** (`POST /api/v1/auth/logout-all`), **Emergency Pause All** (`POST /api/v1/policy/pause`), and **Disconnect & Revoke Gmail** (`POST /api/v1/integrations/gmail/disconnect`). | Rotate `SESSION_SECRET_KEY`, rotate `ENCRYPTION_MASTER_KEY`, revoke OAuth app access in Google Account Security, inspect `audit_logs`. |
| **Database Corruption / Accidental Deletion** | Stop backend traffic (or engage Pause All). | Provision fresh PostgreSQL DB, enable `pgcrypto` + `vector`, decrypt latest verified `.dump.enc`, restore via `pg_restore`, verify with `readiness-audit`, switch `DATABASE_URL`. |
| **Free-Tier Worker Sleep / Interrupted Job** | Check **Automation Center** (`automation_jobs`). | Resume checkpointed job via `POST /api/v1/automation/runs/{job_id}/resume`; idempotency keys prevent duplicate applications or messages. |
| **Physical Erasure Note** | Zero-overwrite deletion in `resume_service.py` is best-effort only and does not guarantee physical erasure on SSDs or cloud snapshots; rely on encryption key confidentiality and revocation. | Rotate master key if media disposal or snapshot exposure is suspected. |
