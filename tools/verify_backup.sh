#!/usr/bin/env bash
# Proves that a backup can really be restored: decrypts it, restores it into an EMPTY throw-away
# database and compares it with the source. A backup that was never restored is only a hope.
#
#   BACKUP_PASSPHRASE=... RESTORE_DATABASE_URL=... SOURCE_DATABASE_URL=... tools/verify_backup.sh <file>
#
# Compares the structure, not the figures: rows may be added between the dump and this check.
# Prints no data and no count: logs are read by more people than the data should be.
set -euo pipefail

: "${BACKUP_PASSPHRASE:?BACKUP_PASSPHRASE manquant}"
: "${RESTORE_DATABASE_URL:?RESTORE_DATABASE_URL manquant}"
: "${SOURCE_DATABASE_URL:?SOURCE_DATABASE_URL manquant}"
file="${1:?Usage: verify_backup.sh <fichier .dump.gpg>}"

gpg --batch --quiet --no-symkey-cache --pinentry-mode loopback --passphrase-fd 3 --decrypt "$file" 3<<<"$BACKUP_PASSPHRASE" \
    | pg_restore --dbname="$RESTORE_DATABASE_URL" --schema=public --exit-on-error --no-owner --no-privileges

tables() { psql "$1" -v ON_ERROR_STOP=1 -Atc "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"; }
source_tables="$(tables "$SOURCE_DATABASE_URL")"
restored_tables="$(tables "$RESTORE_DATABASE_URL")"

if [ -z "$source_tables" ] || [ "$source_tables" != "$restored_tables" ]; then
    echo "ÉCHEC : les tables restaurées diffèrent de celles de la base source." >&2
    exit 1
fi

version() { psql "$1" -v ON_ERROR_STOP=1 -Atc "SELECT version_num FROM alembic_version"; }
if [ "$(version "$SOURCE_DATABASE_URL")" != "$(version "$RESTORE_DATABASE_URL")" ]; then
    echo "ÉCHEC : la version du schéma restauré diffère de celle de la source." >&2
    exit 1
fi

has_rows() { psql "$1" -v ON_ERROR_STOP=1 -Atc "SELECT EXISTS (SELECT 1 FROM public.\"$2\")"; }
while read -r table; do
    if [ "$(has_rows "$SOURCE_DATABASE_URL" "$table")" = "t" ] && [ "$(has_rows "$RESTORE_DATABASE_URL" "$table")" != "t" ]; then
        echo "ÉCHEC : la table $table est vide après restauration, pas dans la source." >&2
        exit 1
    fi
done <<< "$source_tables"

echo "Restauration vérifiée : mêmes tables, même version du schéma, aucune table vidée."
