# BAKHT Panel

BAKHT is being developed as a self-contained Xray management panel, following the full-stack deployment model of JinX X4G.

## Current full-stack direction

The root Dockerfile now builds a single container that includes:

- 3X-UI v2.9.4 and its bundled Xray core
- JinX X4G runtime bootstrap and protected VLESS/WS inbound
- Nginx reverse proxy, subscription page/endpoint, and QR helper
- Background guardian, database checks, and rolling backups

It does **not** require a separately installed 3X-UI server. The current management UI is the bundled 3X-UI UI; BAKHT-specific rebranding and native UI work are still planned.

## Quick deployment

1. Deploy this repository using its root `Dockerfile`.
2. Set `BAKHT_ADMIN_USERNAME` and `BAKHT_ADMIN_PASSWORD` in the host's environment settings. Password must be at least 14 characters.
3. Attach persistent storage at `/etc/x-ui`.
4. Expose HTTP port `8080` and configure HTTPS at the host/reverse proxy.
5. Use `/jx-health` as the health-check path.

For Railway, the repository includes `railway.json`. Set service variable `PORT=8080`, generate a public domain targeting port 8080, and attach a persistent volume at `/etc/x-ui` before the first deployment.

## Local Docker

```bash
docker build -t bakht-panel .
docker run -d --name bakht-panel \
  -p 8080:8080 \
  -v bakht-data:/etc/x-ui \
  -e BAKHT_ADMIN_USERNAME='your-admin' \
  -e BAKHT_ADMIN_PASSWORD='use-a-unique-password-at-least-14-chars' \
  bakht-panel
```

Open the public hostname after deployment. The panel path is generated on first boot unless `JX_PANEL_PATH` is supplied. It is persisted in the volume.

## Configuration

See [FULL-STACK.md](FULL-STACK.md) and [.env.example](.env.example). Do not commit real credentials. The container refuses to start with missing credentials or a password shorter than 14 characters. Existing data volumes keep their existing 3X-UI administrator credentials; changing environment variables does not silently overwrite an already initialized database.

## Development tests

The earlier FastAPI prototype and its tests remain in `app/` and `tests/`; they are not the process started by the full-stack Docker image.

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

## Licensing

The runtime orchestration is derived from [Ghost223-oss/greerge](https://github.com/Ghost223-oss/greerge), a GPL-3.0 fork of [x4gpanell/JinX-X4G](https://github.com/x4gpanell/JinX-X4G), pinned in the Dockerfile to an immutable commit. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). 3X-UI and Xray retain their respective upstream licenses.
