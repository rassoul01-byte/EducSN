#!/usr/bin/env bash
# Tests backup_db.sh and verify_backup.sh on throw-away databases, in the CI and locally:
#   PG_ADMIN_URL=postgresql://postgres:postgres@localhost:5432 tools/test-backup.sh
# Run from the root of the repository, with the Python dependencies of the backend installed.
set -euo pipefail

: "${PG_ADMIN_URL:?PG_ADMIN_URL manquant}"
root="$(pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export BACKUP_PASSPHRASE="phrase-de-test-uniquement"

for db in backup_src backup_ok backup_empty; do
    psql "$PG_ADMIN_URL/postgres" -q -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $db" -c "CREATE DATABASE $db"
done
src="$PG_ADMIN_URL/backup_src"
(cd backend && DATABASE_URL="$src" alembic upgrade head)
psql "$src" -q -v ON_ERROR_STOP=1 -c "INSERT INTO schools (id, name, slug) VALUES ('s1', 'Donnee-Tres-Reconnaissable', 's1')"

file="$(BACKUP_DATABASE_URL="$src" bash "$root/tools/backup_db.sh" "$work")"
echo "ok: sauvegarde créée"

if grep -aq 'Donnee-Tres-Reconnaissable\|PGDMP' "$file"; then
    echo "ÉCHEC : la sauvegarde n'est pas chiffrée" >&2; exit 1
fi
echo "ok: fichier chiffré, aucune donnée lisible"

if BACKUP_PASSPHRASE="mauvaise-phrase" RESTORE_DATABASE_URL="$PG_ADMIN_URL/backup_empty" SOURCE_DATABASE_URL="$src" \
        bash "$root/tools/verify_backup.sh" "$file" 2>/dev/null; then
    echo "ÉCHEC : la mauvaise phrase a été acceptée" >&2; exit 1
fi
echo "ok: mauvaise phrase refusée"

RESTORE_DATABASE_URL="$PG_ADMIN_URL/backup_ok" SOURCE_DATABASE_URL="$src" bash "$root/tools/verify_backup.sh" "$file"
name="$(psql "$PG_ADMIN_URL/backup_ok" -Atc "SELECT name FROM schools WHERE id = 's1'")"
[ "$name" = "Donnee-Tres-Reconnaissable" ] || { echo "ÉCHEC : donnée absente après restauration" >&2; exit 1; }
echo "ok: données retrouvées après restauration"

# A check that cannot fail proves nothing: a table filled after the dump must be detected
psql "$src" -q -v ON_ERROR_STOP=1 -c "INSERT INTO classes (school_id, name, level) VALUES ('s1', '6ème A', '6ème')"
psql "$PG_ADMIN_URL/postgres" -q -v ON_ERROR_STOP=1 -c "DROP DATABASE backup_empty" -c "CREATE DATABASE backup_empty"
if RESTORE_DATABASE_URL="$PG_ADMIN_URL/backup_empty" SOURCE_DATABASE_URL="$src" bash "$root/tools/verify_backup.sh" "$file" 2>/dev/null; then
    echo "ÉCHEC : une table vidée n'a pas été détectée" >&2; exit 1
fi
echo "ok: une restauration incomplète est détectée"

echo "ALL BACKUP CHECKS PASSED"
