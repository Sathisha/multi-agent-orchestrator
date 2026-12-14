#!/bin/bash
# Starts Superset (optional "extras" compose profile). The admin account's
# credentials come from the environment; there is no default.
set -euo pipefail

for var in SUPERSET_ADMIN_PASSWORD SUPERSET_SECRET_KEY; do
    if [ -z "${!var:-}" ]; then
        echo "Set $var in .env before starting Superset" >&2
        exit 1
    fi
done
ADMIN_EMAIL="${SUPERSET_ADMIN_EMAIL:-admin@example.com}"

superset db upgrade
superset fab create-admin --username admin --firstname Admin --lastname User \
    --email "$ADMIN_EMAIL" --password "$SUPERSET_ADMIN_PASSWORD"
superset init

if [ "${SUPERSET_DEV_SERVER:-false}" = "true" ]; then
    exec superset run -h 0.0.0.0 -p 8088 --with-threads --reload --debugger
fi
exec superset run -h 0.0.0.0 -p 8088 --with-threads
