import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session
from app.main import app
from app.core.config import settings
from app.db.session import engine, init_db
from app.services.auth_service import auth_service

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()

@pytest.fixture
def client():
    with Session(engine) as session:
        user = auth_service.get_or_create_google_user(
            session,
            {
                "sub": "google-sub-api-suite",
                "email": "suite.api@antirrecetario.com.ar",
                "name": "Usuario Suite API",
                "picture": None
            }
        )
        token = auth_service.create_session_token(user)

    test_client = TestClient(app)
    test_client.cookies.set(settings.SESSION_COOKIE_NAME, token)
    return test_client

def test_list_components(client):
    response = client.get("/api/components")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 55
    assert any(c["id"] == "comp_prot_3" for c in data)

def test_list_catalog_plates(client):
    response = client.get("/api/catalog")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 308
    assert data[0]["id"] == "plate_cat_01"

def test_catalog_matching_endpoint(client):
    # Probar bife con puré y rúcula (plate_cat_01)
    payload = {
        "selection": {
            "Proteina": ["comp_prot_3"],
            "Carbohidrato": ["comp_carb_3"],
            "Vegetal": ["comp_veg_1"],
            "Grasa": ["comp_fat_1"]
        },
        "modo": "caliente",
        "threshold": 80
    }
    response = client.post("/api/catalog/match", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["matched"] is True
    assert data["score"] == 100
    assert data["plate"]["id"] == "plate_cat_01"
    assert data["hasImage"] is True

def test_user_plates_crud(client):
    plate_payload = {
        "nombre": "Mi Bife Favorito de Prueba",
        "modo": "caliente",
        "proteina_ids": ["comp_prot_3"],
        "carbo_ids": ["comp_carb_3"],
        "vegetal_ids": ["comp_veg_1"],
        "grasa_ids": ["comp_fat_1"],
        "catalog_plate_id": "plate_cat_01",
        "imagen_url": "img/platos/plate_cat_01.jpg",
        "pasos": ["Paso 1", "Paso 2"],
        "es_favorito": True
    }
    # Create
    create_res = client.post("/api/user-plates", json=plate_payload)
    assert create_res.status_code == 200
    created = create_res.json()
    plate_id = created["id"]
    assert created["nombre"] == "Mi Bife Favorito de Prueba"

    # List
    list_res = client.get("/api/user-plates")
    assert list_res.status_code == 200
    plates = list_res.json()
    assert any(p["id"] == plate_id for p in plates)

    # Delete
    del_res = client.delete(f"/api/user-plates/{plate_id}")
    assert del_res.status_code == 200
    assert del_res.json()["ok"] is True

def test_gemini_refine_endpoint(client, monkeypatch):
    async def mock_refine_steps(components, mode):
        return {
            "titulo": "Plato de Prueba Reoptimizado",
            "pasos": [
                "Paso 1: Dorar proteína en sartén caliente.",
                "Paso 2: Sumar vegetales y base de carbohidratos.",
                "Paso 3: Servir con un toque de oliva."
            ]
        }

    from app.services.ai_service import ai_service
    monkeypatch.setattr(ai_service, "refine_steps", mock_refine_steps)

    payload = {
        "components": [
            {"id": "comp_prot_1", "nombre": "Pechuga de Pollo", "categoria": "Proteina"},
            {"id": "comp_veg_1", "nombre": "Rúcula", "categoria": "Vegetal"}
        ],
        "modo": "caliente"
    }

    res = client.post("/api/gemini/refine", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["titulo"] == "Plato de Prueba Reoptimizado"
    assert len(data["pasos"]) == 3
