#!/bin/sh
# Восстановление на этом или новом сервере.
# Использование: scripts/restore.sh backups/db-....dump backups/minio-....tgz
set -eu
cd "$(dirname "$0")/.."

if [ "$#" -ne 2 ]; then
  echo "Нужны два файла: дамп Postgres и архив MinIO" >&2
  exit 1
fi

db_dump=$1
minio_archive=$2

docker compose up -d db minio
docker compose exec -T db pg_restore -U "${POSTGRES_USER:-items}" -d "${POSTGRES_DB:-items}" --clean --if-exists < "$db_dump"

docker compose stop minio
docker run --rm \
  -v items_minio_data:/data \
  -v "$PWD":/src \
  alpine:3.20 \
  sh -c 'rm -rf /data/* && tar -C /data -xzf "/src/'"$minio_archive"'"'
docker compose up -d

echo "Готово. Проверьте вход и пару фотографий."
