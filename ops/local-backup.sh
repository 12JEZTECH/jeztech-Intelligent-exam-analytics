#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${DATABASE_URL:?Set PostgreSQL connection in protected environment}"
: "${BACKUP_MOUNT:?Set external mount point}"
: "${BACKUP_AGE_RECIPIENT:?Set age public key}"
[[ "$DATABASE_URL" == postgres* ]] || exit 1
mountpoint -q "$BACKUP_MOUNT" || { echo "External storage not mounted"; exit 1; }
dest="$BACKUP_MOUNT/JEZTECH-backups"
mkdir -p "$dest"
chmod 700 "$dest"
exec 9>"$dest/.backup.lock"
flock -n 9 || exit 1
tmp=$(mktemp -d)
stage=$(mktemp -d "$dest/.pending.XXXXXXXX")
trap 'rm -rf -- "$tmp" "$stage"' EXIT
stamp=$(date -u +%Y%m%dT%H%M%SZ)
file="jeztech-$stamp.dump.age"
pg_dump --format=custom --no-owner --no-acl --dbname="$DATABASE_URL" --file="$tmp/database.dump"
pg_restore --list "$tmp/database.dump" > "$tmp/catalog"
test -s "$tmp/catalog"
age -r "$BACKUP_AGE_RECIPIENT" -o "$stage/$file" "$tmp/database.dump"
(cd "$stage" && sha256sum "$file" > "$file.sha256" && sha256sum -c "$file.sha256")
sync
test ! -e "$dest/$stamp"
mv -T "$stage" "$dest/$stamp"
sync
(cd "$dest/$stamp" && sha256sum -c "$file.sha256")
echo "Verified encrypted backup: $stamp"
