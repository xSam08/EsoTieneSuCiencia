#!/bin/sh
set -eu

# The official PostgreSQL entrypoint runs this only on a fresh data volume.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    --set=n8n_password="$N8N_DB_PASSWORD" --set=app_password="$APP_DB_PASSWORD" <<'SQL'
CREATE ROLE cp_n8n LOGIN PASSWORD :'n8n_password';
CREATE ROLE cp_app LOGIN PASSWORD :'app_password';

CREATE DATABASE cp_n8n OWNER cp_n8n;
CREATE DATABASE cp_app OWNER cp_app;

REVOKE CONNECT ON DATABASE cp_n8n FROM PUBLIC;
REVOKE CONNECT ON DATABASE cp_app FROM PUBLIC;
GRANT CONNECT ON DATABASE cp_n8n TO cp_n8n;
GRANT CONNECT ON DATABASE cp_app TO cp_app;
SQL
