#!/bin/sh
set -eu

if [ -z "\${BAKHT_ADMIN_USERNAME:-}" ] && [ -n "\${JX_ADMIN_USER:-}" ]; then
  BAKHT_ADMIN_USERNAME="$JX_ADMIN_USER"
fi
if [ -z "\${BAKHT_ADMIN_PASSWORD:-}" ] && [ -n "\${JX_ADMIN_PASS:-}" ]; then
  BAKHT_ADMIN_PASSWORD="$JX_ADMIN_PASS"
fi

if [ -z "\${BAKHT_ADMIN_USERNAME:-}" ] || [ -z "\${BAKHT_ADMIN_PASSWORD:-}" ]; then
  echo "[BAKHT] Set BAKHT_ADMIN_USERNAME and BAKHT_ADMIN_PASSWORD before first start." >&2
  exit 1
fi
if [ "\${#BAKHT_ADMIN_PASSWORD}" -lt 14 ]; then
  echo "[BAKHT] BAKHT_ADMIN_PASSWORD must contain at least 14 characters." >&2
  exit 1
fi

export JX_ADMIN_USER="$BAKHT_ADMIN_USERNAME"
export JX_ADMIN_PASS="$BAKHT_ADMIN_PASSWORD"
export PYTHONUNBUFFERED=1
mkdir -p /etc/x-ui /run/jinx
exec /init
