#!/bin/sh
# Один скрипт для сервера.
# Если пароль БД «плывёт»: RESET_DB=1 ./deploy/server-up.sh
set -eu
cd "$(dirname "$0")/.."

echo "==> Каталог: $PWD"

if [ ! -f .env ]; then
  echo "Нет файла .env. Сделайте: cp .env.example .env и заполните пароли." >&2
  exit 1
fi

# Убрать Windows CRLF — из-за \\r пароль БД и API расходятся.
if grep -q $'\r' .env; then
  echo "==> В .env были символы Windows CRLF — убираю"
  sed -i 's/\r$//' .env
fi

# Порт 8091 на этом сервере занят чужим python3.
if grep -q '^APP_PORT=' .env; then
  sed -i 's/^APP_PORT=.*/APP_PORT=18091/' .env
else
  echo 'APP_PORT=18091' >> .env
fi

# Снять кавычки у паролей, если кто-то написал PASSWORD="..."
sed -i -E 's/^(POSTGRES_PASSWORD)="([^"]*)"/\1=\2/' .env
sed -i -E "s/^(POSTGRES_PASSWORD)='([^']*)'/\\1=\\2/" .env
sed -i -E 's/^(MINIO_ROOT_PASSWORD)="([^"]*)"/\1=\2/' .env
sed -i -E "s/^(MINIO_ROOT_PASSWORD)='([^']*)'/\\1=\\2/" .env

db_pw=$(grep '^POSTGRES_PASSWORD=' .env | head -n1 | cut -d= -f2- || true)
if [ -z "$db_pw" ] || [ "$db_pw" = "change-me-db" ]; then
  echo "==> Ставлю новый простой пароль БД (в .env был пустой или из примера)"
  db_pw="ItemsDbPass2026"
  if grep -q '^POSTGRES_PASSWORD=' .env; then
    sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${db_pw}|" .env
  else
    echo "POSTGRES_PASSWORD=${db_pw}" >> .env
  fi
fi

case "$db_pw" in
  *[:/@\#\$\%\ \&]*)
    echo "Пароль БД содержит спецсимвол. Оставьте только буквы и цифры." >&2
    exit 1
    ;;
esac

if ! grep -q '^POSTGRES_USER=' .env; then echo 'POSTGRES_USER=items' >> .env; fi
if ! grep -q '^POSTGRES_DB=' .env; then echo 'POSTGRES_DB=items' >> .env; fi
sed -i 's/^POSTGRES_USER=.*/POSTGRES_USER=items/' .env
sed -i 's/^POSTGRES_DB=.*/POSTGRES_DB=items/' .env

# DATABASE_URL в файле тоже выровнять (на всякий случай; compose всё равно перекроет)
if grep -q '^DATABASE_URL=' .env; then
  sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql+psycopg://items:${db_pw}@db:5432/items|" .env
else
  echo "DATABASE_URL=postgresql+psycopg://items:${db_pw}@db:5432/items" >> .env
fi

root_pw=$(grep '^MINIO_ROOT_PASSWORD=' .env | head -n1 | cut -d= -f2- || true)
if [ -z "$root_pw" ] || [ "$root_pw" = "change-me-minio" ]; then
  root_pw="ItemsMinioPass2026"
  if grep -q '^MINIO_ROOT_PASSWORD=' .env; then
    sed -i "s|^MINIO_ROOT_PASSWORD=.*|MINIO_ROOT_PASSWORD=${root_pw}|" .env
  else
    echo "MINIO_ROOT_PASSWORD=${root_pw}" >> .env
  fi
fi
if grep -q '^MINIO_SECRET_KEY=' .env; then
  sed -i "s|^MINIO_SECRET_KEY=.*|MINIO_SECRET_KEY=${root_pw}|" .env
else
  echo "MINIO_SECRET_KEY=${root_pw}" >> .env
fi
if grep -q '^MINIO_ROOT_USER=' .env; then
  sed -i 's/^MINIO_ROOT_USER=.*/MINIO_ROOT_USER=items/' .env
else
  echo 'MINIO_ROOT_USER=items' >> .env
fi
if grep -q '^MINIO_ACCESS_KEY=' .env; then
  sed -i 's/^MINIO_ACCESS_KEY=.*/MINIO_ACCESS_KEY=items/' .env
else
  echo 'MINIO_ACCESS_KEY=items' >> .env
fi

echo "==> Останавливаю контейнеры"
docker compose down --remove-orphans || true

# По умолчанию на первой установке том БД лучше сбрасывать, если явно не запретили.
if [ "${RESET_DB:-1}" = "1" ]; then
  echo "==> Удаляю том Postgres (RESET_DB=${RESET_DB:-1})"
  docker volume rm items_pg_data 2>/dev/null || true
fi

echo "==> Собираю api без кэша слоя кода и поднимаю стек"
docker compose build --no-cache api
docker compose up -d --build

echo "==> Жду API 40 секунд"
sleep 40

echo "==> Статус"
docker compose ps -a

echo "==> Логи api (хвост)"
docker compose logs api --tail 80 || true

echo "==> Проверка пароля внутри контейнеров (без вывода секрета)"
docker compose exec -T db sh -c 'echo "db user=$POSTGRES_USER dbname=$POSTGRES_DB pw_len=${#POSTGRES_PASSWORD}"'
docker compose exec -T api sh -c 'python - <<"PY"
import os,re
u=os.environ.get("DATABASE_URL","")
m=re.match(r"postgresql\+psycopg://([^:]+):([^@]+)@", u)
print("api url_user=%s pw_len=%s host=%s" % ((m.group(1) if m else "?"), (len(m.group(2)) if m else 0), u.split("@")[-1] if "@" in u else u))
PY'

echo "==> Проверка HTTP"
if curl -sf http://127.0.0.1:18091/api/health; then
  echo
  echo "OK: http://127.0.0.1:18091/api/health отвечает"
else
  echo
  echo "FAIL: health не ответил. Полные логи:"
  docker compose logs api --tail 120 || true
  exit 1
fi

echo
echo "Дальше в Caddy: reverse_proxy 127.0.0.1:18091  и  systemctl reload caddy"
echo "Пароль БД сейчас в .env (POSTGRES_PASSWORD). Запомните его."
