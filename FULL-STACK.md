# BAKHT Full Stack Runtime

BAKHT's full-stack image runs its own 3X-UI v2.9.4 and Xray core inside one container. It does not require a separately installed 3X-UI server. The runtime orchestration layer is based on the user's GPL-3.0 fork of JinX X4G and is pinned to commit `4c499ee90766e681d73dcdf968d800ec843ce335`.

## Included
- 3X-UI v2.9.4 with its bundled Xray core
- JinX runtime bootstrap for persistent panel setup and a protected VLESS/WS inbound
- Nginx reverse proxy and subscription endpoint/page
- QR helper and background health/repair guardian
- Persistent SQLite database and rolling backups under `/etc/x-ui`

The existing FastAPI BAKHT dashboard is not the control plane in this image; the underlying 3X-UI management interface is currently used. BAKHT-specific UI rebranding and native feature work remain follow-up milestones.

## Required environment variables
Set before first boot:
- `BAKHT_ADMIN_USERNAME`: administrator username
- `BAKHT_ADMIN_PASSWORD`: unique password of at least 14 characters

The container refuses to start if these are missing or the password is too short. There is no admin/admin fallback.

Optional:
- `JX_DOMAIN`: public hostname without scheme, if the host does not provide `RAILWAY_PUBLIC_DOMAIN`
- `JX_PANEL_PATH`: custom panel base path; otherwise generated and persisted on first start
- `JX_TURBO=on|off|auto`: optional Xray tuning profile
- `JX_IPV6=off`: disable IPv6 behavior if required by the host
- `PORT_INTERNAL=8080`: internal HTTP port
- `TZ=Asia/Tehran`: container timezone

## Persistent storage
Mount a persistent volume at exactly `/etc/x-ui`. Without it, the database, admin configuration, generated panel path, inbound clients, and backups can be lost when the container is replaced.

## Deploy on a personal VPS (Docker Compose)
Requirements: a Linux VPS with Docker Engine and the Docker Compose plugin installed. Allow inbound TCP on the chosen public HTTP port and configure HTTPS through a reverse proxy or a trusted TLS proxy.

1. Clone this repository on the VPS:
   ```bash
   git clone https://github.com/Ghost223-oss/BAKHT-Panel.git
   cd BAKHT-Panel
   ```
2. Create your private environment file:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Set a unique administrator username and a password of at least 14 characters. Do not commit or share this file.
3. Build and start:
   ```bash
   docker compose up -d --build
   ```
4. Check startup and health:
   ```bash
   docker compose ps
   docker compose logs -f bakht
   curl -fsS http://127.0.0.1:8080/jx-health
   ```

The Compose file creates a named persistent volume called `bakht_data` and mounts it at `/etc/x-ui`. Back up this volume regularly. To update, run `git pull` followed by `docker compose up -d --build`. Do not run `docker compose down -v` unless you intentionally want to delete the persistent database and configuration.

## Deploy on Railway
Use the root `Dockerfile` deployment (configured in `railway.json`). In the Railway service settings, set `PORT=8080`, `BAKHT_ADMIN_USERNAME`, and `BAKHT_ADMIN_PASSWORD` (at least 14 characters). Attach a persistent volume mounted at exactly `/etc/x-ui`, then generate a public domain targeting port `8080`. Keep one replica because the panel uses a single persistent SQLite database. Health check path: `/jx-health`. Railway uses the configured `PORT` for public routing and health checks; the container's Nginx listener is `0.0.0.0:8080`.

## Other Docker hosts
The root `Dockerfile` can also be built and run directly:
```bash
docker build -t bakht-panel .
docker run -d --name bakht-panel \
  --restart unless-stopped \
  -p 8080:8080 \
  -v bakht-data:/etc/x-ui \
  -e BAKHT_ADMIN_USERNAME='your-admin' \
  -e BAKHT_ADMIN_PASSWORD='use-a-unique-password-at-least-14-chars' \
  bakht-panel
```

Put public deployments behind HTTPS at the hosting provider or a reverse proxy. Do not expose the management panel over plain HTTP on an untrusted network.

## Licensing and source
The runtime orchestration source is derived from [Ghost223-oss/greerge](https://github.com/Ghost223-oss/greerge), a GPL-3.0 fork of [x4gpanell/JinX-X4G](https://github.com/x4gpanell/JinX-X4G). The original GPL-3.0 license is included in the image at `/opt/jinx/THIRD_PARTY_LICENSE_GPL-3.0`. 3X-UI and Xray retain their respective upstream licenses. Any modifications to GPL-covered runtime code must be marked and distributed under applicable GPL terms.
