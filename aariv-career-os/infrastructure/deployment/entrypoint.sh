#!/usr/bin/env bash
# AARIV Career OS — Stateless Production Container Entrypoint
# Runs forward-only Alembic migrations (never auto-downgrades) before launching Uvicorn.
set -euo pipefail

PORT="${PORT:-8000}"

if [[ "${RUN_MIGRATIONS_ON_STARTUP:-true}" == "true" ]]; then
  echo "[entrypoint] Applying forward Alembic migrations..."
  alembic -c /app/database/alembic.ini upgrade head
fi

echo "[entrypoint] Starting Uvicorn on 0.0.0.0:${PORT}..."
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "$PORT" \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips='*'
