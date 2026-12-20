import base64
import os
import uuid
import httpx
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.db.models import ImageGenerationLog, SystemAlert, User
from app.db.session import engine, init_db
from app.main import app
from app.services.auth_service import auth_service
from app.services.image_gen_service import GENERATED_IMAGES_DIR


FAKE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfakepng"


class _DummyResp:
    def __init__(self, status_code: int, content: bytes = b"", json_data=None, headers=None, text: str = ""):
        self.status_code = status_code
        self.content = content
        self._json = json_data
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._json


def _client_for(email: str, nombre: str = "Admin") -> TestClient:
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
                created_at="2026-12-20T00:00:00+00:00",
                last_login_at="2026-12-20T00:00:00+00:00",
            )
            session.add(user)
            session.commit()
            session.refresh(user)
        token = auth_service.create_session_token(user)
    c = TestClient(app)
    c.cookies.set(settings.SESSION_COOKIE_NAME, token)
    return c


def test_image_failure_and_fallback_create_admin_alerts_and_notify(monkeypatch):
    init_db()
    tag = uuid.uuid4().hex[:6]
    created_alert_ids = []
    created_log_ids = []
    created_files = []
    external_calls = []

    monkeypatch.setattr(settings, "IMAGE_PROVIDER", "stability")
    monkeypatch.setattr(settings, "STABILITY_API_KEY", "sk-test-stability")
    monkeypatch.setattr(settings, "STABILITY_MODEL", "sd3.5-flash")
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "cf-account-test")
    monkeypatch.setattr(settings, "CLOUDFLARE_API_TOKEN", "cf-token-test")
    monkeypatch.setattr(settings, "CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-4b")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "ALERT_TELEGRAM_BOT_TOKEN", "tg-bot-token")
    monkeypatch.setattr(settings, "ALERT_TELEGRAM_CHAT_ID", "123456789")
    monkeypatch.setattr(settings, "ALERT_WEBHOOK_URL", "https://ntfy.sh/test-antirrecetario-alerts")

    mode = {"fail_all": True}

    class FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, files=None, json=None, content=None):
            if "api.telegram.org" in url or "ntfy.sh" in url:
                external_calls.append({"url": url, "json": json, "content": content})
                return _DummyResp(200, json_data={"ok": True})
            if "api.stability.ai" in url:
                return _DummyResp(402, text="Insufficient credits")
            if "api.cloudflare.com" in url:
                if mode["fail_all"]:
                    return _DummyResp(500, text="Cloudflare temporary error")
                return _DummyResp(
                    200,
                    json_data={"success": True, "result": {"image": base64.b64encode(FAKE_PNG).decode("ascii")}},
                    headers={"content-type": "application/json"},
                )
            return _DummyResp(404, text="unexpected")

    monkeypatch.setattr(httpx, "AsyncClient", FakeHttpClient)

    admin = _client_for("gimenezsergio123@gmail.com", "Admin")

    try:
        # 1. Fallo total de proveedores -> HTTP 502 + alerta 'error' + notificación externa
        plate_fail = f"Plato Fallo {tag}"
        r_fail = admin.post("/api/images/generate", json={
            "plate_name": plate_fail,
            "ingredients": ["Pollo", "Papa"],
            "modo": "caliente",
        })
        assert r_fail.status_code == 502

        r_alerts = admin.get("/api/admin/alerts?status=open")
        assert r_alerts.status_code == 200
        payload = r_alerts.json()
        assert payload["external_channel_configured"] is True
        err_alert = next(a for a in payload["alerts"] if a["plate_name"] == plate_fail)
        created_alert_ids.append(err_alert["id"])
        assert err_alert["severity"] == "error"
        assert err_alert["category"] == "image_generation_failed"
        assert err_alert["notified_externally"] is True
        assert "Insufficient credits" in err_alert["message"]
        assert any("api.telegram.org" in c["url"] for c in external_calls)
        assert any("ntfy.sh" in c["url"] for c in external_calls)

        # 2. Fallback exitoso (Stability 402 -> Cloudflare 200) -> HTTP 200 + alerta 'warning'
        mode["fail_all"] = False
        plate_fb = f"Plato Fallback {tag}"
        r_ok = admin.post("/api/images/generate", json={
            "plate_name": plate_fb,
            "ingredients": ["Pollo", "Brócoli"],
            "modo": "caliente",
        })
        assert r_ok.status_code == 200
        gen_data = r_ok.json()
        created_log_ids.append(gen_data["log_id"])
        created_files.append(os.path.join(GENERATED_IMAGES_DIR, os.path.basename(gen_data["image_url"])))

        r_alerts2 = admin.get("/api/admin/alerts?status=open")
        fb_alert = next(a for a in r_alerts2.json()["alerts"] if a["plate_name"] == plate_fb)
        created_alert_ids.append(fb_alert["id"])
        assert fb_alert["severity"] == "warning"
        assert fb_alert["category"] == "image_provider_fallback"
        assert "cloudflare" in fb_alert["title"].lower()

        # 3. Resolver alerta individual
        r_res = admin.post(f"/api/admin/alerts/{err_alert['id']}/resolve")
        assert r_res.status_code == 200
        assert r_res.json()["resolved"] is True

        # 4. Probar alerta de test manual
        r_test = admin.post("/api/admin/alerts/test")
        assert r_test.status_code == 200
        created_alert_ids.append(r_test.json()["id"])
        assert r_test.json()["notified_externally"] is True

        # 5. Usuario no-admin no puede ver alertas
        other = _client_for(f"no_admin_{tag}@example.com", "Otro")
        assert other.get("/api/admin/alerts").status_code == 403
    finally:
        with Session(engine) as session:
            for aid in created_alert_ids:
                a = session.get(SystemAlert, aid)
                if a:
                    session.delete(a)
            for lid in created_log_ids:
                lg = session.get(ImageGenerationLog, lid)
                if lg:
                    session.delete(lg)
            u = session.exec(select(User).where(User.email == f"no_admin_{tag}@example.com")).first()
            if u:
                session.delete(u)
            session.commit()
        for fpath in created_files:
            if os.path.isfile(fpath):
                os.remove(fpath)
