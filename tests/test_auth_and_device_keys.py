from fastapi.testclient import TestClient

from app.db.init_db import init_db
from app.main import app

init_db()
client = TestClient(app)


def _register_or_login(email: str = "auth-flow@example.com", password: str = "StrongPass123!") -> dict:
    register_payload = {"email": email, "password": password, "display_name": "Auth Flow"}
    register = client.post("/api/v1/auth/register", json=register_payload)
    if register.status_code == 200:
        return register.json()
    assert register.status_code == 409, register.text
    login = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert login.status_code == 200, login.text
    return login.json()


def test_refresh_and_revoke_flow():
    tokens = _register_or_login(email="refresh-flow@example.com")
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text
    new_tokens = refreshed.json()
    assert new_tokens["access_token"]
    revoke = client.post("/api/v1/auth/revoke", json={"refresh_token": new_tokens["refresh_token"]})
    assert revoke.status_code == 200, revoke.text
    retry_refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert retry_refresh.status_code == 401


def test_password_reset_request_hides_token_when_disabled(monkeypatch):
    _register_or_login(email="reset-hidden@example.com")
    monkeypatch.setattr("app.core.config.settings.auth_expose_action_tokens", False)
    response = client.post("/api/v1/auth/password-reset/request", json={"email": "reset-hidden@example.com"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "reset_token" not in body
    assert body["status"] == "ok"


def test_device_start_requires_valid_api_key(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.hardware_device_api_keys", ("device-key-1",))
    monkeypatch.setattr("app.core.config.settings.hardware_ingest_user_id", "hardware-owner")
    payload = {
        "session_id": "dev-sess-1",
        "driver_id": "driver-1",
        "car_id": "car-1",
        "device_id": "box-v1",
    }

    unauthorized = client.post("/api/v1/ingest/device/sessions/start", json=payload)
    assert unauthorized.status_code == 401, unauthorized.text

    ok = client.post(
        "/api/v1/ingest/device/sessions/start",
        json=payload,
        headers={"X-Device-Api-Key": "device-key-1"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["owner_user_id"] == "hardware-owner"
