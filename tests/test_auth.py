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
