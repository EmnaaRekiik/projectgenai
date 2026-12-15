#!/bin/sh
# Executed by the official postgres image only when initializing a NEW volume.
# Subshell prevents changes to the parent entrypoint shell.
(
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv migration_password MIGRATION_PASSWORD
\getenv app_password APP_PASSWORD
\getenv retention_password RETENTION_PASSWORD
\getenv database_name POSTGRES_DB
CREATE EXTENSION IF NOT EXISTS vector;
CREATE ROLE sc_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'migration_password';
CREATE ROLE sc_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'app_password';
CREATE ROLE sc_retention LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'retention_password';
REVOKE ALL ON DATABASE :"database_name" FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"database_name" TO sc_migrator, sc_app, sc_retention;
GRANT USAGE, CREATE ON SCHEMA public TO sc_migrator;
GRANT USAGE ON SCHEMA public TO sc_app, sc_retention;
SQL
)
