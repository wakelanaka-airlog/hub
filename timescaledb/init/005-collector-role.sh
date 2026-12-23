#!/bin/bash
# Least-privilege role for the collector: INSERT into (and SELECT from)
# air_measurements, nothing else - it used to connect as the database
# superuser. Safe to run
# again on an existing database (it then also updates the password, see
# hub/README.md).
set -euo pipefail

: "${COLLECTOR_DB_USER:?COLLECTOR_DB_USER must be set}"
: "${COLLECTOR_DB_PASSWORD:?COLLECTOR_DB_PASSWORD must be set}"

# Values go in as psql variables and are quoted by format(%I/%L), so a quote
# in a password can't break or inject into the SQL.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v collector_user="$COLLECTOR_DB_USER" \
    -v collector_password="$COLLECTOR_DB_PASSWORD" \
    -v db="$POSTGRES_DB" <<-'EOSQL'
    -- Older .env files name the superuser "collector": reusing that name here
    -- would reset the superuser's password and keep the collector all-powerful.
    -- (An error, so ON_ERROR_STOP makes the script fail.)
    SELECT 'DO $$ BEGIN RAISE EXCEPTION ''COLLECTOR_DB_USER names a superuser - choose a new role name (see hub/README.md)''; END $$'
    WHERE EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'collector_user' AND rolsuper) \gexec

    SELECT format('CREATE ROLE %I WITH LOGIN', :'collector_user')
    WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'collector_user') \gexec
    SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'collector_user', :'collector_password') \gexec

    SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'collector_user') \gexec
    SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'collector_user') \gexec
    SELECT format('GRANT INSERT ON air_measurements TO %I', :'collector_user') \gexec
    -- Naming the conflict target in "ON CONFLICT (room, time) DO NOTHING"
    -- needs SELECT. Table-level, not SELECT (room, time): TimescaleDB copies
    -- column grants by name to its internal compressed table, which failed
    -- on a database built by the older migrations ('column "room" of
    -- relation "_compressed_hypertable_2" does not exist').
    SELECT format('GRANT SELECT ON air_measurements TO %I', :'collector_user') \gexec
EOSQL
