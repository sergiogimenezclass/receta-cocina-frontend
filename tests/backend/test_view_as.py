import uuid
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.db.models import AuthorizedAccount, User
from app.db.session import engine, init_db
from app.main import app
from app.services.auth_service import auth_service
from app.services.view_as_service import (
    DEMO_NUTRITIONIST_EMAIL,
    DEMO_PATIENT_EMAIL,
    VIEW_AS_COOKIE_NAME,
)


def _client_for(email: str, nombre: str) -> TestClient:
    init_db()
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email)).first()
        if not user:
            user = User(
                id=f"usr_{uuid.uuid4().hex[:10]}",
                google_sub=f"sub_{uuid.uuid4().hex[:12]}",
                email=email,
                nombre=nombre,
                avatar_url="",
                created_at="2026-12-29T00:00:00+00:00",
                last_login_at="2026-12-29T00:00:00+00:00",
            )
            session.add(user)
            session.commit()
            session.refresh(user)
        token = auth_service.create_session_token(user)
    c = TestClient(app)
    c.cookies.set(settings.SESSION_COOKIE_NAME, token)
    return c


def test_superadmin_view_as_nutritionist_and_patient_full_interactive_and_isolated():
    init_db()
    tag = uuid.uuid4().hex[:6]
    temp_patient_email = f"demo_pat_{tag}@example.com"
    non_admin_email = f"regular_{tag}@example.com"

    admin = _client_for("gimenezsergio123@gmail.com", "Sergio Admin")

    try:
        # 1. Estado inicial: superadmin real, sin impersonación
        r_me0 = admin.get("/api/auth/me")
        assert r_me0.status_code == 200
        u0 = r_me0.json()["user"]
        assert u0["role"] == "superadmin"
        assert u0["real_role"] == "superadmin"
        assert u0["is_impersonating"] is False

        # 2. Cambiar a vista previa Nutricionista
        r_v1 = admin.post("/api/admin/view-as", json={"role": "nutritionist"})
        assert r_v1.status_code == 200
        assert r_v1.json()["view_as"] == "nutritionist"

        r_me1 = admin.get("/api/auth/me")
        u1 = r_me1.json()["user"]
        assert u1["role"] == "nutritionist"
        assert u1["real_role"] == "superadmin"
        assert u1["is_impersonating"] is True
        assert u1["email"] == DEMO_NUTRITIONIST_EMAIL
        assert u1["image_quota"]["limit_month"] == 20

        # 3. Interactivo completo: consultar panel nutricionista y dar de alta/baja un paciente de prueba
        r_sum = admin.get("/api/nutritionist/summary")
        assert r_sum.status_code == 200
        sum_data = r_sum.json()
        assert sum_data["max_patients"] == 5
        assert sum_data["max_images_per_month"] == 20
        assert any(p["email"] == DEMO_PATIENT_EMAIL for p in sum_data["patients"])

        r_create_pat = admin.post("/api/nutritionist/patients", json={
            "email": temp_patient_email,
            "nombre": "Paciente Test Demo",
            "max_images_per_month": 4,
        })
        assert r_create_pat.status_code == 200
        created_pat_id = r_create_pat.json()["id"]

        r_del_pat = admin.delete(f"/api/nutritionist/patients/{created_pat_id}")
        assert r_del_pat.status_code == 200

        # 4. Cuenta demo NO debe ensuciar el listado comercial de /api/admin/nutritionists
        r_admin_nutris = admin.get("/api/admin/nutritionists")
        assert r_admin_nutris.status_code == 200
        assert all(n["email"] != DEMO_NUTRITIONIST_EMAIL for n in r_admin_nutris.json())

        # 5. Cambiar a vista previa Paciente
        r_v2 = admin.post("/api/admin/view-as", json={"role": "patient"})
        assert r_v2.status_code == 200
        assert r_v2.json()["view_as"] == "patient"

        r_me2 = admin.get("/api/auth/me")
        u2 = r_me2.json()["user"]
        assert u2["role"] == "patient"
        assert u2["real_role"] == "superadmin"
        assert u2["is_impersonating"] is True
        assert u2["email"] == DEMO_PATIENT_EMAIL
        assert u2["image_quota"]["limit_month"] == 5

        # Como paciente, /api/nutritionist/summary está prohibido (403)
        assert admin.get("/api/nutritionist/summary").status_code == 403

        # Pero el Superadmin real siempre puede salir de la vista previa
        r_exit = admin.post("/api/admin/view-as", json={"role": "superadmin"})
        assert r_exit.status_code == 200
        assert r_exit.json()["view_as"] is None

        r_me3 = admin.get("/api/auth/me")
        u3 = r_me3.json()["user"]
        assert u3["role"] == "superadmin"
        assert u3["is_impersonating"] is False

        # 6. Seguridad: usuario no-superadmin no puede activar view-as ni falsificar la cookie
        other = _client_for(non_admin_email, "Usuario Común")
        assert other.post("/api/admin/view-as", json={"role": "nutritionist"}).status_code == 403
        other.cookies.set(VIEW_AS_COOKIE_NAME, "nutritionist")
        r_other_me = other.get("/api/auth/me")
        assert r_other_me.status_code == 200
        assert r_other_me.json()["user"]["role"] == "pending"
        assert r_other_me.json()["user"]["is_impersonating"] is False
    finally:
        with Session(engine) as session:
            for em in (temp_patient_email, non_admin_email):
                acc = session.exec(select(AuthorizedAccount).where(AuthorizedAccount.email == em)).first()
                if acc:
                    session.delete(acc)
                u = session.exec(select(User).where(User.email == em)).first()
                if u:
                    session.delete(u)
            session.commit()
