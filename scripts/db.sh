#!/bin/sh
# Usage: scripts/db.sh reset    rebuild the database from schema.sql + sample-data.sql (deletes current data)
#        scripts/db.sh console  open the SQLite console on the database
set -e
cd "$(dirname "$0")/.."
DB="${MY_DAIRY_DB:-src/database/database.db}"

case "$1" in
  reset)
    rm -f "$DB"
    sqlite3 "$DB" < src/database/schema.sql
    sqlite3 "$DB" < src/database/sample-data.sql
    echo "Rebuilt $DB with sample data."
    ;;
  console)
    sqlite3 -header -column "$DB"
    ;;
  *)
    echo "Usage: scripts/db.sh reset|console" >&2
    exit 1
    ;;
esac
