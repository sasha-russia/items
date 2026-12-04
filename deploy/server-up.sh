#!/bin/sh
# Один скрипт для сервера: подтянуть compose без ложных healthcheck и поднять стек.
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
if [ -n "$db_pw" ]; then
  # Переписать DATABASE_URL с тем же паролем (простой случай без спецсимволов в пароле).
  sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql+psycopg://items:${db_pw}@db:5432/items|" .env
fi

echo "==> Поднимаю контейнеры"
docker compose down --remove-orphans || true
docker compose up -d --build

echo "==> Жду API 25 секунд"
sleep 25

echo "==> Статус"
docker compose ps -a

echo "==> Логи api (хвост)"
docker compose logs api --tail 60 || true

echo "==> Проверка"
if curl -sf http://127.0.0.1:18091/api/health; then
  echo
  echo "OK: http://127.0.0.1:18091/api/health отвечает"
else
  echo
  echo "FAIL: health не ответил. Смотрите логи выше."
  echo "Проверка api изнутри:"
  docker compose exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/health').read())" || true
  exit 1
fi

echo
echo "Дальше в Caddy: reverse_proxy 127.0.0.1:18091  и  systemctl reload caddy"
