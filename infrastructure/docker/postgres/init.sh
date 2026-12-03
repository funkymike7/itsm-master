#!/bin/bash
# Superuser bootstrap: roles, extensions, platform schema.
# Runs on first Compose volume init, and is re-runnable from CI against a live server.
set -euo pipefail

: "${ITSM_APP_PASSWORD:?ITSM_APP_PASSWORD is required}"
: "${ITSM_MIGRATOR_PASSWORD:?ITSM_MIGRATOR_PASSWORD is required}"

PSQL=(psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER:-postgres}" --dbname "${POSTGRES_DB:-itsm}")

"${PSQL[@]}" <<EOSQL
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

REVOKE CONNECT ON DATABASE itsm FROM PUBLIC;
GRANT CONNECT ON DATABASE itsm TO postgres;

DO \$\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'itsm_migrator') THEN
    CREATE ROLE itsm_migrator LOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'itsm_app') THEN
    CREATE ROLE itsm_app LOGIN NOBYPASSRLS;
  END IF;
END
\$\$;

ALTER ROLE itsm_migrator WITH LOGIN BYPASSRLS PASSWORD '${ITSM_MIGRATOR_PASSWORD}';
ALTER ROLE itsm_app WITH LOGIN NOBYPASSRLS NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD '${ITSM_APP_PASSWORD}';

GRANT CONNECT ON DATABASE itsm TO itsm_migrator, itsm_app;
GRANT CREATE ON DATABASE itsm TO itsm_migrator;

CREATE SCHEMA IF NOT EXISTS platform AUTHORIZATION itsm_migrator;
REVOKE ALL ON SCHEMA platform FROM PUBLIC;
REVOKE ALL ON SCHEMA platform FROM itsm_app;
GRANT USAGE, CREATE ON SCHEMA platform TO itsm_migrator;
EOSQL
