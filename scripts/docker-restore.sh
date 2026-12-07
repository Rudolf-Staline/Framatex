#!/usr/bin/env bash
# Never restores over an existing project. Deliberately leaves restored stack offline.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/.."
archive="${1:?Usage: bash scripts/docker-restore.sh BACKUP_DIR NEW_PROJECT NEW_ENV_FILE}"
project="${2:?Provide a new project name}"
export FRAMATEX_ENV_FILE="${3:?Provide a new private env file}"
[[ "$project" =~ ^framatex-restore-[a-z0-9][a-z0-9_-]*$ ]] || { echo "Use framatex-restore-... as a new project"; exit 1; }
[[ -f "$FRAMATEX_ENV_FILE" ]] || exit 1
# The restored database may contain pending real customer messages.
python3 - "$FRAMATEX_ENV_FILE" <<'PY'
import sys
from pathlib import Path
values = {}
for line in Path(sys.argv[1]).read_text().splitlines():
    key, sep, value = line.partition("=")
    if sep and not key.lstrip().startswith("#"):
        values[key.strip()] = value.strip()
for key, required in {"FRAMATEX_EMAIL_MODE":"simulation", "FRAMATEX_EMAIL_AUTOMATION_ENABLED":"0", "FRAMATEX_EMAIL_WORKER_ENABLED":"0"}.items():
    if values.get(key) != required:
        raise SystemExit("Unsafe restore configuration: " + key)
PY
archive="$(cd "$archive" && pwd)"
(cd "$archive" && sha256sum -c SHA256SUMS)
python3 - "$archive/documents.tar.gz" <<'PY'
import sys, tarfile
from pathlib import PurePosixPath
with tarfile.open(sys.argv[1], "r:gz") as archive:
    for member in archive:
        p = PurePosixPath(member.name)
        if p.is_absolute() or ".." in p.parts or not (member.isfile() or member.isdir()):
            raise SystemExit("Unsafe archive member")
PY
# Detect both stopped containers and orphaned data volumes.
if [[ -n "$(docker ps -aq --filter "label=com.docker.compose.project=$project")" ||
      -n "$(docker volume ls -q --filter "label=com.docker.compose.project=$project")" ]]; then
    echo "Project or persistent volumes already exist: refusing restore" >&2
    exit 1
fi
dc=(docker compose --env-file "$FRAMATEX_ENV_FILE" -p "$project")
"${dc[@]}" up -d --wait db
"${dc[@]}" exec -T db pg_restore -U framatex -d framatex --exit-on-error --single-transaction --no-owner --no-privileges < "$archive/database.pgdump"
"${dc[@]}" run --rm --no-deps -T --entrypoint sh migrate -ec 'test -z "$(ls -A /var/lib/framatex)" && tar --no-same-owner -xzf - -C /var/lib/framatex' < "$archive/documents.tar.gz"
"${dc[@]}" run --rm --no-deps -T migrate python -m app.db check
echo "Restored project $project. Web and workers are NOT started."
echo "Verify document retrieval, users and counts in an isolated LAN test before promotion."
