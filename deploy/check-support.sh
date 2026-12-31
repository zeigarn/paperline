# Shared by the checks. They need the running containers with demo data, curl and jq.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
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
start_all() { docker compose up --detach --wait --scale worker=3 api web worker receiver; }
