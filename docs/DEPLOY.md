# Deploying the Recromancer demo

This guide puts the demo on one Ubuntu server. It is written for the operator. Every value in angle brackets is a placeholder you replace. Run the steps in order.

## What you are deploying

The stack has three containers, defined in `deploy/compose.prod.yml`:

- `db`: Postgres with pgvector.
- `api`: the FastAPI backend. On start it applies migrations and ingests the packaged Ledgerline sample record.
- `web`: Caddy. It serves the built frontend, proxies the API, gets a Let's Encrypt certificate and asks for a password.

Only ports 80 and 443 are published. `db` and `api` are reachable on the Compose network only. Judges sign in with the user name `judge` and the password you choose below.

The API answers only from the seeded Ledgerline record. Every ask calls Claude with your Anthropic key, so each question costs you money. Share the password with care.

## 1. Prerequisites

- A fresh Ubuntu 22.04 or 24.04 server with 2 vCPU, 4 GB RAM and a public IPv4 address.
- An Anthropic API key.
- SSH access with a sudo user.

### DNS name

The demo host is `<ip-with-dashes>.sslip.io`. For the address `203.0.113.7` it is `203-0-113-7.sslip.io`. sslip.io answers DNS queries for such names with the embedded IP, so you need no domain of your own.

Check that the name resolves to your server before the first start:

```bash
getent hosts 203-0-113-7.sslip.io
# or
dig +short 203-0-113-7.sslip.io
```

The output must show your server's public IP. Let's Encrypt must reach the server on port 80 to issue the certificate, so a wrong name or a closed port 80 makes HTTPS fail.

Known risk: sslip.io is a shared domain, and Let's Encrypt applies rate limits to shared domains. If issuance is refused for that reason, wait or choose another host name. Verify the current limits yourself.

## 2. Install Docker

This uses Docker's convenience script. Check the current instructions at https://docs.docker.com/engine/install/ubuntu/ before you run it.

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
```

Log out and back in so the group change applies, then check:

```bash
docker compose version
```

## 3. Clone the repository

```bash
git clone <repo-url> recromancer && cd recromancer
```

## 4. Create deploy/.env.prod

```bash
cp deploy/.env.prod.example deploy/.env.prod
chmod 600 deploy/.env.prod
```

Generate a database password (letters and digits only, because it goes inside the database URL):

```bash
openssl rand -hex 24
```

Generate the password hash for the `judge` user. This form puts the password in your shell history:

```bash
docker run --rm caddy:2-alpine caddy hash-password --plaintext '<judge-password>'
```

To keep the password out of the history, use the interactive form. It prompts for the password:

```bash
docker run --rm -it caddy:2-alpine caddy hash-password
```

Edit `deploy/.env.prod` (for example `nano deploy/.env.prod`) so it looks like this:

```
ANTHROPIC_API_KEY=<anthropic-api-key>
POSTGRES_PASSWORD=<output of openssl rand -hex 24>
DEMO_HOST=203-0-113-7.sslip.io
BASIC_AUTH_HASH='<paste hash>'
```

Keep the single quotes around the hash. The hash contains `$` characters, and Compose would otherwise treat them as variables.

Rules for this file:

- Never commit it. It is listed in `.gitignore`.
- Never run `docker compose config` with it. That command prints every secret.

## 5. Firewall

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```

If your provider has a cloud firewall or security group, it must also allow 80 and 443 (443 for TCP and UDP).

Docker-published ports bypass `ufw` rules. That is acceptable here because the stack publishes only 80 and 443.

## 6. Start the stack

Confirm the DNS check from section 1 passes, then run:

```bash
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod up -d --build
```

The first build takes several minutes, because the API image downloads the embedding model. Then watch the services until all three report `healthy`:

```bash
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod ps
```

Expect healthy services about 3 minutes after the build finishes. If it takes longer, report it.

## 7. Logs

One command per service:

```bash
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod logs -f --tail 100 db
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod logs -f --tail 100 api
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod logs -f --tail 100 web
```

The `web` log shows the certificate being issued. Press Ctrl+C to stop following.

## 8. Smoke checks

Replace `<demo-host>` with your host name (for example `203-0-113-7.sslip.io`) and `<judge-password>` with the password you hashed.

Readiness. Expected: `200`.

```bash
curl -sS -u 'judge:<judge-password>' -o /dev/null -w '%{http_code}\n' https://<demo-host>/readyz
```

Ask a question. Expected: `200`. The first ask is slow, because the embedding model loads on first use. Wait for it.

```bash
curl -sS -u 'judge:<judge-password>' -o /dev/null -w '%{http_code}\n' \
  -X POST https://<demo-host>/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Why was the Redis cache removed?"}'
```

Fetch one evidence item. Expected: `200`.

```bash
curl -sS -u 'judge:<judge-password>' -o /dev/null -w '%{http_code}\n' https://<demo-host>/api/evidence/pr-0142-remove-redis-cache
```

Without credentials the site must refuse. Expected: `401`.

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://<demo-host>/readyz
```

## 9. Operations

Update to a new version:

```bash
git pull
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod up -d --build
```

Stop the stack. This keeps the database and certificates:

```bash
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod down
```

Full reset. Warning: `down -v` deletes the database and the certificates. The next start must issue a new certificate, which counts against the Let's Encrypt rate limits.

```bash
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod down -v
```

Rotate the judge password: generate a new hash as in section 4, replace the `BASIC_AUTH_HASH='...'` line in `deploy/.env.prod` (keep the single quotes), then restart the web service:

```bash
docker compose -f deploy/compose.prod.yml --env-file deploy/.env.prod up -d web
```

## 10. Troubleshooting

- **No certificate, or the browser shows a TLS error.** Run the `web` log command from section 7 and look for the ACME error. Check that the host name resolves to this server (section 1), that port 80 and 443 are open in `ufw` and in the provider firewall, and that no other program uses those ports.
- **`api` stays unhealthy or restarts.** Run the `api` log command. A failed migration or ingest prints one error line and the container stops. Typical causes are a wrong `POSTGRES_PASSWORD` (if you changed it after the first start, the database volume still holds the old one) and a database that is not yet healthy. Check the `db` log too.
- **`up` stops with `... is required`.** A value in `deploy/.env.prod` is empty. Fill it in.
- **`413` from `/api/ask`.** The question body is over 8 KB (8192 bytes). Send a shorter question. The API itself accepts at most 1000 characters.
- **`401` with the right password.** Check that the hash is in single quotes and that it matches the password. Generate a new one if unsure.
