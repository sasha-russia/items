#!/bin/sh
# Один скрипт для сервера: выровнять .env и поднять стек.
# Если пароль БД когда-то меняли: RESET_DB=1 ./deploy/server-up.sh
set -eu
cd "$(dirname "$0")/.."

echo "==> Каталог: $PWD"

if [ ! -f .env ]; then
  echo "Нет файла .env. Сделайте: cp .env.example .env и заполните пароли." >&2
  exit 1
fi

# Порт 8091 на этом сервере занят чужим python3.
if grep -q '^APP_PORT=' .env; then
  sed -i 's/^APP_PORT=.*/APP_PORT=18091/' .env
else
  echo 'APP_PORT=18091' >> .env
fi

# Пароли MinIO в API и в сервисе хранилища должны совпадать.
root_pw=$(grep '^MINIO_ROOT_PASSWORD=' .env | cut -d= -f2- || true)
secret_pw=$(grep '^MINIO_SECRET_KEY=' .env | cut -d= -f2- || true)
if [ -n "$root_pw" ] && [ -n "$secret_pw" ] && [ "$root_pw" != "$secret_pw" ]; then
  echo "ВНИМАНИЕ: MINIO_ROOT_PASSWORD и MINIO_SECRET_KEY разные. Выравниваю SECRET_KEY по ROOT_PASSWORD."
  sed -i "s|^MINIO_SECRET_KEY=.*|MINIO_SECRET_KEY=$root_pw|" .env
fi

db_pw=$(grep '^POSTGRES_PASSWORD=' .env | cut -d= -f2- || true)
if [ -z "$db_pw" ]; then
  echo "В .env нет POSTGRES_PASSWORD" >&2
  exit 1
fi
case "$db_pw" in
  *[:/@\#\$\%]*)
    echo "Пароль БД содержит спецсимвол. Используйте только буквы и цифры." >&2
    exit 1
    ;;
esac

# DATABASE_URL всегда из POSTGRES_PASSWORD — иначе api и db расходятся.
if grep -q '^DATABASE_URL=' .env; then
  sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql+psycopg://items:${db_pw}@db:5432/items|" .env
else
  echo "DATABASE_URL=postgresql+psycopg://items:${db_pw}@db:5432/items" >> .env
fi

echo "==> Останавливаю контейнеры"
docker compose down --remove-orphans || true

if [ "${RESET_DB:-0}" = "1" ]; then
  echo "==> RESET_DB=1: удаляю том Postgres (данные БД будут созданы заново)"
  docker volume rm items_pg_data 2>/dev/null || docker volume rm "$(docker volume ls -q | grep '_pg_data$' | head -n1)" 2>/dev/null || true
fi

echo "==> Поднимаю контейнеры"
docker compose up -d --build

echo "==> Жду API 35 секунд"
sleep 35

echo "==> Статус"
docker compose ps -a

echo "==> Логи api (хвост)"
docker compose logs api --tail 80 || true

echo "==> Проверка"
if curl -sf http://127.0.0.1:18091/api/health; then
  echo
  echo "OK: http://127.0.0.1:18091/api/health отвечает"
else
  echo
  echo "FAIL: health не ответил."
  if docker compose logs api 2>/dev/null | grep -q 'password authentication failed'; then
    echo
    echo "Причина: пароль Postgres не совпадает с томом данных."
    echo "На пустой установке выполните:"
    echo "  RESET_DB=1 ./deploy/server-up.sh"
  fi
  exit 1
fi

echo
echo "Дальше в Caddy: reverse_proxy 127.0.0.1:18091  и  systemctl reload caddy"
