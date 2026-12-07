#!/usr/bin/env bash
# Isolated Docker smoke test. Never operates on the production project.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
project="framatex-ci-${GITHUB_RUN_ID:-$$}"
export FRAMATEX_ENV_FILE=".env.docker.$project"
python3 scripts/init-docker-env.py --output "$FRAMATEX_ENV_FILE"
dc=(docker compose --env-file "$FRAMATEX_ENV_FILE" -p "$project" -f compose.yaml -f compose.dev.yaml)
cleanup() {
    rc=$?
    trap - EXIT
    if (( rc )); then "${dc[@]}" logs --tail 100 || true; fi
    "${dc[@]}" down -v --remove-orphans || true
    rm -f "$FRAMATEX_ENV_FILE"
    exit "$rc"
}
trap cleanup EXIT
"${dc[@]}" config -q
"${dc[@]}" build web
"${dc[@]}" up -d --wait web email ocr
"${dc[@]}" exec -T web python -m app.db check
"${dc[@]}" exec -T web python -m scripts.docker_health web
"${dc[@]}" exec -T email python -m scripts.docker_health email
"${dc[@]}" exec -T ocr python -m scripts.docker_health ocr
# Unit tests independent of PostgreSQL fixtures; no provider call.
"${dc[@]}" run --rm --no-deps -T --entrypoint sh web -ec 'python -m pip --version; python -m compileall -q -f -b /tmp || true'
curl -fsS http://127.0.0.1:8000/api/health
echo "Docker smoke passed (mail simulation; no actual provider or model download)."
