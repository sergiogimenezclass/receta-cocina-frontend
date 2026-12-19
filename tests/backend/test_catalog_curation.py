import os
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.main import app
from app.core.config import settings
from app.db.models import CatalogPlate, ImageGenerationLog
from app.db.session import engine, init_db
from app.services.auth_service import auth_service
from app.services.image_gen_service import GENERATED_IMAGES_DIR, image_gen_service
from app.services.matcher_service import matcher_service

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()

def _admin_client() -> TestClient:
    with Session(engine) as session:
        user = auth_service.get_or_create_google_user(
            session,
            {"sub": "sub_superadmin_curation", "email": "gimenezsergio123@gmail.com", "name": "Admin", "picture": None}
        )
        token = auth_service.create_session_token(user)
    c = TestClient(app)
    c.cookies.set(settings.SESSION_COOKIE_NAME, token)
    return c

def test_generated_photo_curation_approval_and_catalog_match(monkeypatch):
    tag = uuid.uuid4().hex[:6]
    created_files = []
    created_log_ids = []
    created_plate_ids = []

    async def fake_generate(plate_name, ingredients, modo="caliente"):
        os.makedirs(GENERATED_IMAGES_DIR, exist_ok=True)
        fname = f"test_cur_{tag}_{uuid.uuid4().hex[:6]}.png"
        fpath = os.path.join(GENERATED_IMAGES_DIR, fname)
        with open(fpath, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\nfake")
        created_files.append(fpath)
        return f"/generated-images/{fname}", f"Top-down photo prompt for {plate_name}"

    monkeypatch.setattr(image_gen_service, "generate_plate_image", fake_generate)
    admin = _admin_client()

    try:
        # 1. Generar foto con prompt usuario + salida IA + cuadrantes (combinación inusual que no está en catálogo)
        gen_res = admin.post("/api/images/generate", json={
            "plate_name": f"Hígado con Avena y Remolacha {tag}",
            "ingredients": ["Bife de Hígado Encebollado", "Avena", "Remolacha", "Manteca"],
            "modo": "frio",
            "user_prompt": "Tengo hígado, avena, remolacha y manteca para comer frío",
            "ai_steps": [
                "Paso 1: Saltear hígado y enfriar.",
                "Paso 2: Mezclar avena hidratada con remolacha.",
                "Paso 3: Terminar con un toque de manteca."
            ],
            "quadrants": {
                "Proteina": ["comp_prot_19"],
                "Carbohidrato": ["comp_carb_9"],
                "Vegetal": ["comp_veg_14"],
                "Grasa": ["comp_fat_7"]
            }
        })
        assert gen_res.status_code == 200
        gen_data = gen_res.json()
        log_id_1 = gen_data["log_id"]
        created_log_ids.append(log_id_1)
        assert gen_data["review_status"] == "pending"

        # 2. Verificar que aparece en la cola pendiente con todo el contexto guardado
        pending_res = admin.get("/api/admin/generated-images?status=pending")
        assert pending_res.status_code == 200
        found = next((x for x in pending_res.json() if x["id"] == log_id_1), None)
        assert found is not None
        assert found["user_prompt"] == "Tengo hígado, avena, remolacha y manteca para comer frío"
        assert len(found["ai_response"]["pasos"]) == 3
        assert "Top-down photo prompt" in found["image_prompt"]
        assert found["proteina_id"] == "comp_prot_19"

        # 3. Aprobar individualmente con nombre corregido
        approve_res = admin.post(f"/api/admin/generated-images/{log_id_1}/approve", json={
            "nombre": f"Plato Curado Oficial {tag}"
        })
        assert approve_res.status_code == 200
        approved_data = approve_res.json()
        assert approved_data["review_status"] == "approved"
        new_plate_id = approved_data["approved_catalog_plate_id"]
        assert new_plate_id.startswith("plate_cat_")
        created_plate_ids.append(new_plate_id)

        # 4. Inmediatamente después, el matcher del catálogo debe encontrarlo con 100% y foto real
        match_res = admin.post("/api/catalog/match", json={
            "selection": {
                "Proteina": ["comp_prot_19"],
                "Carbohidrato": ["comp_carb_9"],
                "Vegetal": ["comp_veg_14"],
                "Grasa": ["comp_fat_7"]
            },
            "modo": "frio",
            "threshold": 80
        })
        assert match_res.status_code == 200
        mdata = match_res.json()
        assert mdata["matched"] is True
        assert mdata["score"] == 100
        assert mdata["hasImage"] is True
        assert mdata["plate"]["id"] == new_plate_id
        assert mdata["plate"]["nombre"] == f"Plato Curado Oficial {tag}"

        # 5. Probar descarte y aprobación en lote
        gen_2 = admin.post("/api/images/generate", json={
            "plate_name": f"Descartar {tag}",
            "ingredients": ["Pollo"],
            "modo": "caliente",
            "user_prompt": "solo pollo",
            "ai_steps": ["Paso 1"],
            "quadrants": {"Proteina": ["comp_prot_1"]}
        }).json()
        created_log_ids.append(gen_2["log_id"])
        rej_res = admin.post(f"/api/admin/generated-images/{gen_2['log_id']}/reject")
        assert rej_res.status_code == 200
        assert rej_res.json()["review_status"] == "rejected"

        gen_3 = admin.post("/api/images/generate", json={
            "plate_name": f"Lote Batch {tag}",
            "ingredients": ["Atún"],
            "modo": "frio",
            "user_prompt": "atun frio",
            "ai_steps": ["Paso 1"],
            "quadrants": {"Proteina": ["comp_prot_11"]}
        }).json()
        created_log_ids.append(gen_3["log_id"])
        batch_res = admin.post("/api/admin/generated-images/approve-batch", json={"ids": [gen_3["log_id"]]})
        assert batch_res.status_code == 200
        assert batch_res.json()["approved_count"] == 1
        created_plate_ids.append(batch_res.json()["approved"][0]["catalog_plate_id"])

        # 6. Exportación JSON de aprobados
        exp_res = admin.get("/api/admin/generated-images/export-approved")
        assert exp_res.status_code == 200
        exp_ids = {p["id"] for p in exp_res.json()["platos"]}
        assert new_plate_id in exp_ids
    finally:
        with Session(engine) as session:
            for pid in created_plate_ids:
                p = session.get(CatalogPlate, pid)
                if p:
                    session.delete(p)
            for lid in created_log_ids:
                lg = session.get(ImageGenerationLog, lid)
                if lg:
                    session.delete(lg)
            session.commit()
            matcher_service.reload_cache(session)
        for fp in created_files:
            if os.path.exists(fp):
                os.remove(fp)
