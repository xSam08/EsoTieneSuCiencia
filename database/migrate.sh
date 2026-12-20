#!/bin/sh
# Serialize migrations in one PostgreSQL session; each file commits atomically.
set -eu
export LC_ALL=C
: "${PGHOST:?}" "${PGDATABASE:?}" "${PGUSER:?}" "${PGPASSWORD:?}"
[ "$PGDATABASE" = cp_app ] && [ "$PGUSER" = cp_app ] || {
    echo "Refusing to migrate a database other than cp_app" >&2
    exit 1
}
cd /migrations/sql
plan=$(mktemp)
trap 'rm -f "$plan"' EXIT
cat > "$plan" <<'SQL'
SELECT pg_advisory_lock(84300213);
CREATE SCHEMA IF NOT EXISTS production;
CREATE TABLE IF NOT EXISTS production.schema_migrations (
    version text PRIMARY KEY,
    checksum text NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
    applied_at timestamptz NOT NULL DEFAULT now()
);
SQL
found=0
for file in *.sql; do
    [ -f "$file" ] || continue
    # Only safe, fixed-width sequential filenames can enter the plan.
    printf '%s\n' "$file" | grep -Eq '^[0-9]{4}_[a-z0-9_]+\.sql$' || {
        echo "Invalid migration name: $file" >&2
        exit 1
    }
    found=1
    checksum=$(sha256sum "$file" | cut -d ' ' -f 1)
    cat >> "$plan" <<SQL
SELECT EXISTS (SELECT 1 FROM production.schema_migrations WHERE version = '$file') AS applied,
       EXISTS (SELECT 1 FROM production.schema_migrations WHERE version = '$file' AND checksum = '$checksum') AS matches
\\gset
\\if :applied
    \\if :matches
        \\echo Already applied: $file
    \\else
        DO \$\$ BEGIN RAISE EXCEPTION 'Migration checksum mismatch: $file'; END; \$\$;
    \\endif
\\else
    \\echo Applying: $file
    BEGIN;
    \\i /migrations/sql/$file
    INSERT INTO production.schema_migrations(version, checksum) VALUES ('$file', '$checksum');
    COMMIT;
\\endif
SQL
done
[ "$found" = 1 ] || { echo "No migrations found" >&2; exit 1; }
printf '%s\n' 'SELECT pg_advisory_unlock(84300213);' >> "$plan"
psql -X --no-password --set=ON_ERROR_STOP=1 --file="$plan"
