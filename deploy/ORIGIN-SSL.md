# SSL: Cloudflare Full (strict) и origin

На проде origin уже отдаёт HTTPS с **Let’s Encrypt** через Caddy (`https_port 8444` за haproxy). Этого достаточно для Cloudflare **Full (strict)** — отдельный Cloudflare Origin Certificate не обязателен.

Схема на текущем сервере: `deploy/Caddyfile.snippet`.

## Что сделать в Cloudflare (один шаг)

1. Cloudflare → домен `a-platonov.ru` → **SSL/TLS** → **Overview**
2. Режим: **Full (strict)**
3. DNS `items` — **Proxied** (оранжевое облако)

Проверка:

```bash
curl -s https://items.a-platonov.ru/api/health
# {"ok":true}

# на сервере, минуя Cloudflare:
curl -s --resolve items.a-platonov.ru:443:127.0.0.1 https://items.a-platonov.ru/api/health
```

Если снова **525** — origin не отвечает по HTTPS на 443 (проверьте haproxy → `127.0.0.1:8444` и `systemctl status caddy`).

Пока стоит **Flexible**, браузер всё равно видит HTTPS (терминирует Cloudflare), а до сервера ходит HTTP на `:80`. После перехода на Full (strict) Cloudflare ходит на origin по HTTPS.

## Запасной вариант: Cloudflare Origin Certificate

Нужен, только если Let’s Encrypt недоступен (нет 80/ACME, серый DNS и т.п.). Фрагмент: `deploy/Caddyfile.origin.snippet`.

### 1. Выпустить сертификат

1. Cloudflare → **SSL/TLS** → **Origin Server** → **Create Certificate**
2. Hostnames: `items.a-platonov.ru`
3. RSA 2048, срок на выбор
4. Сохранить PEM и ключ

### 2. Файлы на сервере

```bash
sudo mkdir -p /etc/caddy/certs
# вставить сертификат и ключ:
sudo nano /etc/caddy/certs/items.a-platonov.ru.pem
sudo nano /etc/caddy/certs/items.a-platonov.ru.key
sudo chmod 644 /etc/caddy/certs/items.a-platonov.ru.pem
sudo chmod 600 /etc/caddy/certs/items.a-platonov.ru.key
```

### 3. Caddy

На **этом** сервере сайт должен оставаться на `bind 127.0.0.1` (за haproxy), с явным `tls`:

```caddy
items.a-platonov.ru {
	bind 127.0.0.1
	tls /etc/caddy/certs/items.a-platonov.ru.pem /etc/caddy/certs/items.a-platonov.ru.key
	encode gzip
	reverse_proxy 127.0.0.1:18091
}
```

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Затем снова **Full (strict)** в Cloudflare.
