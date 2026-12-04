# items

Веб-панель инвентаризации основных средств для учреждения.

Адрес: `https://items.a-platonov.ru`  
Репозиторий: [sasha-russia/items](https://github.com/sasha-russia/items)  
Сервер: `/opt/items` на `155.103.71.233`

## Что умеет

- Найти объект по старому номеру (сканер, камера, поле ввода) и присвоить новый номер по категории
- Хранить фото в S3 (Silo) и сжимать их при загрузке (JPEG ~75%, длинная сторона до 1600 px)
- Печатать наклейки 48×30 мм с QR (NIIMBOT и аналоги)
- Вести роли: администратор, член комиссии, МОЛ
- Проводить инвентаризацию с учётом правил ФСБУ 28/2023
- Выгружать опись, сличительную ведомость, приказы и таблицу для 1С
- Показывать справку для пользователей и для комиссии

## Стек

- Frontend: React + Vite (Onest, JetBrains Mono)
- Backend: FastAPI + SQLAlchemy + Alembic
- Postgres 16
- Object storage: Silo (`pgsty/silo`, S3 API; официальный `minio/minio` с Docker Hub снят)
- Docker Compose
- На сервере: Cloudflare → haproxy:443 → Caddy:8444 → `127.0.0.1:18091`

## Порты и SSL на проде

| Кто | Порт | Зачем |
| --- | --- | --- |
| haproxy | 443 | TLS снаружи; SNI на Caddy `:8444` |
| Caddy | 8444 (localhost) | HTTPS сайтов + Let’s Encrypt |
| Caddy | 80 | HTTP + ACME http-01 |
| items (Compose) | `127.0.0.1:18091` | nginx web → api |
| чужой сервис | 8091, 8443 | **не трогать** |

Compose публикует только localhost. Фрагмент Caddy для `items`: `deploy/Caddyfile.snippet` (схема как у `speech`: LE + `bind 127.0.0.1`).

DNS в Cloudflare: `items` → IP сервера, **Proxied**.  
Рекомендуемый режим SSL в Cloudflare: **Full (strict)** — на origin уже валидный сертификат Let’s Encrypt. Подробности и запасной вариант с Origin CA: `deploy/ORIGIN-SSL.md`.

## Выкат на сервер

```bash
ssh root@155.103.71.233
cd /opt/items
git pull origin main
docker compose up -d --build
curl -s http://127.0.0.1:18091/api/health
```

Аварийный подъём с выравниванием `.env`: `deploy/server-up.sh`.

## Быстрый старт (новый хост)

```bash
cp .env.example .env
# смените пароли, SECRET_KEY и INITIAL_ADMIN_*
docker compose up -d --build
```

Вход: почта и пароль из `.env` (`INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD`).

Локальная разработка без полного Docker для фронта:

```bash
# backend
cd backend && python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
# поднять Postgres и Silo через compose, затем:
alembic upgrade head && python -m app.seed
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev
```

## Категории номеров

Коды зафиксированы: МБ, ВК, ПК, СТ, МК, СВ, ШТ, АУ, АК, КЛ, ПР.  
Формат нового номера: `МБ-00001`. Название категории можно править в настройках, код — нет.

## Роли

| Роль | Что делает |
| --- | --- |
| Администратор | сотрудники, категории, импорт, учреждение, выгрузка для 1С |
| Член комиссии | осмотр, присвоение номеров, отметки наличия, документы |
| МОЛ | свои объекты, фото, две расписки |

МОЛ не проверяет собственные объекты и не входит в комиссию по ним (п. 20 ФСБУ 28/2023).

## Миграция на другой сервер

1. На старом: `scripts/backup.sh` → `backups/db-*.dump` и `backups/minio-*.tgz`
2. Скопируйте каталог проекта, `.env` и оба файла бэкапа
3. На новом: `docker compose up -d --build`
4. `scripts/restore.sh backups/db-....dump backups/minio-....tgz`
5. Подключите reverse proxy по `deploy/Caddyfile.snippet` (учтите, если снаружи 443 уже занят — как haproxy на текущем сервере)
6. DNS + Cloudflare Full (strict) — см. `deploy/ORIGIN-SSL.md`

Тома Compose: `items_pg_data`, `items_minio_data`.

## Документы проекта

- `AGENTS.md` — правила для агента и ограничения сервера
- `HANDOFF.md` — текущее состояние прода и следующие шаги
- `deploy/Caddyfile.snippet` — актуальный блок Caddy (Let’s Encrypt за haproxy)
- `deploy/Caddyfile.origin.snippet` / `deploy/ORIGIN-SSL.md` — Full (strict) и запасной Origin CA
- `deploy/server-up.sh` — подъём стека на сервере
- `scripts/backup.sh`, `scripts/restore.sh` — переезд
