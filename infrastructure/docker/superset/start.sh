#!/bin/bash
# Starts Superset (optional "extras" compose profile). The admin account's
# credentials come from the environment; there is no default.
set -euo pipefail

: "${SUPERSET_ADMIN_PASSWORD:?Set SUPERSET_ADMIN_PASSWORD in .env}"
ADMIN_EMAIL="${SUPERSET_ADMIN_EMAIL:-admin@example.com}"

superset db upgrade
superset fab create-admin --username admin --firstname Admin --lastname User \
    --email "$ADMIN_EMAIL" --password "$SUPERSET_ADMIN_PASSWORD"
superset init

if [ "${SUPERSET_DEV_SERVER:-false}" = "true" ]; then
    exec superset run -h 0.0.0.0 -p 8088 --with-threads --reload --debugger
fi
exec superset run -h 0.0.0.0 -p 8088 --with-threads
