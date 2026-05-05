from fastapi.testclient import TestClient

from app.db.init_db import init_db
from app.main import app

init_db()
client = TestClient(app)


def _auth_headers() -> dict[str, str]:
    payload = {
        "email": "mobile-test@example.com",
        "password": "StrongPass123!",
        "display_name": "Mobile Tester",
    }
    register = client.post("/api/v1/auth/register", json=payload)
    if register.status_code not in {200, 409}:
        raise AssertionError(register.text)
    if register.status_code == 200:
        token = register.json()["access_token"]
    else:
        login = client.post("/api/v1/auth/login", data={"username": payload["email"], "password": payload["password"]})
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _valid_payload() -> dict:
    return {
        "sessionId": "mobile-session-001",
        "trackName": "Yas Drift Pad",
        "car": "Nissan 350Z",
        "durationSec": 95,
        "topSpeedKmh": 106,
        "maxG": 1.21,
        "maxSlipAngleDeg": 39,
        "path": [
            {"t": 0.0, "x": 0.0, "y": 0.0, "speed": 40, "g": 0.30, "slipAngle": 12, "rpm": 4000, "throttle": 35},
            {"t": 0.2, "x": 1.2, "y": 0.7, "speed": 46, "g": 0.42, "slipAngle": 15, "rpm": 4300, "throttle": 41},
            {"t": 0.4, "x": 2.6, "y": 1.6, "speed": 52, "g": 0.53, "slipAngle": 19, "rpm": 4600, "throttle": 46},
            {"t": 0.6, "x": 3.9, "y": 2.9, "speed": 56, "g": 0.64, "slipAngle": 22, "rpm": 4900, "throttle": 51},
            {"t": 0.8, "x": 5.1, "y": 4.2, "speed": 59, "g": 0.71, "slipAngle": 24, "rpm": 5100, "throttle": 57},
            {"t": 1.0, "x": 6.0, "y": 5.1, "speed": 57, "g": 0.67, "slipAngle": 21, "rpm": 5000, "throttle": 52},
        ],
    }


def test_mobile_analyze_happy_path_returns_score_and_tips():
    response = client.post("/api/v1/mobile/analyze", json=_valid_payload(), headers=_auth_headers())
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body["score"].keys()) == {"overall", "angle", "smoothness", "line", "speed"}
    assert len(body["tips"]) >= 2
    assert body["score"]["overall"] > 0


def test_mobile_analyze_invalid_payload_returns_422_field_details():
    invalid = _valid_payload()
    invalid["path"] = invalid["path"][:2]
    response = client.post("/api/v1/mobile/analyze", json=invalid, headers=_auth_headers())
    assert response.status_code == 422
    details = response.json()["detail"]
    assert any("path" in str(item.get("loc", "")) for item in details)


def test_mobile_analyze_ai_timeout_uses_fallback(monkeypatch):
    monkeypatch.setattr("app.api.routes_mobile._primary_analysis", lambda _payload: (_ for _ in ()).throw(TimeoutError("ai timeout")))
    response = client.post("/api/v1/mobile/analyze", json=_valid_payload(), headers=_auth_headers())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["score"]["overall"] > 0
    assert any(tip["id"] == "analysis-fallback" for tip in body["tips"])


def test_mobile_analyze_allows_valid_app_api_key(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.mobile_app_api_keys", ("mobile-key-1",))
    response = client.post(
        "/api/v1/mobile/analyze",
        json=_valid_payload(),
        headers={"X-App-Api-Key": "mobile-key-1"},
    )
    assert response.status_code == 200, response.text


def test_mobile_analyze_blocks_unauthenticated_when_disabled(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.mobile_allow_unauthenticated", False)
    response = client.post("/api/v1/mobile/analyze", json=_valid_payload())
    assert response.status_code == 401, response.text
