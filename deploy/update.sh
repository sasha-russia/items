#!/bin/sh
# Пересборка и перезапуск на сервере. Код уже должен быть обновлён:
# deploy.yml сначала делает git reset, потом запускает этот скрипт
# (git не трогаем здесь, чтобы файл не менялся, пока sh его читает).
# Руками: git pull && sh deploy/update.sh
set -eu
cd "$(dirname "$0")/.."

prev=${1:-}
port=$(grep '^APP_PORT=' .env 2>/dev/null | cut -d= -f2- || true)
port=${port:-18091}

echo "==> Память до сборки"
free -m || true

echo "==> Коммит: $(git rev-parse --short HEAD)"

echo "==> Дамп базы перед выкатом (миграции применятся при старте api)"
mkdir -p backups
if docker compose ps --status running --services 2>/dev/null | grep -qx db; then
  stamp=$(date +%Y%m%d-%H%M%S)
  docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
    > "backups/predeploy-$stamp.dump"
  echo "backups/predeploy-$stamp.dump"
  # Храним 10 последних дампов перед выкатом.
  ls -1t backups/predeploy-*.dump 2>/dev/null | tail -n +11 | xargs -r rm -f
else
  echo "db не запущена — дамп пропущен"
fi

echo "==> Сборка по одному образу (экономим память)"
docker compose build api
docker compose build web

echo "==> Перезапуск"
docker compose up -d

echo "==> Жду /api/health на 127.0.0.1:$port"
ok=
for i in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:$port/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 3
done

echo "==> Уборка"
docker image prune -f >/dev/null || true
docker builder prune -f --filter until=168h >/dev/null || true
free -m || true

if [ -z "$ok" ]; then
  echo "Приложение не ответило на 127.0.0.1:$port" >&2
  docker compose ps -a
  docker compose logs api --tail 80 || true
  [ -n "$prev" ] && echo "Откат: git reset --hard $prev && sh deploy/update.sh" >&2
  exit 1
fi
echo "OK"
