from datetime import datetime
import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import init_db

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()

@pytest.fixture
def client():
    return TestClient(app)

def test_root_serves_landing_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "data-install-pwa" in res.text
    assert "window.location.replace('/app')" in res.text
    assert 'href="/app"' in res.text
    assert f'<span data-current-year>{datetime.now().year}</span>' in res.text

def test_app_route_serves_pwa_shell(client):
    for route in ("/app", "/app/"):
        res = client.get(route)
        assert res.status_code == 200
        assert '<base href="/">' in res.text
        assert 'id="assembler"' in res.text
        assert 'id="auth-container"' in res.text
        assert f'<span data-current-year>{datetime.now().year}</span>' in res.text

def test_manifest_targets_app_only(client):
    res = client.get("/manifest.webmanifest")
    assert res.status_code == 200
    manifest = json.loads(res.text)
    assert manifest["start_url"] == "/app"
    assert manifest["id"] == "/app"
    assert manifest["scope"] == "/"
    assert manifest["display"] == "standalone"

def test_service_worker_excludes_landing_from_precache(client):
    res = client.get("/sw.js")
    assert res.status_code == 200
    sw_text = res.text
    assert "'/app'" in sw_text
    assert "LANDING_EXCLUDED_PATHS" in sw_text
    assert "'/css/landing.css'" in sw_text
    assert "'/js/landing.js'" in sw_text
