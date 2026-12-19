import jwt
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.main import app
from app.core.config import settings
from app.db.session import engine, init_db
from app.services.auth_service import auth_service

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()

@pytest.fixture
def client():
    return TestClient(app)

from datetime import datetime, timezone
from app.db.models import AuthorizedAccount

def _ensure_authorized_nutritionist(session: Session, email: str, name: str):
    existing = session.exec(select(AuthorizedAccount).where(AuthorizedAccount.email == email)).first()
    if not existing:
        now = datetime.now(timezone.utc).isoformat()
        session.add(AuthorizedAccount(
            id=f"test_nut_{email.split('@')[0]}",
            email=email,
            nombre=name,
            role="nutritionist",
            is_active=True,
            max_patients=10,
            max_images_per_month=20,
            created_at=now,
            updated_at=now
        ))
        session.commit()

def _build_auth_client(google_sub: str, email: str, name: str, authorize: bool = True) -> TestClient:
    with Session(engine) as session:
        if authorize:
            _ensure_authorized_nutritionist(session, email, name)
        user = auth_service.get_or_create_google_user(
            session,
            {"sub": google_sub, "email": email, "name": name, "picture": None}
        )
        token = auth_service.create_session_token(user)
    c = TestClient(app)
    c.cookies.set(settings.SESSION_COOKIE_NAME, token)
    return c

def test_privacy_policy_route(client):
    res = client.get("/privacidad")
    assert res.status_code == 200
    assert "Política de Privacidad" in res.text
    assert "antirrecetario.com.ar" in res.text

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

def test_private_endpoints_reject_unauthenticated_requests(client):
    assert client.get("/api/components").status_code == 401
    assert client.post("/api/components", json={"nombre": "Test", "categoria": "Proteina"}).status_code == 401
    assert client.get("/api/catalog").status_code == 401
    assert client.post("/api/catalog/match", json={"selection": {}, "modo": "caliente"}).status_code == 401
    assert client.get("/api/user-plates").status_code == 401
    assert client.post("/api/user-plates", json={"nombre": "Hack"}).status_code == 401
    assert client.get("/api/planner").status_code == 401
    assert client.put("/api/planner", json={"slots": []}).status_code == 401
    assert client.post("/api/gemini/assemble", json={"text": "pollo con arroz"}).status_code == 401
    assert client.post("/api/gemini/refine", json={"components": [], "modo": "caliente"}).status_code == 401

def test_forged_session_cookie_is_rejected():
    forged_jwt = jwt.encode({"sub": "usr_fake", "email": "hacker@evil.com"}, "wrong-secret-key-at-least-32-bytes-long", algorithm="HS256")
    c = TestClient(app)
    c.cookies.set(settings.SESSION_COOKIE_NAME, forged_jwt)
    assert c.get("/api/user-plates").status_code == 401
    assert c.post("/api/gemini/assemble", json={"text": "bife con papa"}).status_code == 401

def test_user_plates_isolation_prevents_idor():
    client_a = _build_auth_client("sub-idor-user-a", "user.a@example.com", "Usuario A")
    client_b = _build_auth_client("sub-idor-user-b", "user.b@example.com", "Usuario B")

    create_res = client_a.post("/api/user-plates", json={
        "nombre": "Receta Privada de A",
        "modo": "caliente",
        "proteina_ids": ["comp_prot_1"],
        "carbo_ids": ["comp_carb_1"],
        "vegetal_ids": ["comp_veg_1"],
        "grasa_ids": ["comp_fat_1"],
        "pasos": ["Paso 1"]
    })
    assert create_res.status_code == 200
    plate_id = create_res.json()["id"]

    # Usuario B no ve el plato de A
    b_plates = client_b.get("/api/user-plates").json()
    assert not any(p["id"] == plate_id for p in b_plates)

    # Usuario B no puede borrar el plato de A
    del_by_b = client_b.delete(f"/api/user-plates/{plate_id}")
    assert del_by_b.status_code == 404

    # Usuario A sí sigue viéndolo y puede borrarlo
    a_plates = client_a.get("/api/user-plates").json()
    assert any(p["id"] == plate_id for p in a_plates)
    assert client_a.delete(f"/api/user-plates/{plate_id}").status_code == 200

def test_uninvited_authenticated_user_gets_403():
    uninvited = _build_auth_client("sub-uninvited-xyz", "no.invitado@example.com", "No Invitado", authorize=False)
    me = uninvited.get("/api/auth/me").json()
    assert me["authenticated"] is True
    assert me["user"]["authorized"] is False
    assert me["user"]["reason"] == "not_authorized"
    assert uninvited.get("/api/components").status_code == 403
    assert uninvited.post("/api/gemini/assemble", json={"text": "pollo"}).status_code == 403

def test_cors_origins_do_not_allow_wildcard():
    origins = settings.get_allowed_origins()
    assert "*" not in origins
    assert "https://antirrecetario.com.ar" in origins
