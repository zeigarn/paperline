#!/usr/bin/env bash
# Checks with the running containers that no work is lost if every process stops.
# Needs: the running containers with demo data, curl and jq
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
wait_for() { # wait_for <run> <status> [seconds]
  for _ in $(seq "${3:-60}"); do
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
docker compose up --detach --wait --scale worker=3 api web worker receiver
wait_for "$run" waiting

echo "3. Kill everything while the run waits for a person."
docker compose kill
docker compose up --detach --wait --scale worker=3 api web worker receiver
[ "$(status "$run")" = waiting ]

echo "4. A person decides, and the run ends."
approval=$(api approver GET "/runs/$run" | jq --raw-output '.nodes[] | select(.status == "waiting") | .approval_id')
hash=$(api approver GET "/approvals/$approval" | jq --raw-output .payload_hash)
api approver POST "/approvals/$approval/decision" "{\"decision\":\"approved\",\"payload_hash\":\"$hash\"}" >/dev/null
wait_for "$run" succeeded

echo "5. Kill the workers while they wait for the answer of a webhook."
sign_in admin
destination=$(api admin POST /destinations "{\"name\":\"Slow $(date +%s)\",
  \"url\":\"http://receiver:9000/?wait=20\",\"secret_name\":\"WEBHOOK_SECRET_DEMO\"}" | jq --raw-output .id)
workflow=$(api admin POST /workflows "$(jq --null-input --arg destination "$destination" '{
  name: "Restart check",
  graph: {
    nodes: [
      {id: "start", type: "trigger.manual", name: "Start", config: {fields: [{key: "text", label: "Text"}]}},
      {id: "send", type: "webhook.send", name: "Send", config: {
        destination_id: $destination, data: {text: {"$ref": "nodes.start.output.text"}}}}
    ],
    edges: [{source: "start", port: "out", target: "send"}]
  }}')" | jq --raw-output .id)
api admin POST "/workflows/$workflow/versions" '{"revision":1}' >/dev/null
KEY=$(cat /proc/sys/kernel/random/uuid)
marker="check-$KEY"
run=$(api operator POST "/workflows/$workflow/runs" "{\"input\":{\"text\":\"$marker\"}}" | jq --raw-output .id)
received() { # how many requests with this content arrived, and how many different messages they were
  curl --silent "http://localhost:${PAPERLINE_RECEIVER_PORT:-9099}/" | jq --compact-output \
    --arg marker "$marker" '[.messages[] | select(.data.text == $marker)] | [map(.requests) | add, length]'
}
for _ in $(seq 30); do [ "$(received)" = "[1,1]" ] && break; sleep 0.5; done
[ "$(received)" = "[1,1]" ]
docker compose kill worker
docker compose up --detach --wait --scale worker=3 api web worker receiver
wait_for "$run" succeeded 120
echo "Requests and different messages: $(received)"
[ "$(received)" = "[2,1]" ]

echo "Nothing was lost."
