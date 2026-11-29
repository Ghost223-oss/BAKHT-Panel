# BAKHT Full Stack: bundled 3X-UI v2.9.4 + Xray core.
# JinX X4G runtime source is pinned to an immutable commit.
FROM alpine:3.20 AS jinx-source
ARG JINX_SOURCE_COMMIT=4c499ee90766e681d73dcdf968d800ec843ce335
RUN apk add --no-cache git
RUN git init /src \
 && git -C /src remote add origin https://github.com/Ghost223-oss/greerge.git \
 && git -C /src fetch --depth 1 origin "${JINX_SOURCE_COMMIT}" \
 && git -C /src checkout --detach FETCH_HEAD

FROM ghcr.io/mhsanaei/3x-ui:v2.9.4
ARG S6_OVERLAY_VERSION=3.2.0.2
ENV TZ=Asia/Tehran XUI_DB_FOLDER=/etc/x-ui XUI_ENABLE_FAIL2BAN=false \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 S6_KEEP_ENV=1 \
    S6_CMD_WAIT_FOR_SERVICES_MAXTIME=0 S6_BEHAVIOUR_IF_STAGE2_FAILS=2 \
    S6_KILL_GRACETIME=8000 S6_SERVICES_GRACETIME=8000 S6_VERBOSITY=1 \
    PORT_INTERNAL=8080 PORT=8080

RUN set -eux; \
 if command -v apk >/dev/null 2>&1; then \
   apk add --no-cache nginx python3 sqlite tzdata xz ca-certificates curl; \
 else \
   apt-get update; \
   DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends nginx python3 sqlite3 tzdata xz-utils ca-certificates curl; \
   rm -rf /var/lib/apt/lists/*; \
 fi; \
 ARCH="$(uname -m)"; case "$ARCH" in x86_64|amd64) S6A=x86_64 ;; aarch64|arm64) S6A=aarch64 ;; *) S6A="$ARCH" ;; esac; \
 curl -fsSL --retry 8 --retry-delay 3 --retry-all-errors --connect-timeout 20 -o /tmp/s6-noarch.tar.xz "https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}/s6-overlay-noarch.tar.xz"; \
 curl -fsSL --retry 8 --retry-delay 3 --retry-all-errors --connect-timeout 20 -o /tmp/s6-arch.tar.xz "https://github.com/just-containers/s6-overlay/releases/download/v${S6_OVERLAY_VERSION}/s6-overlay-${S6A}.tar.xz"; \
 tar -C / -Jxpf /tmp/s6-noarch.tar.xz; tar -C / -Jxpf /tmp/s6-arch.tar.xz; \
 rm -f /tmp/s6-*.tar.xz; \
 ln -sf /usr/share/zoneinfo/Asia/Tehran /etc/localtime; echo "Asia/Tehran" > /etc/timezone; \
 test -x /app/x-ui

COPY --from=jinx-source /src /tmp/jinx-source
COPY docker/entrypoint.sh /opt/bakht/entrypoint.sh
RUN set -eux; \
 mkdir -p /opt/jinx /opt/bakht; \
 cp /tmp/jinx-source/*.py /opt/jinx/; \
 cp /tmp/jinx-source/init.sh /tmp/jinx-source/nginx.conf.tpl /tmp/jinx-source/sub.html /tmp/jinx-source/jx-check.html /tmp/jinx-source/lock.js /opt/jinx/; \
 cp /tmp/jinx-source/LICENSE /opt/jinx/THIRD_PARTY_LICENSE_GPL-3.0; \
 find /opt/jinx -type f \( -name '*.sh' -o -name '*.py' -o -name '*.tpl' -o -name '*.js' -o -name '*.html' \) -exec sed -i 's/\r$//' {} +; \
 mkdir -p /opt/jinx/segno; \
 for m in init consts encoder helpers utils writers; do t="$m.py"; [ "$m" = init ] && t="__init__.py"; mv "/opt/jinx/segno-$m.py" "/opt/jinx/segno/$t"; done; \
 chmod 755 /opt/jinx/*.sh /opt/jinx/*.py /opt/bakht/entrypoint.sh; \
 D=/etc/s6-overlay/s6-rc.d; mkdir -p "$D/user/contents.d"; \
 for svc in jx-init x-ui nginx jx-helper jx-guard; do mkdir -p "$D/$svc/dependencies.d"; touch "$D/$svc/dependencies.d/base" "$D/user/contents.d/$svc"; done; \
 echo oneshot > "$D/jx-init/type"; echo "/command/with-contenv /opt/jinx/init.sh" > "$D/jx-init/up"; \
 for svc in x-ui nginx jx-helper jx-guard; do echo longrun > "$D/$svc/type"; touch "$D/$svc/dependencies.d/jx-init"; done; \
 touch "$D/jx-guard/dependencies.d/x-ui" "$D/jx-guard/dependencies.d/nginx"; \
 printf '#!/command/with-contenv sh\nulimit -n "$(ulimit -Hn 2>/dev/null || echo 65535)" 2>/dev/null || true\ncd /app || exit 1\nexec /app/x-ui 2>&1\n' > "$D/x-ui/run"; \
 printf '#!/command/with-contenv sh\nulimit -n "$(ulimit -Hn 2>/dev/null || echo 65535)" 2>/dev/null || true\nexec nginx -c /run/jinx/nginx.conf -g "daemon off;" 2>&1\n' > "$D/nginx/run"; \
 printf '#!/command/with-contenv sh\nexec python3 /opt/jinx/helper.py 2>&1\n' > "$D/jx-helper/run"; \
 printf '#!/command/with-contenv sh\nexec python3 /opt/jinx/guard.py 2>&1\n' > "$D/jx-guard/run"; \
 chmod 755 "$D"/*/run; python3 -m py_compile /opt/jinx/*.py; rm -rf /opt/jinx/__pycache__; \
 python3 -c "import sys; sys.path.insert(0,'/opt/jinx'); import segno"; nginx -v; rm -rf /tmp/jinx-source

EXPOSE 8080
ENTRYPOINT ["/opt/bakht/entrypoint.sh"]
CMD []
