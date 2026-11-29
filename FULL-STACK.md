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

## Deploy
The root `Dockerfile` builds the full-stack image. On Railway, choose Dockerfile deployment, attach the volume at `/etc/x-ui`, set the two required admin variables, and expose HTTP port `8080`. Health check: `/jx-health`.

On other Docker hosts:
```bash
docker build -t bakht-panel .
docker run -d --name bakht-panel \
  -p 8080:8080 \
  -v bakht-data:/etc/x-ui \
  -e BAKHT_ADMIN_USERNAME='your-admin' \
  -e BAKHT_ADMIN_PASSWORD='use-a-unique-password-at-least-14-chars' \
  bakht-panel
```

Put public deployments behind HTTPS at the hosting provider or a reverse proxy.

## Licensing and source
The runtime orchestration source is derived from [Ghost223-oss/greerge](https://github.com/Ghost223-oss/greerge), a GPL-3.0 fork of [x4gpanell/JinX-X4G](https://github.com/x4gpanell/JinX-X4G). The original GPL-3.0 license is included in the image at `/opt/jinx/THIRD_PARTY_LICENSE_GPL-3.0`. 3X-UI and Xray retain their respective upstream licenses. Any modifications to GPL-covered runtime code must be marked and distributed under applicable GPL terms.
