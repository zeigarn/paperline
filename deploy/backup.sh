#!/usr/bin/env bash
# Saves the database and the documents: deploy/backup.sh <new folder>
set -euo pipefail
umask 077 # The backup contains everything that is worth protecting.
mkdir "${1:?Name a folder that does not exist yet}"
folder=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1 # Git Bash on Windows would change the paths of the containers.

# The database first: a document without a row does no harm, a row without its document does.
docker compose exec -T db pg_dump -U paperline --format=custom paperline >"$folder/database.dump"
docker compose exec -T api tar -C /data/documents -cf - . >"$folder/documents.tar"
echo "Saved in $folder"
