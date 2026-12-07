#!/usr/bin/env bash
# Isolated Docker smoke test. Never operates on the production project.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
project="framatex-ci-${GITHUB_RUN_ID:-$}-${GITHUB_RUN_ATTEMPT:-1}"
export FRAMATEX_ENV_FILE=".env.docker.$project"
export FRAMATEX_DEV_PORT="${FRAMATEX_DEV_PORT:-18080}"
export FRAMATEX_FRONTEND_SUBNET="${FRAMATEX_SMOKE_SUBNET:-172.30.91.0/24}"
export FRAMATEX_FRONTEND_IP_RANGE="${FRAMATEX_SMOKE_IP_RANGE:-172.30.91.128/25}"
export FRAMATEX_PROXY_IP="${FRAMATEX_SMOKE_PROXY_IP:-172.30.91.2}"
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
"${dc[@]}" exec -T web python -c 'import ast,pathlib; paths=list(pathlib.Path("app").rglob("*.py"))+list(pathlib.Path("scripts").rglob("*.py")); [ast.parse(p.read_text(encoding="utf-8-sig"), filename=str(p)) for p in paths]; print(len(paths), "Python files parsed")'
curl -fsS "http://127.0.0.1:$FRAMATEX_DEV_PORT/api/health"
echo "Docker smoke passed (mail simulation; no actual provider or model download)."
