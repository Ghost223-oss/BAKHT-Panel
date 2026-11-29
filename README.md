# BAKHT Panel

A Persian-first Xray management panel. BAKHT is being developed in milestones, with an independent interface and a modular backend.

## Current status

- [x] FastAPI application foundation
- [x] SQLite initialization and audit-event recording
- [x] Health endpoint
- [x] Persian RTL login screen and responsive admin dashboard
- [x] Environment-configured admin login with signed HttpOnly session cookie
- [x] Persistent login throttling (per client address and username)
- [x] Same-origin / Fetch Metadata checks on login and logout
- [x] Automated authentication and session tests
- [ ] Stronger session revocation and production CSRF review
- [ ] Xray / 3X-UI adapter
- [ ] Client and subscription management
- [ ] Usage and expiry monitoring
- [ ] Watchdogs, backups, and restore workflow
- [ ] Production deployment validation

## Run tests

Install the development dependencies and run the automated test suite:

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```

GitHub Actions runs the same tests for pushes and pull requests targeting `main`.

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

The dashboard currently reports zero client and traffic values because no Xray server is connected yet. These are not live service statistics. The Xray adapter, client lifecycle, subscription links, QR generation, and watchdogs are future milestones.

## Licensing

The BAKHT implementation is being developed as an independent project. If code from a GPL-licensed project is incorporated or modified, the applicable GPL-3.0 obligations must be followed and the relevant upstream attribution preserved.
