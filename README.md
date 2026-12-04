# items

Веб-панель инвентаризации основных средств для учреждения.

Адрес в работе: `https://items.a-platonov.ru`  
Репозиторий: [sasha-russia/items](https://github.com/sasha-russia/items)

## Что умеет

- Найти объект по старому номеру (сканер, камера, поле ввода) и присвоить новый номер по категории
- Хранить фото в MinIO и сжимать их при загрузке (JPEG ~75%, длинная сторона до 1600 px)
- Печатать наклейки 48×30 мм с QR (NIIMBOT и аналоги)
- Вести роли: администратор, член комиссии, МОЛ
- Проводить инвентаризацию с учётом правил ФСБУ 28/2023
- Выгружать опись, сличительную ведомость, приказы и таблицу для 1С
- Показывать справку для пользователей и для комиссии

## Стек

- Frontend: React + Vite
- Backend: FastAPI + SQLAlchemy + Alembic
- Postgres 16
- Object storage: Silo (`pgsty/silo`, S3 API; официальный `minio/minio` с Docker Hub снят)
- Docker Compose
- Уже работающий Caddy на сервере как reverse proxy

## Порты

На сервере **443 и 8443 уже заняты**. Приложение их не занимает.

Compose публикует только `127.0.0.1:18091` (не 8091 — он часто уже занят). Caddy принимает `items.a-platonov.ru` и проксирует на этот порт. Фрагмент: `deploy/Caddyfile.snippet`.

DNS в Cloudflare: запись `items` → IP сервера, proxy включён (оранжевое облако).

SSL: целевой режим — **Full (strict)** с Cloudflare Origin Certificate в Caddy. Пошагово: `deploy/ORIGIN-SSL.md`, фрагмент: `deploy/Caddyfile.origin.snippet`. Временно сайт может работать на Flexible, пока сертификат origin не положен.

## Быстрый старт

```bash
cp .env.example .env
# смените пароли, SECRET_KEY и INITIAL_ADMIN_*
docker compose up -d --build
```

Вход: почта и пароль из `.env` (`INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD`).

Локальная разработка без Docker для фронта:

```bash
# backend
cd backend && python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
# поднять Postgres и MinIO через compose, затем:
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

1. На старом сервере: `scripts/backup.sh` → `backups/db-*.dump` и `backups/minio-*.tgz`
2. Скопируйте каталог проекта, `.env` и оба файла бэкапа
3. На новом: `docker compose up -d --build`
4. `scripts/restore.sh backups/db-....dump backups/minio-....tgz`
5. Подключите Caddy по `deploy/Caddyfile.origin.snippet` (или временно `Caddyfile.snippet`) и поправьте DNS, если IP сменился
6. Включите Full (strict) по `deploy/ORIGIN-SSL.md`

Тома Compose: `items_pg_data`, `items_minio_data`.

## Документы проекта

- `AGENTS.md` — правила для агента
- `HANDOFF.md` — текущее состояние и следующие шаги
- `deploy/Caddyfile.snippet` — временный кусок для Caddy (Flexible)
- `deploy/Caddyfile.origin.snippet` / `deploy/ORIGIN-SSL.md` — Full (strict) + Origin Certificate
- `scripts/backup.sh`, `scripts/restore.sh` — переезд
