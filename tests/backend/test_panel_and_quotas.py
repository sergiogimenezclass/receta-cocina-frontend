import uuid
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from app.main import app
from app.core.config import settings
from app.db.models import AuthorizedAccount, ImageGenerationLog
from app.db.session import engine, init_db
from app.services.auth_service import auth_service
from app.services.image_gen_service import image_gen_service

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()

def _make_client_for_email(email: str, name: str) -> TestClient:
    with Session(engine) as session:
        user = auth_service.get_or_create_google_user(
            session,
            {"sub": f"sub_{email}", "email": email, "name": name, "picture": None}
        )
        token = auth_service.create_session_token(user)
    c = TestClient(app)
    c.cookies.set(settings.SESSION_COOKIE_NAME, token)
    return c

def _cleanup_emails(emails: list[str]):
    with Session(engine) as session:
        for email in emails:
            accs = session.exec(select(AuthorizedAccount).where(AuthorizedAccount.email == email)).all()
            for a in accs:
                session.delete(a)
            logs = session.exec(select(ImageGenerationLog).where(ImageGenerationLog.user_email == email)).all()
            for lg in logs:
                session.delete(lg)
        session.commit()

def test_full_superadmin_nutritionist_patient_and_image_quotas(monkeypatch):
    tag = uuid.uuid4().hex[:6]
    nutri_a_email = f"nutri_a_{tag}@example.com"
    nutri_b_email = f"nutri_b_{tag}@example.com"
    pat_1_email = f"pat_1_{tag}@example.com"
    pat_2_email = f"pat_2_{tag}@example.com"
    pat_3_email = f"pat_3_{tag}@example.com"
    all_emails = [nutri_a_email, nutri_b_email, pat_1_email, pat_2_email, pat_3_email]

    async def fake_generate(plate_name, ingredients, modo="caliente"):
        return f"/generated-images/mock_{uuid.uuid4().hex[:8]}.png"

    monkeypatch.setattr(image_gen_service, "generate_plate_image", fake_generate)

    try:
        admin = _make_client_for_email("gimenezsergio123@gmail.com", "Admin")

        # 1. Superadmin crea Nutricionista A (max 2 pacientes, bolsa 3 imágenes/mes) y Nutricionista B
        res_a = admin.post("/api/admin/nutritionists", json={
            "email": nutri_a_email,
            "nombre": "Lic. Ana",
            "max_patients": 2,
            "max_images_per_month": 3
        })
        assert res_a.status_code == 200
        nutri_a_id = res_a.json()["id"]

        res_b = admin.post("/api/admin/nutritionists", json={
            "email": nutri_b_email,
            "nombre": "Lic. Bruno",
            "max_patients": 5,
            "max_images_per_month": 10
        })
        assert res_b.status_code == 200

        nutri_a = _make_client_for_email(nutri_a_email, "Lic. Ana")
        nutri_b = _make_client_for_email(nutri_b_email, "Lic. Bruno")

        # Nutricionista no puede acceder al panel de Superadmin
        assert nutri_a.get("/api/admin/nutritionists").status_code == 403

        # 2. Nutricionista A crea 2 pacientes (pat_1 con tope 1, pat_2 sin tope individual)
        p1_res = nutri_a.post("/api/nutritionist/patients", json={
            "email": pat_1_email,
            "nombre": "Paciente Uno",
            "max_images_per_month": 1
        })
        assert p1_res.status_code == 200
        pat_1_id = p1_res.json()["id"]

        p2_res = nutri_a.post("/api/nutritionist/patients", json={
            "email": pat_2_email,
            "nombre": "Paciente Dos",
            "max_images_per_month": 0
        })
        assert p2_res.status_code == 200

        # 3. Intentar superar límite de pacientes (3ro) -> 400
        p3_fail = nutri_a.post("/api/nutritionist/patients", json={
            "email": pat_3_email,
            "nombre": "Paciente Tres",
            "max_images_per_month": 0
        })
        assert p3_fail.status_code == 400

        # 4. Aislamiento entre nutricionistas: Nutri B no puede editar ni borrar paciente de Nutri A
        assert nutri_b.patch(f"/api/nutritionist/patients/{pat_1_id}", json={"is_active": False}).status_code == 404
        assert nutri_b.delete(f"/api/nutritionist/patients/{pat_1_id}").status_code == 404

        # 5. Paciente no puede acceder al panel de nutricionista ni de superadmin
        pat_1 = _make_client_for_email(pat_1_email, "Paciente Uno")
        pat_2 = _make_client_for_email(pat_2_email, "Paciente Dos")
        assert pat_1.get("/api/nutritionist/summary").status_code == 403
        assert pat_1.get("/api/admin/nutritionists").status_code == 403
        assert pat_1.get("/api/components").status_code == 200

        # 6. Cupo individual de Paciente 1 (tope 1 de la bolsa de 3)
        g1 = pat_1.post("/api/images/generate", json={"plate_name": "Pollo con papa", "ingredients": ["Pollo", "Papa"], "modo": "caliente"})
        assert g1.status_code == 200
        assert g1.json()["quota"]["used_month"] == 1
        assert g1.json()["quota"]["remaining"] == 0
        assert g1.json()["quota"]["pool_used_month"] == 1

        # 2da imagen de Paciente 1 rechazada por tope individual -> 429
        g1_over = pat_1.post("/api/images/generate", json={"plate_name": "Otro plato", "ingredients": ["Pollo"], "modo": "caliente"})
        assert g1_over.status_code == 429

        # 7. Paciente 2 consume las 2 imágenes restantes de la bolsa compartida (total bolsa = 3/3)
        assert pat_2.post("/api/images/generate", json={"plate_name": "Plato A", "ingredients": ["Carne"], "modo": "caliente"}).status_code == 200
        g2_last = pat_2.post("/api/images/generate", json={"plate_name": "Plato B", "ingredients": ["Pescado"], "modo": "frio"})
        assert g2_last.status_code == 200
        assert g2_last.json()["quota"]["pool_used_month"] == 3
        assert g2_last.json()["quota"]["remaining"] == 0

        # Bolsa agotada -> tanto Paciente 2 como Nutricionista A reciben 429
        assert pat_2.post("/api/images/generate", json={"plate_name": "Plato C", "ingredients": ["Huevo"], "modo": "caliente"}).status_code == 429
        assert nutri_a.post("/api/images/generate", json={"plate_name": "Plato Nutri", "ingredients": ["Tofu"], "modo": "caliente"}).status_code == 429

        # 8. Pausa en cascada: si Superadmin pausa al Nutricionista A, su paciente queda bloqueado con 403
        pause_res = admin.patch(f"/api/admin/nutritionists/{nutri_a_id}", json={"is_active": False})
        assert pause_res.status_code == 200
        assert pat_2.get("/api/components").status_code == 403
        assert pat_2.get("/api/auth/me").json()["user"]["reason"] == "nutritionist_paused"
    finally:
        _cleanup_emails(all_emails)
