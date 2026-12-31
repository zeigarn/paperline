#!/usr/bin/env bash
# Checks with the running containers that a backup brings everything back. It deletes all data in
# between, so it wants to be asked explicitly: deploy/check-backup.sh --delete-everything
[ "${1:-}" = --delete-everything ] || { sed -n 2,3p "$0" >&2; exit 1; }
. "$(dirname "$0")/check-support.sh"

query() { docker compose exec -T db psql -U paperline -Atc "$1"; }
summary() {
  query "select (select count(*) from workflow_runs), (select count(*) from node_runs),
    (select count(*) from approval_requests), (select count(*) from records), (select count(*) from documents),
    (select count(*) from audit_events), (select md5(string_agg(encode(payload_hash, 'hex'), '' order by id)) from approval_requests)"
}

folder=$(mktemp -d)/backup
before=$(summary)
echo "Before: $before"
./deploy/backup.sh "$folder"

echo "A backup is never restored over existing data."
if ./deploy/restore.sh "$folder"; then exit 1; fi

echo "Delete everything, restore, start again."
docker compose --profile demo down --volumes
./deploy/restore.sh "$folder"
start_all
echo "After:  $(summary)"
[ "$(summary)" = "$before" ]

echo "Documents can be read, and new ones can be stored."
sign_in operator
IFS='|' read -r document hash < <(query "select id, encode(sha256, 'hex') from documents order by created_at limit 1")
[ "$(api operator GET "/documents/$document/content" | sha256sum | cut -d ' ' -f 1)" = "$hash" ]
curl --silent --show-error --fail-with-body --cookie "$cookies/operator" --header "Origin: $url" \
  --form "file=@samples/invoices/invoice-aurora.pdf" "$url/api/v1/documents" >/dev/null

echo "Everything is back."
