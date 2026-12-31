#!/usr/bin/env bash
# Checks with the running containers that no work is lost if every process stops.
# Needs: docker compose --profile demo up --detach --wait, curl, jq
set -euo pipefail
cd "$(dirname "$0")/.."
set -a && . ./.env && set +a

url="http://localhost:${PAPERLINE_PORT:-8088}"
cookies=$(mktemp -d)
trap 'rm -rf "$cookies"' EXIT

api() { # api <role> <method> <path> [json]
  curl --silent --show-error --fail-with-body --cookie "$cookies/$1" --cookie-jar "$cookies/$1" \
    --request "$2" --header "Origin: $url" --header 'Content-Type: application/json' \
    --header "Idempotency-Key: ${KEY:-none}" ${4:+--data "$4"} "$url/api/v1$3"
}
sign_in() { api "$1" POST /auth/login "{\"email\":\"$1@paperline.example\",\"password\":\"$PAPERLINE_DEMO_PASSWORD\"}" >/dev/null; }
status() { api operator GET "/runs/$1" | jq --raw-output .status; }
wait_for() { # wait_for <run> <status>
  for _ in $(seq 60); do
    [ "$(status "$1")" = "$2" ] && return
    sleep 1
  done
  echo "Run $1 is $(status "$1"), expected $2" >&2
  exit 1
}

sign_in operator
sign_in approver
workflow=$(api operator GET /workflows | jq --raw-output '.[] | select(.name == "Support request triage") | .id')

echo "1. Start a run while no worker exists. It must wait."
docker compose stop worker
KEY=$(cat /proc/sys/kernel/random/uuid)
run=$(api operator POST "/workflows/$workflow/runs" \
  '{"input":{"customer":"Unknown sender","message":"asdf asdf 12345 ???"}}' | jq --raw-output .id)
sleep 3
[ "$(status "$run")" = running ]

echo "2. Kill everything, also the database. Start again."
docker compose kill
docker compose --profile demo up --detach --wait --scale worker=3
wait_for "$run" waiting

echo "3. Kill everything while the run waits for a person."
docker compose kill
docker compose --profile demo up --detach --wait --scale worker=3
[ "$(status "$run")" = waiting ]

echo "4. A person decides, and the run ends."
approval=$(api approver GET "/runs/$run" | jq --raw-output '.nodes[] | select(.status == "waiting") | .approval_id')
hash=$(api approver GET "/approvals/$approval" | jq --raw-output .payload_hash)
api approver POST "/approvals/$approval/decision" "{\"decision\":\"approved\",\"payload_hash\":\"$hash\"}" >/dev/null
wait_for "$run" succeeded

echo "Nothing was lost."
