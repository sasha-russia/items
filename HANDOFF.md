# Handoff

Текущее состояние проекта (репозиторий: [sasha-russia/items](https://github.com/sasha-russia/items)).

## Что уже решено

- Категории и схема нумерации: МБ, ВК, ПК, СТ, МК, СВ, ШТ, АУ, АК, КЛ, ПР
- Принтер: дешёвый термопринтер (NIIMBOT или аналог), наклейка 48×30 мм, 203 dpi
- Хранение фото: S3-совместимое хранилище (Silo `pgsty/silo`, т.к. `minio/minio` с Docker Hub снят) + сжатие при загрузке
- Домен: `items.a-platonov.ru` через Cloudflare + Caddy
- Порты 443 и 8443 заняты → приложение на `127.0.0.1:18091` (8091 на сервере уже занят чужим сервисом)
- Роли, справка, выгрузки для 1С и приказов
- Учёт ФСБУ 28/2023 в закрытии инвентаризации и документах
- SSL: сначала Flexible (сайт открылся), целевой режим — **Full (strict) + Cloudflare Origin Certificate** в Caddy (`deploy/ORIGIN-SSL.md`)

## Что сделано в коде

- [x] Docker Compose: `web` + `api` + Postgres + Silo
- [x] Backend FastAPI: объекты, сканер, номера, фото, кампании, выгрузки
- [x] Frontend: осмотр, карточки, инвентаризации, настройка, справка
- [x] UI: Onest + JetBrains Mono, тёмные теги номеров, панели, мобильный dock
- [x] Импорт CSV/XLSX перечня
- [x] QR-наклейки PNG и ZIP
- [x] backup/restore скрипты
- [x] Caddy snippet + Origin SSL snippet
- [x] README / AGENTS / HANDOFF

## Что нужно сделать на сервере

- [x] Скопировать `.env.example` → `.env`, сменить пароли и `SECRET_KEY`
- [x] `docker compose up -d --build` (API health на `127.0.0.1:18091` ок)
- [x] Caddy + DNS `items.a-platonov.ru` (Cloudflare proxy; сейчас Flexible)
- [ ] Перейти на Full (strict): `deploy/ORIGIN-SSL.md` — положить Origin Certificate, заменить блок Caddy, SSL mode Full (strict)
- [ ] Подтянуть UI: `git pull` → `docker compose up -d --build`
- [ ] Импортировать исходный перечень основных средств
- [ ] Создать сотрудников (комиссия + МОЛ)
- [ ] Проверить печать наклейки на реальном принтере

## Открытые вопросы

- Точные названия категорий (коды зафиксированы, названия рабочие — правятся в UI)
- Бюджетное ли учреждение: ФСБУ 28/2023 формально не для бюджетной сферы; порядок в системе собран по нему по запросу

## Рабочий процесс

- Исходники только в GitHub (`sasha-russia/items`)
- На персональном компьютере копии нет
- Правки делает облачный агент Cursor, результат — коммит и PR

## Последнее обновление

Дата: 2026-12-04 (Europe/Moscow)  
Статус: сайт на Flexible открыт; в ветке UI-редизайн + инструкция Origin SSL; ждёт merge и выкат
