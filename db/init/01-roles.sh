#!/bin/sh
# Runs once when the local PostgreSQL container is created (docker compose).
# The application role must NOT be a superuser: superusers bypass row-level security.
set -e
psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER:-postgres}" <<EOSQL
CREATE ROLE ctm LOGIN PASSWORD '${CTM_DB_PASSWORD:-ctm}' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE DATABASE ctm OWNER ctm;
EOSQL
