#!/usr/bin/env bash
# Encrypted dump of the application's data (schema "public").
#
#   BACKUP_DATABASE_URL=... BACKUP_PASSPHRASE=... tools/backup_db.sh <output directory>
#
# The dump never touches the disk unencrypted. Prints only the name of the file:
# logs are read by more people than the data should be.
set -euo pipefail

: "${BACKUP_DATABASE_URL:?BACKUP_DATABASE_URL manquant : voir la section Sauvegardes du README}"
: "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE manquant : voir la section Sauvegardes du README}"
out_dir="${1:?Usage: backup_db.sh <dossier de sortie>}"
mkdir -p "$out_dir"
file="$out_dir/educsn_$(date -u +%Y%m%d_%H%M).dump.gpg"

pg_dump --dbname="$BACKUP_DATABASE_URL" --format=custom --schema=public --no-owner --no-privileges \
    | gpg --batch --yes --no-symkey-cache --pinentry-mode loopback --passphrase-fd 3 \
          --symmetric --cipher-algo AES256 --output "$file" 3<<<"$BACKUP_PASSPHRASE"

test -s "$file"
echo "$file"
