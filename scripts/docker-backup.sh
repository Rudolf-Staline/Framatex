#!/usr/bin/env bash
# Run from the repository; requires a healthy deployed stack.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/.."
export FRAMATEX_ENV_FILE="${FRAMATEX_ENV_FILE:-.env.docker}"
project="${COMPOSE_PROJECT_NAME:-framatex}"
dc=(docker compose --env-file "$FRAMATEX_ENV_FILE" -p "$project")
dest="${1:?Usage: bash scripts/docker-backup.sh /path/on/separate/disk}"
mkdir -p "$dest"
dest="$(cd "$dest" && pwd)"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
work="$(mktemp -d "$dest/.framatex-$stamp.XXXXXX")"
final="$dest/framatex-$stamp"
# Prevent concurrent maintenance commands for the same project.
exec 9>"$dest/.framatex-$project-maintenance.lock"
flock -n 9 || { echo "Maintenance already running" >&2; exit 1; }
paused=0
for service in db web email ocr proxy; do
  if ! "${dc[@]}" ps --status running --services | grep -qx "$service"; then
    echo "Expected running service missing: $service; refusing backup" >&2
    rm -rf -- "$work"
    exit 1
  fi
done
cleanup() {
  rc=$?
  trap - EXIT
  if (( paused )) && { (( rc != 0 )) || [[ "${FRAMATEX_BACKUP_KEEP_STOPPED:-0}" != 1 ]]; }; then
    "${dc[@]}" start web email ocr proxy || rc=1
  fi
  if [[ -d "$work" ]]; then rm -rf -- "$work"; fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Stop every writer before taking both snapshots. This is a maintenance window.
paused=1
"${dc[@]}" stop -t 180 proxy web email ocr
"${dc[@]}" exec -T db pg_dump -U framatex -d framatex -Fc --no-owner --no-privileges > "$work/database.pgdump"
"${dc[@]}" exec -T db pg_restore --list < "$work/database.pgdump" > /dev/null
"${dc[@]}" run --rm --no-deps -T --entrypoint tar migrate -C /var/lib/framatex -czf - . > "$work/documents.tar.gz"
tar -tzf "$work/documents.tar.gz" >/dev/null
web_id="$("${dc[@]}" ps -a -q web)"
docker inspect --format '{{.Image}}' "$web_id" > "$work/running-image.txt"
(cd "$work" && sha256sum database.pgdump documents.tar.gz running-image.txt > SHA256SUMS)
[[ ! -e "$final" ]]
mv "$work" "$final"
echo "Backup complete: $final (keep .env.docker and Caddy CA separately, encrypted)"
