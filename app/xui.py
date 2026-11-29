from __future__ import annotations

import json
import logging
import os
import time
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger("bakht.xui")


class XUIError(RuntimeError):
    """A safe, user-facing 3X-UI integration error."""


def _decode_json(value: object) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def summarize_inbounds(inbounds: list[dict], inbound_id: int | None = None) -> dict:
    """Convert 3X-UI inbound/client records into aggregate dashboard metrics."""
    selected = [
        item for item in inbounds
        if isinstance(item, dict) and (inbound_id is None or int(item.get("id") or 0) == inbound_id)
    ]
    now_ms = int(time.time() * 1000)
    clients = 0
    active = 0
    expired = 0
    traffic = 0
    seen: set[tuple[int, str]] = set()

    for inbound in selected:
        settings = _decode_json(inbound.get("settings"))
        client_list = settings.get("clients", [])
        stats_list = inbound.get("clientStats", [])
        if not isinstance(client_list, list):
            client_list = []
        if not isinstance(stats_list, list):
            stats_list = []

        stats_by_email = {
            str(row.get("email", "")).casefold(): row
            for row in stats_list if isinstance(row, dict) and row.get("email")
        }

        for client in client_list:
            if not isinstance(client, dict):
                continue
            email = str(client.get("email", "")).strip()
            identity = (int(inbound.get("id") or 0), email.casefold())
            if identity in seen:
                continue
            seen.add(identity)
            clients += 1
            stat = stats_by_email.get(email.casefold(), {})
            up = max(0, int(stat.get("up") or 0))
            down = max(0, int(stat.get("down") or 0))
            used = up + down
            traffic += used

            expiry = int(client.get("expiryTime") or 0)
            total_gb = max(0, int(client.get("totalGB") or 0))
            quota = total_gb * 1024 * 1024 * 1024
            is_expired = (expiry > 0 and expiry <= now_ms) or (quota > 0 and used >= quota)
            if bool(client.get("enable", True)) and not is_expired:
                active += 1
            else:
                expired += 1

    return {
        "clients": clients,
        "active_clients": active,
        "expired_clients": expired,
        "traffic_used_bytes": traffic,
        "inbounds": len(selected),
    }


def _configuration() -> tuple[str, str, str, bool, int | None] | None:
    base_url = os.getenv("XUI_BASE_URL", "").strip()
    username = os.getenv("XUI_USERNAME", "").strip()
    password = os.getenv("XUI_PASSWORD", "")
    if not (base_url and username and password):
        return None

    parsed = urlsplit(base_url)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise XUIError("نشانی اتصال 3X-UI معتبر نیست")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise XUIError("نشانی 3X-UI نباید شامل اطلاعات ورود، query یا fragment باشد")
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise XUIError("برای اتصال غیرمحلی به 3X-UI باید HTTPS فعال باشد")

    verify_tls = os.getenv("XUI_VERIFY_TLS", "true").lower() == "true"
    raw_id = os.getenv("XUI_INBOUND_ID", "").strip()
    try:
        inbound_id = int(raw_id) if raw_id else None
    except ValueError as exc:
        raise XUIError("شناسه Inbound باید عددی باشد") from exc
    if inbound_id is not None and inbound_id <= 0:
        raise XUIError("شناسه Inbound باید بزرگ‌تر از صفر باشد")
    return base_url.rstrip("/") + "/", username, password, verify_tls, inbound_id


async def fetch_xui_snapshot() -> dict:
    """Connect to 3X-UI v2.9.x using its login cookie and read-only inbound API."""
    config = _configuration()
    if config is None:
        return {
            "configured": False,
            "connected": False,
            "clients": 0,
            "active_clients": 0,
            "expired_clients": 0,
            "traffic_used_bytes": 0,
            "inbounds": 0,
            "notice": "اتصال 3X-UI تنظیم نشده است؛ آمار کاربران و ترافیک هنوز واقعی نیست.",
        }

    base_url, username, password, verify_tls, inbound_id = config
    timeout = httpx.Timeout(12.0, connect=5.0)
    try:
        async with httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            verify=verify_tls,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            login = await client.post(
                "login",
                json={"username": username, "password": password},
            )
            login.raise_for_status()
            login_data = login.json()
            if not isinstance(login_data, dict) or login_data.get("success") is not True:
                raise XUIError("ورود به 3X-UI ناموفق بود؛ اطلاعات ورود را بررسی کنید")

            response = await client.get("panel/api/inbounds/list")
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("success") is not True:
                raise XUIError("دریافت اطلاعات Inbound از 3X-UI ناموفق بود")
            inbounds = payload.get("obj")
            if not isinstance(inbounds, list):
                raise XUIError("پاسخ Inbound از 3X-UI ساختار معتبر ندارد")

            summary = summarize_inbounds(inbounds, inbound_id)
            return {
                "configured": True,
                "connected": True,
                **summary,
                "notice": "آمار از API پنل 3X-UI دریافت شده است.",
            }
    except XUIError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        logger.warning("3X-UI connection failed: %s", type(exc).__name__)
        raise XUIError("ارتباط با 3X-UI برقرار نشد؛ آدرس، دسترسی API و گواهی TLS را بررسی کنید") from exc
