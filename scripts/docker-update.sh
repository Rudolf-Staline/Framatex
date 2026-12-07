#!/usr/bin/env bash
# Update from an already reviewed and checked-out Git revision.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
export FRAMATEX_ENV_FILE="${FRAMATEX_ENV_FILE:-.env.docker}"
dc=(docker compose --env-file "$FRAMATEX_ENV_FILE" -p "${COMPOSE_PROJECT_NAME:-framatex}")
dest="${1:?Usage: bash scripts/docker-update.sh BACKUP_DIRECTORY}"
# Build before stopping the running app; never pull a different PostgreSQL major automatically.
"${dc[@]}" build web
# Snapshot the last state written by the old release; do not resume writers between backup and migration.
FRAMATEX_BACKUP_KEEP_STOPPED=1 bash scripts/docker-backup.sh "$dest"
"${dc[@]}" rm -f migrate
"${dc[@]}" up -d --wait
"${dc[@]}" ps
echo "Update complete. If migrations fail, restore the backup in a new project rather than blindly downgrading."
