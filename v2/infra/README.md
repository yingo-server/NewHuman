# NewHuman v2 — infrastructure

Compose stack, container images, reverse proxy and CI. No business code lives here.

## Layout

```
infra/
  docker-compose.yml   # db + api + web stack
  Dockerfile.api       # python:3.12-slim, uvicorn on :8000
  Dockerfile.web       # node:22 build -> nginx:alpine on :80
  nginx.conf           # SPA fallback, /api proxy, gzip, cache headers
```

Build contexts are the app directories (`v2/apps/api`, `v2/apps/web`). The
web image uses an extra named BuildKit context `infra` to read `nginx.conf`.

## Local development

Prerequisites: Docker Engine 24+ with Compose v2 and BuildKit enabled
(`DOCKER_BUILDKIT=1`, `COMPOSE_DOCKER_CLI_BUILD=1` on older releases).

```bash
cp v2/.env.example v2/.env
# edit v2/.env — replace every change-me-* placeholder
cd v2 && make up            # docker compose up -d --build
curl http://localhost:8000/api/v1/health
curl http://localhost/      # web served by nginx on :80
make logs                   # follow all services
make down                   # stop, keep the db volume
```

Ports follow the README contract: API `:8000`, web `:80` in containers;
for a frontend dev server outside Compose run `make web` (Vite on `:5173`,
proxying `/api` to `:8000`). Override host ports with `API_PORT` / `WEB_PORT`
in `v2/.env`.

Without Docker, use the Makefile targets (`make install`, `make api`,
`make web`) once the app dependency manifests exist. `make check` runs the
full quality gate: ruff, format check, mypy, pytest, eslint, tsc and vitest.

## Production deployment

1. Copy `v2/.env.example` to `v2/.env` and fill in secrets; never ship `v2/.env` in an image.
2. Run `cd v2 && make up`. The `db_data` named volume persists PostgreSQL
   data across container replacement. Back it up with `pg_dump` separately
   (see Backup below).
3. TLS is intentionally not terminated in this stack. Put a TLS-terminating
   reverse proxy / load balancer in front of web (`:80`) and forward
   `/api` to API (`:8000`), or add a certbot sidecar — app containers stay
   plain HTTP internally.
4. Migrations run automatically: the one-shot `migrate` service runs
   `alembic upgrade head` (api/worker wait for it via
   `service_completed_successfully`). It retries up to 3 times on failure
   (`restart: on-failure:3`). To run them by hand:
   `docker compose --env-file v2/.env -f v2/infra/docker-compose.yml run --rm migrate`.
5. Rolling out a new web build: rebuild the image; hashed assets in
   `/assets/` are cached immutably for one year while `index.html` is
   `no-cache`, so clients pick up the new bundle immediately.

## Healthchecks

All application services expose container healthchecks (CMD-SHELL):

- `db`: `pg_isready`.
- `api`: requests `http://127.0.0.1:8000/api/v1/health` via Python `urllib`.
- `worker`: process liveness via `pgrep -f "app.worker_main"` (the Python
  base image needs `procps` for `pgrep`; install it in the image if the probe
  reports the tool missing).
- `web`: fetches `/healthz` from the bundled nginx via `wget`.

Inspect status with `docker compose ps` or
`docker inspect --format '{{.State.Health.Status}}' <container>`.

## Channel configuration

`NEWHUMAN_CHANNEL` selects outbound delivery (default `outbox`, the simulated
reference channel). **Production must set `NEWHUMAN_CHANNEL=onebot`** and
provide `NEWHUMAN_ONEBOT_BASE_URL` (OneBot v11 HTTP endpoint). Optional:
`NEWHUMAN_ONEBOT_TOKEN` (bearer token) and `NEWHUMAN_ONEBOT_TIMEOUT`
(seconds, default 10). A `onebot` channel without a base URL fails fast at
worker/API startup. See `.env.example`.

## Backup / monitoring / key rotation (placeholders)

- **Backup**: scheduled `pg_dump` of the `newhuman` database with verified
  restores. TODO: wire a backup job/Cron and off-site retention policy.
- **Monitoring**: scrape container health + `/api/v1/health`; alert on
  unhealthy containers, worker restarts and outbox backlog growth.
  TODO: choose metrics sink (Prometheus / hosted) and alert routing.
- **Key rotation**: `NEWHUMAN_SECRET_KEY`, `NEWHUMAN_FERNET_KEY` and
  `NEWHUMAN_ADMIN_PASSWORD` must be set in `v2/.env` (no weak defaults).
  TODO: document a rotation runbook — rotating the Fernet key also requires
  re-encrypting stored provider `api_key` values.

## Secret generation

```bash
# Django-style signing secret (SECRET_KEY)
openssl rand -hex 32

# Fernet key for encrypting provider api_key values (FERNET_KEY).
# Python's cryptography package prints a url-safe base64 32-byte key:
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
# Fallback with openssl (base64 of 32 random bytes):
openssl rand -base64 32

# Strong one-off admin password / Postgres password
openssl rand -hex 24   # hex avoids / + = in the Postgres URL
```

Paste the generated values into `v2/.env` only. CI and `make check` never
need real secrets; tests use SQLite via aiosqlite per the README.
