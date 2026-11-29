import time

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "ADMIN_USERNAME", "test-admin")
    monkeypatch.setattr(main, "ADMIN_PASSWORD", "a-long-test-password")
    monkeypatch.setattr(main, "SECRET_KEY", "test-secret-key-that-is-long-enough")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    monkeypatch.setattr(main, "LOGIN_MAX_FAILURES", 3)
    monkeypatch.setattr(main, "LOGIN_WINDOW_SECONDS", 900)
    monkeypatch.setattr(main, "LOGIN_BLOCK_SECONDS", 600)
    with TestClient(main.app) as test_client:
        yield test_client


def login_payload(username="test-admin", password="a-long-test-password"):
    return {"username": username, "password": password}


def test_health_reports_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_login_sets_httponly_session_and_dashboard_requires_auth(client):
    assert client.get("/api/dashboard").status_code == 401

    response = client.post("/api/login", json=login_payload())
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert client.get("/api/dashboard").status_code == 200


def test_logout_revokes_browser_cookie(client):
    assert client.post("/api/login", json=login_payload()).status_code == 200
    response = client.post("/api/logout")
    assert response.status_code == 200
    assert client.get("/api/me").status_code == 401


def test_repeated_failed_logins_are_rate_limited(client):
    for _ in range(2):
        response = client.post("/api/login", json=login_payload(password="wrong"))
        assert response.status_code == 401

    response = client.post("/api/login", json=login_payload(password="wrong"))
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0

    blocked = client.post("/api/login", json=login_payload())
    assert blocked.status_code == 429


def test_successful_login_clears_previous_failures(client):
    client.post("/api/login", json=login_payload(password="wrong"))
    client.post("/api/login", json=login_payload(password="wrong"))
    assert client.post("/api/login", json=login_payload()).status_code == 200

    client.post("/api/logout")
    for _ in range(2):
        assert client.post("/api/login", json=login_payload(password="wrong")).status_code == 401


def test_cross_origin_login_is_rejected(client):
    response = client.post(
        "/api/login",
        json=login_payload(),
        headers={"origin": "https://attacker.example"},
    )
    assert response.status_code == 403


def test_cross_site_fetch_metadata_is_rejected(client):
    response = client.post(
        "/api/logout",
        headers={"sec-fetch-site": "cross-site"},
    )
    assert response.status_code == 403


def test_expired_or_tampered_session_is_rejected(client):
    expired = main.sign_session("test-admin", int(time.time()) - 10)
    client.cookies.set(main.SESSION_COOKIE, expired)
    assert client.get("/api/me").status_code == 401

    tampered = main.sign_session("test-admin", int(time.time()) + 600) + "x"
    client.cookies.set(main.SESSION_COOKIE, tampered)
    assert client.get("/api/me").status_code == 401



def test_3xui_summary_counts_clients_and_traffic():
    from app.xui import summarize_inbounds

    now_ms = int(time.time() * 1000)
    inbounds = [
        {
            "id": 7,
            "settings": {
                "clients": [
                    {"email": "active-user", "enable": True, "expiryTime": now_ms + 60_000, "totalGB": 10},
                    {"email": "expired-user", "enable": True, "expiryTime": 1, "totalGB": 10},
                ]
            },
            "clientStats": [
                {"email": "active-user", "up": 1024, "down": 2048},
                {"email": "expired-user", "up": 4096, "down": 0},
            ],
        },
        {
            "id": 8,
            "settings": {"clients": [{"email": "other-inbound-user", "enable": True}]},
            "clientStats": [],
        },
    ]

    summary = summarize_inbounds(inbounds, inbound_id=7)
    assert summary == {
        "clients": 2,
        "active_clients": 1,
        "expired_clients": 1,
        "traffic_used_bytes": 7168,
        "inbounds": 1,
    }


def test_3xui_summary_accepts_json_encoded_settings():
    from app.xui import summarize_inbounds

    summary = summarize_inbounds([
        {
            "id": 1,
            "settings": '{"clients":[{"email":"legacy-user","enable":true}]}',
            "clientStats": [],
        }
    ])
    assert summary["clients"] == 1
    assert summary["active_clients"] == 1


def test_3xui_http_is_rejected_for_public_hosts(monkeypatch):
    from app.xui import XUIError, _configuration

    monkeypatch.setenv("XUI_BASE_URL", "http://example.com")
    monkeypatch.setenv("XUI_USERNAME", "admin")
    monkeypatch.setenv("XUI_PASSWORD", "secret")
    with pytest.raises(XUIError):
        _configuration()
