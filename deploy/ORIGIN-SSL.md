# Cloudflare Full (strict) + Origin Certificate

Приложение слушает только `127.0.0.1:18091`. Снаружи HTTPS заканчивает Caddy, Cloudflare проверяет сертификат origin.

## 1. Выпустить Origin Certificate

1. Cloudflare → домен `a-platonov.ru` → **SSL/TLS** → **Origin Server**
2. **Create Certificate**
3. Hostnames: `items.a-platonov.ru` (можно добавить `*.a-platonov.ru`)
4. Private key type: RSA (2048)
5. Certificate Validity: 15 years
6. Create

Скопируйте **Origin Certificate** (блок `BEGIN CERTIFICATE`) и **Private Key** (блок `BEGIN PRIVATE KEY`) в два файла на сервере.

## 2. Положить файлы на сервер

```bash
sudo mkdir -p /etc/caddy/certs
sudo nano /etc/caddy/certs/items.a-platonov.ru.pem
# вставить Origin Certificate, сохранить

sudo nano /etc/caddy/certs/items.a-platonov.ru.key
# вставить Private Key, сохранить

sudo chmod 644 /etc/caddy/certs/items.a-platonov.ru.pem
sudo chmod 600 /etc/caddy/certs/items.a-platonov.ru.key
sudo chown root:root /etc/caddy/certs/items.a-platonov.ru.*
```

Если Caddy работает не от root, отдайте ключ пользователю `caddy`:

```bash
sudo chown caddy:caddy /etc/caddy/certs/items.a-platonov.ru.key
```

## 3. Блок в Caddyfile

Замените временный `http://items.a-platonov.ru { ... }` на:

```caddy
items.a-platonov.ru {
	tls /etc/caddy/certs/items.a-platonov.ru.pem /etc/caddy/certs/items.a-platonov.ru.key

	encode gzip
	reverse_proxy 127.0.0.1:18091

	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "same-origin"
		X-Robots-Tag "noindex, nofollow"
		-Server
	}
}
```

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

## 4. Режим Cloudflare

**SSL/TLS** → **Overview** → **Full (strict)**  
Не Flexible и не Full без strict: иначе снова возможны 525 или ослабленная схема.

DNS `items` — **Proxied**.

## 5. Проверка

```bash
curl -sI https://items.a-platonov.ru/api/health | head -20
curl -s https://items.a-platonov.ru/api/health
```

Ожидаемо: HTTP 200 и `{"ok":true}`.

Локально на сервере (минуя Cloudflare):

```bash
curl -sk --resolve items.a-platonov.ru:443:127.0.0.1 https://items.a-platonov.ru/api/health
```
