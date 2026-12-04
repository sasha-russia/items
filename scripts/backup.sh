#!/bin/sh
# Снимок базы и фото. Оба файла нужны для переезда.
set -eu
cd "$(dirname "$0")/.."
mkdir -p backups
stamp=$(date +%Y%m%d-%H%M%S)

docker compose exec -T db pg_dump -U "${POSTGRES_USER:-items}" -d "${POSTGRES_DB:-items}" -Fc \
  > "backups/db-$stamp.dump"

docker run --rm \
  -v items_minio_data:/data:ro \
  -v "$PWD/backups":/backup \
  alpine:3.20 \
  tar -C /data -czf "/backup/minio-$stamp.tgz" .

echo "backups/db-$stamp.dump"
echo "backups/minio-$stamp.tgz"
