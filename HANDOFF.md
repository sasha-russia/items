# Handoff

Репозиторий: [sasha-russia/items](https://github.com/sasha-russia/items)  
Прод: `https://items.a-platonov.ru`  
Сервер: `root@155.103.71.233`, каталог `/opt/items`

## Статус на 2026-12-04 (Europe/Moscow)

Сайт **работает**. UI-редизайн выкачен. Origin HTTPS на сервере через **Let’s Encrypt** (как у `speech`), не через Cloudflare Origin Certificate.

| Что | Состояние |
| --- | --- |
| Docker Compose (`web`/`api`/`db`/`minio`=Silo) | поднято |
| API `http://127.0.0.1:18091/api/health` | `{"ok":true}` |
| Публичный сайт через Cloudflare | открывается |
| Новый UI (Onest / JetBrains Mono) | на проде |
| HTTPS origin (Caddy + LE, порт 8444 за haproxy) | настроено |
| Cloudflare SSL Full (strict) | **проверить вручную** (один клик в панели) |
| Импорт перечня ОС | не сделан |
| Сотрудники (комиссия + МОЛ) | только начальный admin из `.env` |
| Печать наклейки на NIIMBOT | не проверена |

## Архитектура на сервере (важно)

```
Internet → Cloudflare (proxy)
        → :443 haproxy  → 127.0.0.1:8444 Caddy (HTTPS, LE)
        → :80  Caddy    → HTTP-сайты / ACME http-01
Caddy items → 127.0.0.1:18091 (nginx web → api)
```

- **443** занят **haproxy** (панель hy2), не Caddy. Не вешать второй слушатель на 443/8443.
- В глобальном блоке Caddy: `https_port 8444`, `auto_https disable_redirects`.
- HTTPS-сайты (как `speech`, `items`) слушают `bind 127.0.0.1` на 8444; haproxy режет SNI и шлёт сюда.
- Приложение **только** `127.0.0.1:18091` (`APP_PORT=18091`; 8091 занят чужим python).
- Фото: сервис Compose всё ещё зовётся `minio`, образ `pgsty/silo`.

Фрагменты: `deploy/Caddyfile.snippet` (актуальная схема LE), `deploy/ORIGIN-SSL.md` (альтернатива Origin CA + как включить Full strict).

## Что уже решено по продукту

- Категории номеров: МБ, ВК, ПК, СТ, МК, СВ, ШТ, АУ, АК, КЛ, ПР → `КОД-00001`
- Наклейка 48×30 мм, 203 dpi, QR на `/a/<id>`
- Роли: admin / commission / mol; справка; выгрузки 1С и приказы
- ФСБУ 28/2023 в закрытии и документах
- Сжатие фото при загрузке (~75%, край 1600)

## Что сделано в коде

- [x] Compose + FastAPI + React
- [x] Импорт CSV/XLSX, QR PNG/ZIP, backup/restore
- [x] UI: осмотр, карточки, инвентаризации, настройка, вход, мобильный dock
- [x] Деплой без блокирующих healthcheck; `DATABASE_URL` из `POSTGRES_PASSWORD`
- [x] Документация под реальный сервер (этот файл, README, AGENTS, deploy/*)

## Что осталось людям / следующему агенту

1. Cloudflare → **SSL/TLS → Full (strict)** (если ещё Flexible). Origin уже с валидным LE — 525 быть не должно.
2. Импортировать перечень ОС (Настройка → импорт).
3. Завести комиссию и МОЛ; сменить пароль admin из `.env`.
4. Проверить печать наклейки на термопринтере.
5. При выкате правок:
   ```bash
   ssh root@155.103.71.233
   cd /opt/items && git pull origin main && docker compose up -d --build
   curl -s http://127.0.0.1:18091/api/health
   ```
6. Локальные правки Caddy на сервере **не в git** — перед правкой `cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak.*`.

## Рабочий процесс

- Источник правды — только GitHub `sasha-russia/items`
- На персональном ПК копии нет; правки — облачный агент → PR → merge → `git pull` на сервере
- Не коммитить `.env` и `backups/`
- SSH с агента: ключ `~/.ssh/items_server` (pubkey уже в `authorized_keys` у root), хост `155.103.71.233`

## Открытые вопросы

- Точные названия категорий (коды зафиксированы)
- Бюджетное ли учреждение: ФСБУ 28/2023 формально не для бюджетной сферы; в системе порядок по нему по запросу
