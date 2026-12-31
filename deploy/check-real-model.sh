#!/usr/bin/env bash
# One invoice from the upload to the receiver of the webhook, read by a real model instead of stored
# answers. It wants an installation that was started with `--profile demo` and
# PAPERLINE_AI_PROVIDER=ollama, and it takes minutes without a graphics card.
. "$(dirname "$0")/check-support.sh"

file=${1:-samples/invoices/invoice-aurora.pdf}
sign_in operator
sign_in approver
workflow=$(api operator GET /workflows | jq --raw-output '.[] | select(.name == "Invoice approval") | .id')

echo "1. Upload $file and start the workflow."
document=$(curl --silent --show-error --fail-with-body --cookie "$cookies/operator" --header "Origin: $url" \
  --form "file=@$file" "$url/api/v1/documents" | jq --raw-output .id)
KEY=$(cat /proc/sys/kernel/random/uuid)
run=$(api operator POST "/workflows/$workflow/runs" "{\"document_id\":\"$document\"}" | jq --raw-output .id)

echo "2. The model reads it. The step has its normal time limit."
for _ in $(seq 280); do
  [ "$(status "$run")" = running ] || break
  sleep 5
done
detail=$(api operator GET "/runs/$run")
echo "$detail" | jq --compact-output '.nodes[] | select(.type == "ai.extract")
  | {status, attempts: [.attempts[] | {outcome, error_code, calls: [.ai_calls[] | {provider, model, status, duration_ms, input_tokens, output_tokens}]}]}'
[ "$(jq --raw-output .status <<<"$detail")" = waiting ]
[ "$(jq --raw-output '[.nodes[].attempts[].ai_calls[].provider] | unique | join(",")' <<<"$detail")" = ollama ]

echo "3. The approver sees these values."
approval=$(jq --raw-output '.nodes[] | select(.status == "waiting") | .approval_id' <<<"$detail")
request=$(api approver GET "/approvals/$approval")
jq --raw-output '.fields[] | "   \(.label): \(.value)"' <<<"$request"
[ "$(curl --silent "http://localhost:${PAPERLINE_RECEIVER_PORT:-9099}/" | jq '.messages | length')" = 0 ]

echo "4. Approve them. The receiver gets exactly these values."
# This check approves whatever the model has read. A person must never do that.
api approver POST "/approvals/$approval/decision" \
  "{\"decision\":\"approved\",\"payload_hash\":\"$(jq --raw-output .payload_hash <<<"$request")\"}" >/dev/null
for _ in $(seq 60); do
  [ "$(status "$run")" = succeeded ] && break
  sleep 1
done
[ "$(status "$run")" = succeeded ]
messages=$(curl --silent "http://localhost:${PAPERLINE_RECEIVER_PORT:-9099}/")
jq '.messages' <<<"$messages"
approved=$(jq --sort-keys --compact-output '[.fields[] | {(.key): .value}] | add' <<<"$request")
jq --exit-status --argjson approved "$approved" '
  (.messages | length) == 1 and .messages[0].requests == 1
  and (.messages[0].data | del(.approved_by) | to_entries | all(.value == $approved[.key]))' <<<"$messages"

echo "The approved values of a real model arrived once."
