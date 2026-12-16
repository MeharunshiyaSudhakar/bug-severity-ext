#!/bin/sh
# Start-up inside the container: prepare /data, create tables, optional demo data and admin, then serve.
set -e
mkdir -p "$TRIAGE_DATA_DIR" "$TRIAGE_ARTIFACTS"
APP_ROOT="${APP_ROOT:-/app}"
for f in "$APP_ROOT"/app/backend/artifacts/*; do              # shipped model files; retrained ones are kept in the volume
  [ -e "$TRIAGE_ARTIFACTS/$(basename "$f")" ] || cp "$f" "$TRIAGE_ARTIFACTS/"
done
cd "$APP_ROOT/app/backend"
python -m triage.cli init
if [ "${TRIAGE_DEMO:-0}" = "1" ]; then
  python -m triage.cli demo-data
  python -m triage.cli replay --leave-open "${TRIAGE_DEMO_OPEN:-40}"
fi
if [ -n "$TRIAGE_ADMIN_EMAIL" ] && [ -n "$TRIAGE_ADMIN_PASSWORD" ]; then
  python -m triage.cli create-admin --email "$TRIAGE_ADMIN_EMAIL" --name "${TRIAGE_ADMIN_NAME:-Administrator}" --password-env TRIAGE_ADMIN_PASSWORD
fi
exec uvicorn api:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
