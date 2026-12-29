#!/bin/sh
set -e

# When running as a Home Assistant add-on, options are provided in /data/options.json.
if [ -f /data/options.json ]; then
  export BIBLIOMIA_DEFAULT_OWNER_NAME="${BIBLIOMIA_DEFAULT_OWNER_NAME:-$(python -c 'import json; print(json.load(open("/data/options.json")).get("default_owner_name",""))')}"
  export BIBLIOMIA_OWNER_PERSONS="${BIBLIOMIA_OWNER_PERSONS:-$(python -c 'import json; print(json.dumps(json.load(open("/data/options.json")).get("owner_persons", [])))')}"
  export BIBLIOMIA_HOUSEHOLD_MEMBERS="${BIBLIOMIA_HOUSEHOLD_MEMBERS:-$(python -c 'import json; print(json.dumps(json.load(open("/data/options.json")).get("household_members", [])))')}"
  export BIBLIOMIA_GOOGLE_BOOKS_API_KEY="${BIBLIOMIA_GOOGLE_BOOKS_API_KEY:-$(python -c 'import json; v=json.load(open("/data/options.json")).get("google_books_api_key",""); print(v or "")')}"
  export BIBLIOMIA_HARDCOVER_API_TOKEN="${BIBLIOMIA_HARDCOVER_API_TOKEN:-$(python -c 'import json; v=json.load(open("/data/options.json")).get("hardcover_api_token",""); print(v or "")')}"
  export BIBLIOMIA_METADATA_TIMEOUT_SECONDS="${BIBLIOMIA_METADATA_TIMEOUT_SECONDS:-$(python -c 'import json; print(json.load(open("/data/options.json")).get("metadata_timeout_seconds",5))')}"
  export BIBLIOMIA_GUEST_ACCESS="${BIBLIOMIA_GUEST_ACCESS:-$(python -c 'import json; print(json.load(open("/data/options.json")).get("guest_access","checkout_only"))')}"
  export BIBLIOMIA_DATABASE_URL="${BIBLIOMIA_DATABASE_URL:-sqlite:////data/bibliomia.db}"
fi

export BIBLIOMIA_DATABASE_URL="${BIBLIOMIA_DATABASE_URL:-sqlite:////data/bibliomia.db}"

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
