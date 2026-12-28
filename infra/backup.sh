#!/usr/bin/env bash
# Run from the Compose project directory. Only restore archives from trusted sources.
set -euo pipefail
umask 077
db() { docker compose exec -T db "$@"; }
case "${1:-}" in
  backup)
    dir=${BACKUP_DIR:-backups}
    mkdir -p "$dir"
    tmp=$(mktemp "$dir/resolve.XXXXXXXX")
    trap 'rm -f "$tmp"' EXIT
    db pg_dump -Fc -U resolve -d resolve > "$tmp"
    db pg_restore --list < "$tmp" >/dev/null
    mv "$tmp" "$tmp.dump"
    echo "$tmp.dump"
    ;;
  drill)
    test -s "${2:?provide a trusted dump}"
    target="restore_test_$$_$RANDOM"
    db createdb -U resolve "$target"
    trap 'db dropdb -U resolve "$target"' EXIT
    db pg_restore -U resolve --no-owner --no-acl --exit-on-error -d "$target" < "$2"
    db psql -X -v ON_ERROR_STOP=1 -U resolve -d "$target" <<'SQL'
SELECT version_num FROM alembic_version;
SELECT count(*) AS restored_tickets FROM tickets;
DO $$ BEGIN
IF EXISTS (SELECT a.id FROM ticket_actions a LEFT JOIN transactions t ON a.id=t.action_id
 WHERE a.kind='refund' GROUP BY a.id,a.amount HAVING count(t.account)<>2 OR sum(t.signed_amount)<>0 OR max(t.signed_amount)<>a.amount)
THEN RAISE EXCEPTION 'invalid refund journal'; END IF;
END $$;
SQL
    ;;
  *) echo 'Use backup or drill PATH' >&2; exit 2 ;;
esac
