#!/bin/bash
# Least-privilege role for the outdoor service (INSERT into
# outdoor_measurements, nothing else), plus read access for the REST API.
# Safe to run again on an existing database (see hub/README.md).
set -euo pipefail

: "${OUTDOOR_DB_USER:?OUTDOOR_DB_USER must be set}"
: "${OUTDOOR_DB_PASSWORD:?OUTDOOR_DB_PASSWORD must be set}"
: "${RESTAPI_DB_USER:?RESTAPI_DB_USER must be set}"

# Values go in as psql variables and are quoted by format(%I/%L), so a quote
# in a password can't break or inject into the SQL.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v outdoor_user="$OUTDOOR_DB_USER" \
    -v outdoor_password="$OUTDOOR_DB_PASSWORD" \
    -v restapi_user="$RESTAPI_DB_USER" \
    -v db="$POSTGRES_DB" <<-'EOSQL'
    SELECT format('CREATE ROLE %I WITH LOGIN', :'outdoor_user')
    WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'outdoor_user') \gexec
    SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'outdoor_user', :'outdoor_password') \gexec

    SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'outdoor_user') \gexec
    SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'outdoor_user') \gexec
    SELECT format('GRANT INSERT ON outdoor_measurements TO %I', :'outdoor_user') \gexec
    -- Naming the conflict target in "ON CONFLICT (time) DO NOTHING" needs
    -- SELECT on that column - and only on that one.
    SELECT format('GRANT SELECT (time) ON outdoor_measurements TO %I', :'outdoor_user') \gexec

    SELECT format('GRANT SELECT ON outdoor_measurements TO %I', :'restapi_user') \gexec
EOSQL
