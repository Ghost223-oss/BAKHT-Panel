# BAKHT Panel

A Persian-first Xray management panel. This repository starts with the secure application foundation; Xray/3X-UI integration, subscription management, monitoring agents, and deployment hardening will be added in subsequent milestones.

## Current status

- [x] FastAPI application foundation
- [x] SQLite initialization
- [x] Health endpoint
- [x] Environment-based configuration
- [ ] Admin authentication and session management
- [ ] Xray / 3X-UI adapter
- [ ] Client and subscription management
- [ ] Usage and expiry monitoring
- [ ] Watchdogs, audit logs, and backups
- [ ] Docker deployment and persistent storage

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
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080/health

## Configuration

See `.env.example`. Never commit real passwords, API keys, panel credentials, or private subscription URLs.

## Important

This is an early development scaffold, not a production-ready Xray panel. Do not expose it to the public internet until authentication, authorization, CSRF protection, rate limiting, TLS, backup/restore, and the Xray adapter have been implemented and tested.

## Licensing

The BAKHT implementation is being developed as an independent project. If code from a GPL-licensed project is incorporated or modified, the applicable GPL-3.0 obligations must be followed and the relevant upstream attribution preserved.
