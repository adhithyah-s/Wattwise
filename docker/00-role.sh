#!/bin/sh
# Create the non-owner runtime role before the schema script grants it data permissions.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_password="$WATTWISE_APP_PASSWORD" <<'SQL'
CREATE ROLE wattwise_app LOGIN PASSWORD :'app_password';
SQL
