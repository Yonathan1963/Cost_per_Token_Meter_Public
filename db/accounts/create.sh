#!/bin/sh
# One database account per service (F-10), for docker compose. Runs on every start with the PostgreSQL superuser, so that
# it also reaches databases that already exist. `ctm migrate` then sets the rights of these accounts (src/ctm/accounts.py).
set -eu
export PGHOST="${PGHOST:-db}" PGUSER="${PGUSER:-postgres}"
tries=0
until psql -qAtc "SELECT 1" ctm >/dev/null 2>&1; do   # on the first start the database restarts once
  tries=$((tries + 1))
  if [ "$tries" -ge 30 ]; then
    echo "cannot sign in to PostgreSQL as $PGUSER: does POSTGRES_PASSWORD match the password the database was created with?" >&2
    exit 1
  fi
  sleep 2
done
account() {
  psql -q -v ON_ERROR_STOP=1 -v name="$1" -v password="$2" ctm <<'EOSQL'
SELECT format('CREATE ROLE %I', :'name') WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'name') \gexec
ALTER ROLE :"name" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'password';
EOSQL
}
account ctm_api "$CTM_DB_API_PASSWORD"
account ctm_worker "$CTM_DB_WORKER_PASSWORD"
account ctm_collector "$CTM_DB_COLLECTOR_PASSWORD"
echo "database accounts ctm_api, ctm_worker and ctm_collector are ready"
