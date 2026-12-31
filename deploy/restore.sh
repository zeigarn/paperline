#!/usr/bin/env bash
# Restores a backup into an empty installation: deploy/restore.sh <folder>
set -euo pipefail
folder=$(cd "${1:?Name the folder of the backup}" && pwd)
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1 # Git Bash on Windows would change the paths of the containers.

docker compose up --detach --wait db
tables=$(docker compose exec -T db psql -U paperline -Atc \
  "select count(*) from information_schema.tables where table_schema = 'public'")
if [ "$tables" != 0 ]; then
  echo "The database is not empty. Nothing was changed." >&2
  exit 1
fi
docker compose exec -T db pg_restore -U paperline --dbname=paperline --exit-on-error \
  --single-transaction <"$folder/database.dump"
docker compose run --rm -T --no-deps api tar -C /data/documents -xf - <"$folder/documents.tar"
echo "Restored. Start the application with: docker compose up --detach"
