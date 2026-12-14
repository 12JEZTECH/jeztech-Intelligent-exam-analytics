#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${DATABASE_URL:?Configure database connection securely}"
: "${BACKUP_S3_URI:?Configure private external S3 bucket/prefix}"
: "${BACKUP_AGE_RECIPIENT:?Configure age public encryption key}"
[[ "$DATABASE_URL" == postgres* ]] || { echo "PostgreSQL required"; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
stamp=$(date -u +%Y%m%dT%H%M%SZ)
file="jeztech-${stamp}.dump.age"
pg_dump --format=custom --no-owner --no-acl --dbname="$DATABASE_URL" --file="$tmp/db.dump"
pg_restore --list "$tmp/db.dump" > "$tmp/catalog"
test -s "$tmp/catalog"
age -r "$BACKUP_AGE_RECIPIENT" -o "$tmp/$file" "$tmp/db.dump"
(cd "$tmp" && sha256sum "$file" > "$file.sha256")
dest="${BACKUP_S3_URI%/}"
aws s3 cp "$tmp/$file" "$dest/$file" --only-show-errors
aws s3 cp "$tmp/$file.sha256" "$dest/$file.sha256" --only-show-errors
aws s3 cp "$dest/$file" "$tmp/verified.age" --only-show-errors
cmp "$tmp/$file" "$tmp/verified.age"
echo "Encrypted backup uploaded and verified: $stamp"
