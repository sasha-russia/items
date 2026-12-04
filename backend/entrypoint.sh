#!/bin/sh
set -eu
cd /app
n=0
until python -m alembic upgrade head; do
  n=$((n + 1))
  if [ "$n" -gt 30 ]; then
    echo "Не удалось применить миграции" >&2
    exit 1
  fi
  sleep 2
done
python -m app.seed
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*
