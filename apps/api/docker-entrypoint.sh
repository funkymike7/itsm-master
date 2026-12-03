#!/bin/sh
set -eu
alembic -c /app/migrations/alembic.ini upgrade head
python -m itsm_api.devseed
exec uvicorn itsm_api.main:app --host 0.0.0.0 --port 8000
