# BAKHT Panel

A Persian-first Xray management panel. BAKHT is being developed in milestones, with an independent interface and a modular backend.

## Current status

- [x] FastAPI application foundation
- [x] SQLite initialization and audit-event recording
- [x] Health endpoint
- [x] Persian RTL login screen and responsive admin dashboard
- [x] Environment-configured admin login with signed HttpOnly session cookie
- [x] Persistent login throttling (per client address)
- [x] Same-origin / Fetch Metadata checks on login and logout
- [x] Automated authentication and session tests
- [ ] Stronger session revocation and production CSRF review
- [x] Read-only 3X-UI v2.9.x API adapter (login + inbound statistics)
- [ ] Xray core health checks and write operations
- [ ] Client and subscription management
- [x] Basic client totals, expiry/quota state, and traffic aggregation from 3X-UI
- [ ] Per-client lifecycle, subscription links, and QR generation
- [ ] Watchdogs, backups, and restore workflow
- [ ] Production deployment validation

## Run tests

Install the development dependencies and run the automated test suite:

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions runs the same tests for pushes and pull requests targeting `main`.

## Connect an existing 3X-UI panel

BAKHT can optionally read live inbound/client statistics from a 3X-UI v2.9.x instance. The adapter uses the panel's `POST /login` endpoint and then reads `GET /panel/api/inbounds/list`. It does not modify inbounds, clients, or Xray configuration.

Set these environment variables in the hosting provider (not in Git):

- `XUI_BASE_URL`: panel base URL, including any custom base path, for example `https://panel.example.com/secret-path/`
- `XUI_USERNAME` and `XUI_PASSWORD`: a dedicated 3X-UI account
- `XUI_INBOUND_ID`: optional numeric inbound ID to limit dashboard statistics
- `XUI_VERIFY_TLS=true`: keep certificate verification enabled (default)

Public 3X-UI hosts must use HTTPS. If the variables are absent, BAKHT stays in standalone mode and clearly reports that live statistics are unavailable. A successful 3X-UI API connection does not prove that the Xray core itself is healthy; core health monitoring is a separate milestone.

## Run locally

Python 3.11 or newer is recommended.

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
# .venv\\Scripts\\activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and replace both placeholder secrets before starting:

- `BAKHT_ADMIN_USERNAME`: administrator username
- `BAKHT_ADMIN_PASSWORD`: a unique, long password
- `BAKHT_SECRET_KEY`: a random secret with at least 32 characters
- `BAKHT_COOKIE_SECURE=true` when using HTTPS
- `BAKHT_LOGIN_MAX_FAILURES` (default `5`): failed attempts before temporary lockout
- `BAKHT_LOGIN_WINDOW_SECONDS` (default `900`): failure counting window
- `BAKHT_LOGIN_BLOCK_SECONDS` (default `900`): lockout duration

Generate a secret on Linux/macOS with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the application:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080 and sign in with the admin credentials from `.env`. The health endpoint is http://127.0.0.1:8080/health.

## Deployment notes

- Persist the directory containing `DATABASE_PATH` (default: `./data`) across restarts.
- Configure secrets through the hosting provider's environment-variable settings; never commit `.env`.
- Use HTTPS and set `BAKHT_COOKIE_SECURE=true` in production.
- Do not expose this early build publicly as a production service. The login throttling and same-origin checks are an initial security layer, not a substitute for a full production security review. Session revocation, reverse-proxy configuration review, monitoring, backups, and the Xray integration still need implementation and testing.

## Important

Without 3X-UI connection variables, the dashboard reports zero client and traffic values as placeholders. With a working 3X-UI connection, the dashboard reads aggregate client and traffic statistics. It does not yet manage clients or subscriptions, and it does not yet confirm Xray-core process health.

## Licensing

The BAKHT adapter communicates with the 3X-UI HTTP API; it does not copy 3X-UI or JinX source code. JinX X4G is GPL-3.0 licensed; any future incorporation or modification of GPL-licensed source must follow the applicable GPL-3.0 obligations and preserve upstream attribution.
