# AARIV Career OS — PostgreSQL Backup & Restore Verification

## 1. Automated Encrypted Backup (`infrastructure/backup/backup_postgres.sh`)

- Uses PostgreSQL `pg_dump -Fc` (custom compressed binary format).
- Encrypts every dump at rest using Fernet (`ENCRYPTION_MASTER_KEY`) into `storage/backups/aariv_career_os_<UTC>.dump.enc` with `0o600` file permissions inside a `0o700` directory (and `storage/` + `*.dump*` are gitignored).
- Computes SHA-256 checksums for both raw and encrypted artifacts.
- Enforces retention (`BACKUP_RETENTION_COUNT=7` newest encrypted backups).
- Records non-secret status metadata in `storage/backups/last_backup_status.json`, read live by `GET /api/v1/system/readiness-audit`.

```bash
./infrastructure/backup/backup_postgres.sh
```

## 2. Isolated Restore Verification (`infrastructure/backup/restore_verify.sh`)

> **Rule:** Never test restoration by overwriting the primary database. `restore_verify.sh` hard-aborts if `RESTORE_TEST_DB == POSTGRES_DB`.

1. Decrypts the newest `.dump.enc` into a temporary file (wiped via `EXIT` trap).
2. Creates an isolated database `aariv_career_os_restore_test` and installs `pgcrypto` + `vector`.
3. Runs `pg_restore --no-owner --no-privileges`.
4. Validates:
   - Public table count (`>= 23`, actual: `24` including `alembic_version`)
   - Alembic migration head present (`4fac73251cb5`)
   - Foreign-key constraints intact (`25` FKs)
   - Zero orphaned `applications` rows
5. Drops `aariv_career_os_restore_test` cleanly and updates `last_backup_status.json`.

```bash
./infrastructure/backup/restore_verify.sh
```

## 3. Executed Verification Evidence (2026-12-24)

| Metric | Verified Result |
|---|---|
| Backup Artifact | `aariv_career_os_20261224T184244Z.dump.enc` (`89,016` bytes encrypted / `66,703` bytes raw) |
| Encrypted SHA-256 | `c0b6e02b65c5a96388bf697d2706101cb1c26713a47678cfcd1833d47257ddd6` |
| Isolated Target DB | `aariv_career_os_restore_test` (created, verified, then dropped) |
| Restored Tables | **24** (all 23 domain tables + `alembic_version`) |
| Restored Alembic Head | `4fac73251cb5` |
| Foreign Keys Verified | **25** (`0` orphaned applications) |
| Sample User & Application Restored | **1 user, 1 submitted application** confirmed intact |

## 4. Production Migration Safety Procedure

1. Run `./infrastructure/backup/backup_postgres.sh` before every schema migration.
2. Inspect the migration SQL (`alembic upgrade head --sql`) before applying.
3. Apply forward migration (`alembic -c ../database/alembic.ini upgrade head`).
4. Verify `GET /api/v1/health/ready` and `GET /api/v1/system/readiness-audit`.
5. **Never auto-downgrade production** after an unexpected failure; stop writes, inspect logs, and restore the pre-migration backup into a clean target database if schema corruption occurred.
