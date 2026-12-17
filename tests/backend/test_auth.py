import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db.session import init_db
from app.services.auth_service import auth_service

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()

@pytest.fixture
def client():
    return TestClient(app)

def test_privacy_policy_route(client):
    res = client.get("/privacidad")
    assert res.status_code == 200
    assert "Política de Privacidad" in res.text

def test_auth_config_endpoint(client):
    res = client.get("/api/auth/config")
    assert res.status_code == 200
    data = res.json()
    assert "google_client_id" in data
    assert "enabled" in data

def test_auth_me_unauthenticated(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 200
    data = res.json()
    assert data["authenticated"] is False
    assert data["user"] is None

def test_google_login_flow_and_logout(client, monkeypatch):
    def mock_verify(token: str):
        if token != "valid-google-id-token-123":
            raise ValueError("Token expirado o firma inválida")
        return {
            "sub": "google-sub-test-999",
            "email": "test.oauth@example.com",
            "name": "Sergio Prueba",
            "picture": "https://lh3.googleusercontent.com/a/test-avatar"
        }

    monkeypatch.setattr(auth_service, "verify_google_id_token", mock_verify)

    # 1. Token inválido -> 401
    bad_res = client.post("/api/auth/google", json={"credential": "invalid-token-value"})
    assert bad_res.status_code == 401

    # 2. Token válido -> 200 + cookie HttpOnly
    ok_res = client.post("/api/auth/google", json={"credential": "valid-google-id-token-123"})
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["ok"] is True
    assert body["user"]["email"] == "test.oauth@example.com"
    assert body["user"]["nombre"] == "Sergio Prueba"
    assert settings.SESSION_COOKIE_NAME in ok_res.cookies

    # 3. Sesión persistida en /api/auth/me
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["authenticated"] is True
    assert me_data["user"]["email"] == "test.oauth@example.com"

    # 4. Logout limpia la cookie
    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 200
    assert logout_res.json()["ok"] is True

    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 200
    assert me_after.json()["authenticated"] is False
