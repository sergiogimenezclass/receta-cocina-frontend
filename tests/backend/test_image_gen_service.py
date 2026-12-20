import base64
import os
import pytest
import httpx

from app.core.config import settings
from app.services.image_gen_service import GENERATED_IMAGES_DIR, ImageGenerationService


FAKE_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIFfakejpeg"
FAKE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfakepng"


class _DummyResponse:
    def __init__(self, status_code: int, content: bytes = b"", json_data=None, headers=None, text: str = ""):
        self.status_code = status_code
        self.content = content
        self._json = json_data
        self.headers = headers or {}
        self.text = text

    def json(self):
        return self._json


def test_build_plate_prompt_translates_argentine_ingredients():
    svc = ImageGenerationService()
    prompt = svc.build_plate_prompt(
        "Pollo con batata",
        ["Pechuga de Pollo", "Batata", "Brócoli", "Morrón", "Palta"],
        modo="caliente",
    )
    assert "grilled chicken breast slices" in prompt
    assert "roasted sweet potato cubes" in prompt
    assert "steamed green broccoli florets" in prompt
    assert "red bell pepper" in prompt
    assert "fresh sliced avocado" in prompt
    assert "Strict 90-degree top-down overhead food photography" in prompt


@pytest.mark.asyncio
async def test_stability_sd35_flash_request_and_no_negative_prompt(monkeypatch):
    svc = ImageGenerationService()
    captured = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, files=None, json=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["fields"] = {k: v[1] for k, v in (files or [])}
            return _DummyResponse(200, content=FAKE_JPEG, headers={"content-type": "image/jpeg"})

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "IMAGE_PROVIDER", "stability")
    monkeypatch.setattr(settings, "STABILITY_API_KEY", "sk-test-stability-key")
    monkeypatch.setattr(settings, "STABILITY_MODEL", "sd3.5-flash")
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "")
    monkeypatch.setattr(settings, "CLOUDFLARE_API_TOKEN", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    img_bytes, ext = await svc._call_stability_api("test plate prompt")
    assert img_bytes == FAKE_JPEG
    assert ext == "jpg"
    assert captured["url"] == "https://api.stability.ai/v2beta/stable-image/generate/sd3"
    assert captured["headers"]["Accept"] == "image/*"
    assert captured["fields"]["model"] == "sd3.5-flash"
    assert "negative_prompt" not in captured["fields"]


@pytest.mark.asyncio
async def test_stability_core_includes_style_preset_and_negative_prompt(monkeypatch):
    svc = ImageGenerationService()
    captured = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, files=None, json=None):
            captured["url"] = url
            captured["fields"] = {k: v[1] for k, v in (files or [])}
            return _DummyResponse(200, content=FAKE_JPEG)

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "STABILITY_API_KEY", "sk-test-stability-key")
    monkeypatch.setattr(settings, "STABILITY_MODEL", "core")

    img_bytes, ext = await svc._call_stability_api("test core prompt")
    assert img_bytes == FAKE_JPEG
    assert ext == "jpg"
    assert captured["url"] == "https://api.stability.ai/v2beta/stable-image/generate/core"
    assert captured["fields"]["style_preset"] == "photographic"
    assert "negative_prompt" in captured["fields"]


@pytest.mark.asyncio
async def test_cloudflare_flux2_klein_4b_and_fallback_when_stability_out_of_credits(monkeypatch):
    svc = ImageGenerationService()
    calls = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, files=None, json=None):
            calls.append((url, {k: v[1] for k, v in (files or [])}))
            if "api.stability.ai" in url:
                return _DummyResponse(402, text="Insufficient credits")
            return _DummyResponse(
                200,
                json_data={"success": True, "result": {"image": base64.b64encode(FAKE_PNG).decode("ascii")}},
                headers={"content-type": "application/json"},
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "IMAGE_PROVIDER", "stability")
    monkeypatch.setattr(settings, "STABILITY_API_KEY", "sk-test-stability-key")
    monkeypatch.setattr(settings, "STABILITY_MODEL", "sd3.5-flash")
    monkeypatch.setattr(settings, "CLOUDFLARE_ACCOUNT_ID", "cf-account-12345")
    monkeypatch.setattr(settings, "CLOUDFLARE_API_TOKEN", "cf-token-12345")
    monkeypatch.setattr(settings, "CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-4b")
    monkeypatch.setattr(settings, "CLOUDFLARE_IMAGE_SIZE", 1024)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    image_url, prompt = await svc.generate_plate_image("Pollo con papa", ["Pollo", "Papa", "Brócoli"], "caliente")
    assert image_url.startswith("/generated-images/gen_")
    assert image_url.endswith(".png")
    assert "grilled chicken" in prompt
    assert len(calls) == 2
    assert "api.stability.ai" in calls[0][0]
    assert "api.cloudflare.com/client/v4/accounts/cf-account-12345/ai/run/@cf/black-forest-labs/flux-2-klein-4b" in calls[1][0]
    assert calls[1][1]["width"] == "1024"
    assert calls[1][1]["height"] == "1024"

    # Limpieza del archivo temporal generado
    saved_path = os.path.join(GENERATED_IMAGES_DIR, os.path.basename(image_url))
    assert os.path.isfile(saved_path)
    os.remove(saved_path)
