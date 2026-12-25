#!/usr/bin/env bash
# AARIV Career OS — Phase 9 Encrypted PostgreSQL Backup Script
# Creates a timestamped pg_dump (custom format), encrypts at rest with Fernet,
# records SHA-256 checksum, enforces retention, and updates last_backup_status.json.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$PROJECT_ROOT/storage/backups}"
CONTAINER_NAME="${POSTGRES_CONTAINER:-aariv-career-os-postgres}"
PG_USER="${POSTGRES_USER:-aariv_user}"
PG_DB="${POSTGRES_DB:-aariv_career_os}"
RETENTION_COUNT="${BACKUP_RETENTION_COUNT:-7}"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
ISO_NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
RAW_DUMP="$BACKUP_DIR/${PG_DB}_${TIMESTAMP}.dump"
ENC_DUMP="${RAW_DUMP}.enc"
STATUS_FILE="$BACKUP_DIR/last_backup_status.json"

trap 'rm -f "$RAW_DUMP"' EXIT

echo "[backup] Running pg_dump for database '$PG_DB'..."
if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  docker exec "$CONTAINER_NAME" pg_dump -U "$PG_USER" -d "$PG_DB" -Fc > "$RAW_DUMP"
else
  pg_dump "${DATABASE_URL:?DATABASE_URL must be set when Docker container is not running}" -Fc > "$RAW_DUMP"
fi

RAW_SHA256="$(sha256sum "$RAW_DUMP" | awk '{print $1}')"
RAW_BYTES="$(stat -c%s "$RAW_DUMP")"

echo "[backup] Encrypting backup artifact at rest with Fernet..."
"$PROJECT_ROOT/backend/.venv/bin/python" - "$PROJECT_ROOT" "$RAW_DUMP" "$ENC_DUMP" <<'PY'
import os, sys
from pathlib import Path

project_root, raw_path, enc_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(project_root / "backend"))
from app.core.crypto import encrypt_bytes

ciphertext = encrypt_bytes(raw_path.read_bytes())
enc_path.write_bytes(ciphertext)
os.chmod(enc_path, 0o600)
PY

ENC_SHA256="$(sha256sum "$ENC_DUMP" | awk '{print $1}')"
ENC_BYTES="$(stat -c%s "$ENC_DUMP")"

# Enforce backup retention policy (keep newest N encrypted backups)
ls -1t "$BACKUP_DIR"/${PG_DB}_*.dump.enc 2>/dev/null | tail -n +"$((RETENTION_COUNT + 1))" | xargs -r rm -f

"$PROJECT_ROOT/backend/.venv/bin/python" - "$STATUS_FILE" "$ISO_NOW" "$(basename "$ENC_DUMP")" "$RAW_BYTES" "$ENC_BYTES" "$RAW_SHA256" "$ENC_SHA256" <<'PY'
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
    "last_backup_at": sys.argv[2],
    "last_backup_file": sys.argv[3],
    "last_backup_raw_bytes": int(sys.argv[4]),
    "last_backup_encrypted_bytes": int(sys.argv[5]),
    "last_backup_raw_sha256": sys.argv[6],
    "last_backup_encrypted_sha256": sys.argv[7],
    "encrypted_at_rest": True,
})
status_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
PY

echo "[backup] Completed encrypted backup: $ENC_DUMP ($ENC_BYTES bytes, sha256=$ENC_SHA256)"
