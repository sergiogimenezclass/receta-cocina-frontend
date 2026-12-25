import json
import httpx
import pytest
from app.core.config import settings
from app.services.deepseek_service import DeepSeekBackendService, deepseek_backend_service


def test_deepseek_parse_json():
    raw_markdown = """```json
    {
      "proteina_ids": ["comp_prot_14"],
      "vegetal_ids": ["comp_veg_2"],
      "carbo_ids": ["comp_carb_3"],
      "grasa_ids": ["comp_fat_6"],
      "modo": "caliente",
      "titulo": "Milanesa Napolitana con Puré",
      "pasos": ["Hacer puré", "Cocinar mila", "Servir con queso y tomate"],
      "sugerencia_opcional": null
    }
    ```"""
    res = deepseek_backend_service._parse_json_response(raw_markdown)
    assert res["titulo"] == "Milanesa Napolitana con Puré"
    assert res["proteina_ids"] == ["comp_prot_14"]
    assert res["modo"] == "caliente"


def test_compact_catalog_format_is_significantly_smaller_and_deterministic():
    svc = DeepSeekBackendService()
    sample = [
        {"id": "comp_veg_2", "nombre": "Tomate en Rodajas", "categoria": "Vegetal"},
        {"id": "comp_prot_1", "nombre": "Pechuga de Pollo", "categoria": "Proteina"},
        {"id": "comp_carb_3", "nombre": "Papa al Horno", "categoria": "Carbohidrato"},
        {"id": "comp_fat_2", "nombre": "Palta", "categoria": "Grasa"},
        {"id": "comp_veg_1", "nombre": "Lechuga", "categoria": "Vegetal"},
    ]
    compact_a = svc._format_components_compact(sample)
    compact_b = svc._format_components_compact(list(reversed(sample)))
    assert compact_a == compact_b
    assert len(compact_a) < len(json.dumps(sample, ensure_ascii=False)) * 0.55
    assert "P:comp_prot_1=Pechuga de Pollo" in compact_a
    assert "V:comp_veg_1=Lechuga|comp_veg_2=Tomate en Rodajas" in compact_a


@pytest.mark.asyncio
async def test_assemble_uses_cacheable_system_prefix_max_tokens_and_memory_cache(monkeypatch):
    svc = DeepSeekBackendService()
    calls = []

    class _DummyResp:
        status_code = 200
        text = ""

        def json(self):
            return {
                "usage": {
                    "prompt_tokens": 710,
                    "prompt_cache_hit_tokens": 640,
                    "prompt_cache_miss_tokens": 70,
                    "completion_tokens": 95,
                    "total_tokens": 805,
                },
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "proteina_ids": ["comp_prot_1"],
                                    "vegetal_ids": ["comp_veg_5"],
                                    "carbo_ids": ["comp_carb_4"],
                                    "grasa_ids": ["comp_fat_2"],
                                    "modo": "caliente",
                                    "titulo": "Pollo con batata y brócoli",
                                    "pasos": ["Dorá el pollo.", "Salteá brócoli y batata.", "Serví con palta."],
                                    "sugerencia_opcional": None,
                                }
                            )
                        }
                    }
                ],
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            calls.append(json)
            return _DummyResp()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "sk-test-deepseek")

    comps = [
        {"id": "comp_prot_1", "nombre": "Pechuga de Pollo", "categoria": "Proteina"},
        {"id": "comp_veg_5", "nombre": "Brócoli", "categoria": "Vegetal"},
        {"id": "comp_carb_4", "nombre": "Batata", "categoria": "Carbohidrato"},
        {"id": "comp_fat_2", "nombre": "Palta", "categoria": "Grasa"},
    ]

    res1 = await svc.assemble_from_text("Tengo pollo, batata, brócoli y palta", comps)
    res2 = await svc.assemble_from_text("  Tengo   pollo, batata, brócoli y palta ", comps)

    assert res1["titulo"] == "Pollo con batata y brócoli"
    assert res2 == res1
    assert len(calls) == 1, "La segunda consulta idéntica debe salir del caché sin llamar a DeepSeek"

    sent = calls[0]
    assert sent["max_tokens"] == 320
    assert sent["messages"][0]["role"] == "system"
    assert "BIBLIOTECA" in sent["messages"][0]["content"]
    assert "comp_prot_1=Pechuga de Pollo" in sent["messages"][0]["content"]
    assert sent["messages"][1]["role"] == "user"
    assert len(sent["messages"][1]["content"]) < 80
    assert svc.last_usage["prompt_cache_hit_tokens"] == 640
