#!/bin/bash
# Read-only role for the REST API. Safe to run again on an existing database
# (it then also updates the password, see hub/README.md).
set -euo pipefail

: "${RESTAPI_DB_USER:?RESTAPI_DB_USER must be set}"
: "${RESTAPI_DB_PASSWORD:?RESTAPI_DB_PASSWORD must be set}"

# Values go in as psql variables and are quoted by format(%I/%L), so a quote
# in a password can't break or inject into the SQL.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v restapi_user="$RESTAPI_DB_USER" \
    -v restapi_password="$RESTAPI_DB_PASSWORD" \
    -v db="$POSTGRES_DB" <<-'EOSQL'
    SELECT format('CREATE ROLE %I WITH LOGIN', :'restapi_user')
    WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'restapi_user') \gexec
    SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'restapi_user', :'restapi_password') \gexec

    SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'restapi_user') \gexec
    SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'restapi_user') \gexec
    SELECT format('GRANT SELECT ON air_measurements TO %I', :'restapi_user') \gexec
EOSQL
