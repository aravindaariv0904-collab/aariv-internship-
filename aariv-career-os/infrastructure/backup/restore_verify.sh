#!/usr/bin/env bash
# AARIV Career OS — Phase 9 Isolated Backup Restore Verification Script
# Restores the latest encrypted backup into a SEPARATE temporary database
# (`aariv_career_os_restore_test`), validates schema, Alembic head, data rows,
# and foreign-key constraints, then drops the temporary database cleanly.
# NEVER overwrites the primary database.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$PROJECT_ROOT/storage/backups}"
CONTAINER_NAME="${POSTGRES_CONTAINER:-aariv-career-os-postgres}"
PG_USER="${POSTGRES_USER:-aariv_user}"
PRIMARY_DB="${POSTGRES_DB:-aariv_career_os}"
RESTORE_DB="${RESTORE_TEST_DB:-aariv_career_os_restore_test}"
STATUS_FILE="$BACKUP_DIR/last_backup_status.json"

if [[ "$RESTORE_DB" == "$PRIMARY_DB" ]]; then
  echo "[restore-verify] ERROR: RESTORE_TEST_DB must never equal primary DB '$PRIMARY_DB'!" >&2
  exit 1
fi

LATEST_ENC="${1:-$(ls -1t "$BACKUP_DIR"/${PRIMARY_DB}_*.dump.enc 2>/dev/null | head -n 1 || true)}"
if [[ -z "$LATEST_ENC" || ! -f "$LATEST_ENC" ]]; then
  echo "[restore-verify] ERROR: No encrypted backup found in $BACKUP_DIR" >&2
  exit 1
fi

TMP_DUMP="$(mktemp /tmp/aariv_restore_XXXXXX.dump)"
cleanup() {
  rm -f "$TMP_DUMP"
  docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d postgres -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE);" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "[restore-verify] Decrypting $(basename "$LATEST_ENC")..."
"$PROJECT_ROOT/backend/.venv/bin/python" - "$PROJECT_ROOT" "$LATEST_ENC" "$TMP_DUMP" <<'PY'
import sys
from pathlib import Path

project_root, enc_path, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(project_root / "backend"))
from app.core.crypto import decrypt_bytes

out_path.write_bytes(decrypt_bytes(enc_path.read_bytes()))
PY

echo "[restore-verify] Creating isolated test database '$RESTORE_DB'..."
docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d postgres -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE);" >/dev/null
docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d postgres -c "CREATE DATABASE $RESTORE_DB;" >/dev/null
docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -c "CREATE EXTENSION IF NOT EXISTS pgcrypto; CREATE EXTENSION IF NOT EXISTS vector;" >/dev/null

echo "[restore-verify] Restoring backup into '$RESTORE_DB'..."
docker exec -i "$CONTAINER_NAME" pg_restore -U "$PG_USER" -d "$RESTORE_DB" --no-owner --no-privileges < "$TMP_DUMP"

TABLE_COUNT="$(docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public';")"
ALEMBIC_REV="$(docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -tAc "SELECT version_num FROM alembic_version LIMIT 1;")"
FK_COUNT="$(docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -tAc "SELECT count(*) FROM information_schema.table_constraints WHERE constraint_type = 'FOREIGN KEY' AND table_schema = 'public';")"
USER_COUNT="$(docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -tAc "SELECT count(*) FROM users;")"
APP_COUNT="$(docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -tAc "SELECT count(*) FROM applications;")"
ORPHAN_APPS="$(docker exec "$CONTAINER_NAME" psql -U "$PG_USER" -d "$RESTORE_DB" -tAc "SELECT count(*) FROM applications a LEFT JOIN users u ON a.user_id = u.id WHERE u.id IS NULL;")"

echo "[restore-verify] Verified restored DB: tables=$TABLE_COUNT, alembic=$ALEMBIC_REV, fks=$FK_COUNT, users=$USER_COUNT, applications=$APP_COUNT, orphans=$ORPHAN_APPS"

if [[ "$TABLE_COUNT" -lt 23 || -z "$ALEMBIC_REV" || "$ORPHAN_APPS" -ne 0 ]]; then
  echo "[restore-verify] FAILED integrity verification!" >&2
  exit 1
fi

ISO_NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
"$PROJECT_ROOT/backend/.venv/bin/python" - "$STATUS_FILE" "$ISO_NOW" "$(basename "$LATEST_ENC")" "$TABLE_COUNT" "$ALEMBIC_REV" "$FK_COUNT" "$USER_COUNT" "$APP_COUNT" <<'PY'
import json, sys
from pathlib import Path

status_path = Path(sys.argv[1])
existing = {}
if status_path.is_file():
    try:
        existing = json.loads(status_path.read_text(encoding="utf-8"))
    except Exception:
        existing = {}

existing.update({
    "last_restore_verified_at": sys.argv[2],
    "last_restore_verified_file": sys.argv[3],
    "restore_verification_passed": True,
    "verified_table_count": int(sys.argv[4]),
    "verified_alembic_revision": sys.argv[5],
    "verified_foreign_key_count": int(sys.argv[6]),
    "verified_users_count": int(sys.argv[7]),
    "verified_applications_count": int(sys.argv[8]),
})
status_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
PY

echo "[restore-verify] SUCCESS: Isolated restore verification passed and temporary DB dropped."
