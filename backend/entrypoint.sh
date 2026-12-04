#!/bin/sh
set -eu
cd /app

echo "Жду Postgres и применяю миграции..."
n=0
until python -m alembic upgrade head; do
  n=$((n + 1))
  if [ "$n" -gt 45 ]; then
    echo "Не удалось применить миграции" >&2
    exit 1
  fi
  sleep 2
done

echo "Сидирую данные и бакет фото..."
n=0
until python -m app.seed; do
  n=$((n + 1))
  if [ "$n" -gt 45 ]; then
    echo "Не удалось выполнить seed (проверьте DATABASE_URL и пароли MinIO/Silo)" >&2
    exit 1
  fi
  sleep 2
done

echo "Запускаю API..."
# Несколько процессов: выгрузки и ZIP наклеек не блокируют остальных.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${API_WORKERS:-3}" --proxy-headers --forwarded-allow-ips=*
