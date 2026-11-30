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

Deploy the repository directly from GitHub. The root `railway.json` selects the root `Dockerfile`, sets one replica, and configures the `/jx-health` readiness check.

1. In Railway, create a project and choose **Deploy from GitHub repo**. Link your GitHub account if prompted, grant Railway access to the private `Ghost223-oss/BAKHT-Panel` repository, then select the `main` branch.
2. In the service settings, keep the **Root Directory** as `/` and the Dockerfile path as `/Dockerfile`. Do not add a custom start command; the image entrypoint starts the bundled services.
3. Before the first deployment, open **Variables** and add:
   - `PORT=8080`
   - `BAKHT_ADMIN_USERNAME` = a unique administrator username
   - `BAKHT_ADMIN_PASSWORD` = a unique password with at least 14 characters
   Do not put real credentials in GitHub, `.env.example`, or chat. Enter them only in Railway's Variables panel. The container refuses to start if either required variable is missing or the password is too short.
4. Before the first deployment, attach a Railway **Volume** to this service and set its mount path to exactly `/etc/x-ui`. Railway mounts volumes when the container starts, not while the image is built. Adding the volume after an initial boot can leave you with a new empty database instead of the data created on ephemeral storage.
5. In **Settings → Networking**, generate a public domain and set its target port to `8080`. Keep a single replica: this runtime uses one SQLite database on the persistent volume and is not configured for multiple writers.
6. Deploy. Railway should build from the Dockerfile. Check the deployment's build and runtime logs; then open `https://YOUR-DOMAIN/jx-health`. A `200` response means the panel, subscription service, Xray listener, and SQLite database passed the readiness check. `/jx-status` provides a human-readable component status report.

The service configuration also sets the health-check path to `/jx-health` with a 300-second timeout. Railway's health check is a deployment-readiness gate, not continuous monitoring after the deployment becomes active. A new commit pushed to the connected `main` branch triggers a new build/deploy, subject to any Railway approval settings.

Optional variables:
- `JX_DOMAIN`: leave unset when using a Railway-generated domain; Railway provides `RAILWAY_PUBLIC_DOMAIN`.
- `JX_PANEL_PATH`: optional custom panel base path. If omitted, a random path is generated and persisted on the volume.
- `JX_TURBO=on|off|auto`: optional Xray tuning profile.
- `JX_IPV6=off`: disable IPv6 behavior if required by the host.
- `PORT_INTERNAL=8080`: internal Nginx port; already set by the image.

Important: the admin username/password variables initialize a new database only. If the persistent volume already contains an initialized panel database, changing those variables does not overwrite the existing 3X-UI login. Change existing credentials from the panel itself.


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
