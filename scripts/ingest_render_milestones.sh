#!/usr/bin/env bash
# Ingest development_milestones.jsonl into Render Postgres.
# Usage (from Render dashboard → parentpal-db → External connection):
#   POSTGRES_HOST="dpg-xxxx.oregon-postgres.render.com" \
#   POSTGRES_PASSWORD="..." \
#   POSTGRES_SSL_MODE=require \
#   ./scripts/ingest_render_milestones.sh

set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

: "${POSTGRES_HOST:?Set POSTGRES_HOST to Render external hostname}"
: "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD}"

export POSTGRES_PORT="${POSTGRES_PORT:-5432}"
export POSTGRES_USER="${POSTGRES_USER:-parentpal}"
export POSTGRES_DB="${POSTGRES_DB:-parentpal}"
export POSTGRES_SSL_MODE="${POSTGRES_SSL_MODE:-require}"

echo "Ingesting milestones into ${POSTGRES_HOST}..."
"$ROOT/.venv/bin/python" "$ROOT/scripts/ingest_knowledge.py" "$ROOT/datasets/development_milestones.jsonl"
echo "Done. Embed top_of_mind articles in admin UI if needed."
