#!/usr/bin/env bash
set -euo pipefail

project=deepfake-detection-ci
compose=(docker compose --project-name "$project" --env-file /dev/null)
export FRONTEND_PORT="${FRONTEND_PORT:-3000}"
export BACKEND_PORT="${BACKEND_PORT:-8000}"
export BACKEND_INTERNAL_URL=http://backend:8000

"${compose[@]}" config --quiet
expected_services=$'backend\nfrontend'
if [[ $("${compose[@]}" config --services | sort) != "$expected_services" ]]; then
  echo "Expected exactly the frontend and backend Compose services." >&2
  exit 1
fi

containers=$(docker ps -aq --filter "label=com.docker.compose.project=$project")
networks=$(docker network ls -q --filter "label=com.docker.compose.project=$project")
if [[ -n $containers || -n $networks ]]; then
  echo "The $project Compose project is already present. Leaving its resources alone." >&2
  exit 1
fi

cleanup() {
  local status=$?
  if (( status != 0 )); then
    "${compose[@]}" ps --all || true
    "${compose[@]}" logs --no-color --tail 100 frontend backend || true
  fi
  if ! "${compose[@]}" down --timeout 10 && (( status == 0 )); then
    status=1
  fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 120
"${compose[@]}" ps
if [[ $("${compose[@]}" ps --status running --services | sort) != "$expected_services" ]]; then
  echo "Expected both Compose services to be running." >&2
  exit 1
fi
for service in frontend backend; do
  container=$("${compose[@]}" ps -q "$service")
  health=$(docker inspect --format '{{.State.Health.Status}}' "$container")
  if [[ $health != healthy ]]; then
    echo "$service health: $health" >&2
    exit 1
  fi
done

frontend_status=$(curl -fsS --max-time 10 --output /dev/null --write-out '%{http_code}' \
  "http://127.0.0.1:$FRONTEND_PORT/")
printf 'Frontend / HTTP %s\n' "$frontend_status"
if [[ $frontend_status != 200 ]]; then
  exit 1
fi

check_health() {
  local url=$1
  curl -fsS --max-time 10 --write-out "\n%{http_code}" "$url" | python3 -c '
import json
import sys

body, status = sys.stdin.read().rsplit("\n", 1)
expected = {"status": "ok", "service": "deepfake-detection-api"}
if status != "200" or json.loads(body) != expected:
    raise SystemExit("Unexpected JSON health response")
print(f"{sys.argv[1]} HTTP {status} {json.dumps(expected)}")
' "$url"
}

check_health "http://127.0.0.1:$BACKEND_PORT/health"
check_health "http://127.0.0.1:$FRONTEND_PORT/api/health"
