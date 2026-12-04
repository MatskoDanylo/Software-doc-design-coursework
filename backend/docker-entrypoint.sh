#!/bin/sh
# Container start: migrations -> reference data (+ demo data on first start) -> API server.
set -e

echo "[entrypoint] Applying database migrations"
python -m alembic upgrade head

if [ "${SEED_DEMO:-false}" = "true" ]; then
    if python -m app.tools.demo_status; then
        echo "[entrypoint] Demo data is already loaded, refreshing plans and admin only"
        python -m app.seed
    else
        echo "[entrypoint] First start: loading demo catalog and 40 demo users"
        python -m app.seed --demo --demo-activity
    fi
    # Skips videos that are already ready, so restarts are fast. Runs before uvicorn on purpose:
    # the API marks unfinished 'processing' videos as failed on startup.
    echo "[entrypoint] Preparing demo videos (first start takes a few minutes)"
    python -m app.tools.demo_media || echo "[entrypoint] WARNING: demo video generation failed, the site works without it"
else
    python -m app.seed
fi

echo "[entrypoint] Starting API on :8000"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
