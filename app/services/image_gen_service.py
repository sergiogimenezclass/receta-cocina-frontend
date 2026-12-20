import base64
from contextvars import ContextVar
import os
import re
import unicodedata
import uuid
from typing import Any, Dict, List, Tuple
import httpx
from app.core.config import settings

GENERATED_IMAGES_DIR = os.path.join("data", "generated_images")
_last_generation_meta: ContextVar[Dict[str, Any]] = ContextVar("_last_generation_meta", default={})

# Mapeo de ingredientes cotidianos argentinos al inglés para maximizar fidelidad visual
# en modelos entrenados principalmente en inglés (Stability SD3.5 / Core y Cloudflare FLUX.2).
INGREDIENT_EN_MAP = {
    "pechuga de pollo": "grilled chicken breast slices",
    "pata de pollo": "roasted chicken drumstick",
    "pata muslo": "roasted chicken thigh and drumstick",
    "pollo": "grilled chicken",
    "bife": "seared beef steak",
    "carne vacuna": "seared beef slices",
    "carne picada": "seasoned browned ground beef",
    "carne": "seared beef",
    "milanesa": "golden baked breaded beef cutlet",
    "cerdo": "seared pork loin",
    "bondiola": "roasted pork slices",
    "merluza": "pan-seared white fish fillet",
    "pescado": "pan-seared fish fillet",
    "salmon": "pan-seared salmon fillet",
    "atun": "flaked tuna",
    "huevo": "sliced boiled or pan-cooked egg",
    "huevos": "sliced eggs",
    "tofu": "golden pan-seared tofu cubes",
    "paleta": "sliced cooked ham",
    "jamon": "sliced cooked ham",
    "queso": "cubed fresh cheese",
    "ricota": "creamy ricotta cheese",
    "papa": "golden roasted potato cubes",
    "papas": "golden roasted potato cubes",
    "batata": "roasted sweet potato cubes",
    "batatas": "roasted sweet potato cubes",
    "arroz": "fluffy steamed white rice",
    "arroz integral": "steamed brown rice",
    "fideos": "cooked pasta",
    "pasta": "cooked pasta",
    "quinoa": "fluffy cooked quinoa",
    "polenta": "creamy warm polenta",
    "avena": "savory cooked oats",
    "lentejas": "cooked brown lentils",
    "garbanzos": "roasted chickpeas",
    "porotos": "cooked beans",
    "pan": "toasted rustic bread slice",
    "brocoli": "steamed green broccoli florets",
    "morron": "sautéed red bell pepper strips",
    "morrones": "sautéed red and yellow bell pepper strips",
    "pimiento": "sautéed red bell pepper strips",
    "zanahoria": "roasted carrot slices",
    "zanahorias": "roasted carrot slices",
    "cebolla": "lightly caramelized onion slices",
    "tomate": "fresh red tomato wedges",
    "tomates": "fresh red tomato wedges",
    "lechuga": "crisp fresh green lettuce leaves",
    "espinaca": "fresh green spinach leaves",
    "rucula": "fresh arugula leaves",
    "zapallo": "roasted orange pumpkin cubes",
    "calabaza": "roasted orange squash cubes",
    "zapallito": "sautéed green zucchini slices",
    "zucchini": "sautéed green zucchini slices",
    "berenjena": "roasted eggplant slices",
    "chauchas": "steamed green beans",
    "pepino": "fresh sliced cucumber",
    "repollo": "shredded crisp cabbage",
    "choclo": "sweet corn kernels",
    "palta": "fresh sliced avocado",
    "aguacate": "fresh sliced avocado",
    "aceite de oliva": "light drizzle of golden olive oil",
    "frutos secos": "scattered walnuts and almonds",
    "nueces": "scattered walnut halves",
    "almendras": "scattered toasted almonds",
    "mani": "roasted peanuts",
    "semillas": "sprinkled sesame and chia seeds",
    "aceitunas": "green and black olives",
    "manteca": "light butter glaze",
    "crema de leche": "light creamy sauce drizzle",
}

DEFAULT_NEGATIVE_PROMPT = (
    "text, watermark, logo, signature, hands, person, cutlery clutter, "
    "blurry, out of focus, angled perspective, side view, multiple plates, messy background"
)

STABILITY_MODELS_WITHOUT_NEGATIVE = {"sd3.5-flash", "sd3.5-large-turbo"}


def _normalize_key(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped.strip().lower())


def _detect_image_ext(img_bytes: bytes, fallback: str = "png") -> str:
    if img_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if img_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if img_bytes.startswith(b"RIFF") and img_bytes[8:12] == b"WEBP":
        return "webp"
    return fallback


class ImageGenerationService:
    """
    Genera fotos cenitales realistas de platos caseros y las almacena en data/generated_images/.
    Soporta proveedores intercambiables por .env (IMAGE_PROVIDER):
      - stability  (Stability AI v2beta: sd3.5-flash, core, sd3.5-medium, ultra)
      - cloudflare (Cloudflare Workers AI: @cf/black-forest-labs/flux-2-klein-4b, flux-1-schnell)
      - gemini     (Google Gemini Image API: gemini-3.1-flash-image, gemini-2.5-flash-image)
    Con fallback automático si el proveedor primario no tiene credenciales o se queda sin saldo.
    """

    def ensure_dir(self) -> str:
        os.makedirs(GENERATED_IMAGES_DIR, exist_ok=True)
        return GENERATED_IMAGES_DIR

    def translate_ingredient_to_en(self, ingredient: str) -> str:
        clean = (ingredient or "").strip()
        if not clean:
            return ""
        norm = _normalize_key(clean)
        if norm in INGREDIENT_EN_MAP:
            return INGREDIENT_EN_MAP[norm]
        # Coincidencia parcial por frases más largas primero
        for es_key in sorted(INGREDIENT_EN_MAP.keys(), key=len, reverse=True):
            if re.search(rf"\b{re.escape(es_key)}\b", norm):
                return INGREDIENT_EN_MAP[es_key]
        return clean

    def build_plate_prompt(self, plate_name: str, ingredients: List[str], modo: str = "caliente") -> str:
        translated = []
        seen = set()
        for raw in ingredients or []:
            en_item = self.translate_ingredient_to_en(raw)
            if en_item and en_item.lower() not in seen:
                seen.add(en_item.lower())
                translated.append(en_item)

        ing_text = ", ".join(translated) if translated else (plate_name or "balanced home meal")
        temp_desc = "fresh cold salad bowl" if modo == "frio" else "warm freshly cooked home meal"
        return (
            f"Strict 90-degree top-down overhead food photography of a single round white ceramic plate "
            f"centered on a light warm linen tabletop. Dish: {temp_desc} with {ing_text}. "
            f"Natural daylight, appetizing realistic textures, clean minimalist plating, "
            f"each ingredient clearly visible and separated in balanced portions, no text, no watermark, no hands."
        )

    def _is_provider_configured(self, provider: str) -> bool:
        if provider == "stability":
            return len((settings.STABILITY_API_KEY or "").strip()) >= 5
        if provider == "cloudflare":
            return (
                len((settings.CLOUDFLARE_ACCOUNT_ID or "").strip()) >= 5
                and len((settings.CLOUDFLARE_API_TOKEN or "").strip()) >= 5
            )
        if provider == "gemini":
            return len((settings.GEMINI_API_KEY or "").strip()) >= 5
        return False

    def get_provider_chain(self) -> List[str]:
        primary = (settings.IMAGE_PROVIDER or "stability").strip().lower()
        default_order = ["stability", "cloudflare", "gemini"]
        ordered = [primary] + [p for p in default_order if p != primary]
        configured = [p for p in ordered if self._is_provider_configured(p)]
        return configured if configured else [primary]

    async def _call_stability_api(self, prompt: str) -> Tuple[bytes, str]:
        api_key = (settings.STABILITY_API_KEY or "").strip()
        if len(api_key) < 5:
            raise ValueError("STABILITY_API_KEY no configurada en el servidor")

        model = (settings.STABILITY_MODEL or "sd3.5-flash").strip().lower()
        if model == "core":
            url = "https://api.stability.ai/v2beta/stable-image/generate/core"
            fields = {
                "prompt": prompt,
                "aspect_ratio": "1:1",
                "output_format": "jpeg",
                "style_preset": "photographic",
                "negative_prompt": DEFAULT_NEGATIVE_PROMPT,
            }
        elif model == "ultra":
            url = "https://api.stability.ai/v2beta/stable-image/generate/ultra"
            fields = {
                "prompt": prompt,
                "aspect_ratio": "1:1",
                "output_format": "jpeg",
                "negative_prompt": DEFAULT_NEGATIVE_PROMPT,
            }
        else:
            url = "https://api.stability.ai/v2beta/stable-image/generate/sd3"
            fields = {
                "prompt": prompt,
                "model": model,
                "aspect_ratio": "1:1",
                "output_format": "jpeg",
            }
            if model not in STABILITY_MODELS_WITHOUT_NEGATIVE:
                fields["negative_prompt"] = DEFAULT_NEGATIVE_PROMPT

        multipart_fields = [(k, (None, str(v))) for k, v in fields.items()]
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "image/*",
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, headers=headers, files=multipart_fields)
            if resp.status_code == 200 and resp.content:
                ext = _detect_image_ext(resp.content, fallback="jpg")
                return resp.content, ext
            raise RuntimeError(f"Stability ({model}) HTTP {resp.status_code}: {resp.text[:220]}")

    async def _call_cloudflare_api(self, prompt: str) -> Tuple[bytes, str]:
        account_id = (settings.CLOUDFLARE_ACCOUNT_ID or "").strip()
        api_token = (settings.CLOUDFLARE_API_TOKEN or "").strip()
        if len(account_id) < 5 or len(api_token) < 5:
            raise ValueError("CLOUDFLARE_ACCOUNT_ID o CLOUDFLARE_API_TOKEN no configurados en el servidor")

        model = (settings.CLOUDFLARE_IMAGE_MODEL or "@cf/black-forest-labs/flux-2-klein-4b").strip()
        size = int(settings.CLOUDFLARE_IMAGE_SIZE or 1024)
        url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        headers = {"Authorization": f"Bearer {api_token}"}

        async with httpx.AsyncClient(timeout=60.0) as client:
            if "flux-2" in model.lower():
                multipart_fields = [
                    ("prompt", (None, prompt)),
                    ("width", (None, str(size))),
                    ("height", (None, str(size))),
                ]
                resp = await client.post(url, headers=headers, files=multipart_fields)
            else:
                payload = {"prompt": prompt, "steps": 4}
                resp = await client.post(url, headers=headers, json=payload)

            if resp.status_code != 200:
                raise RuntimeError(f"Cloudflare ({model}) HTTP {resp.status_code}: {resp.text[:220]}")

            content_type = (resp.headers.get("content-type") or "").lower()
            if content_type.startswith("image/"):
                ext = _detect_image_ext(resp.content, fallback="png")
                return resp.content, ext

            data = resp.json()
            b64_img = (data.get("result") or {}).get("image")
            if not b64_img:
                raise RuntimeError(f"Cloudflare ({model}) no devolvió imagen en result.image")
            img_bytes = base64.b64decode(b64_img)
            ext = _detect_image_ext(img_bytes, fallback="png")
            return img_bytes, ext

    async def _call_gemini_image_api(self, prompt: str) -> Tuple[bytes, str]:
        api_key = (settings.GEMINI_API_KEY or "").strip()
        if len(api_key) < 5:
            raise ValueError("GEMINI_API_KEY no configurada en el servidor")

        primary_model = (settings.GEMINI_IMAGE_MODEL or "gemini-3.1-flash-image").strip()
        models_to_try = [primary_model]
        if primary_model != "gemini-2.5-flash-image":
            models_to_try.append("gemini-2.5-flash-image")

        last_err = None
        async with httpx.AsyncClient(timeout=60.0) as client:
            for model in models_to_try:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                    payload = {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
                    }
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        for cand in data.get("candidates", []):
                            for part in cand.get("content", {}).get("parts", []):
                                inline = part.get("inlineData") or part.get("inline_data")
                                if inline and inline.get("data"):
                                    mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                                    ext = "jpg" if "jpeg" in mime or "jpg" in mime else "png"
                                    return base64.b64decode(inline["data"]), ext
                    else:
                        last_err = f"{model} HTTP {resp.status_code}: {resp.text[:180]}"
                except Exception as exc:
                    last_err = f"{model}: {exc}"

        raise RuntimeError(last_err or "No se pudo generar la imagen con Gemini")

    async def _call_provider(self, provider: str, prompt: str) -> Tuple[bytes, str]:
        if provider == "stability":
            return await self._call_stability_api(prompt)
        if provider == "cloudflare":
            return await self._call_cloudflare_api(prompt)
        if provider == "gemini":
            return await self._call_gemini_image_api(prompt)
        raise ValueError(f"Proveedor de imágenes no soportado: {provider}")

    def reset_generation_meta(self) -> None:
        _last_generation_meta.set({})

    def get_last_generation_meta(self) -> Dict[str, Any]:
        return dict(_last_generation_meta.get() or {})

    async def generate_plate_image(self, plate_name: str, ingredients: List[str], modo: str = "caliente") -> Tuple[str, str]:
        prompt = self.build_plate_prompt(plate_name, ingredients, modo)
        providers = self.get_provider_chain()
        errors = []

        img_bytes = None
        ext = "jpg"
        provider_used = None
        for provider in providers:
            try:
                img_bytes, ext = await self._call_provider(provider, prompt)
                provider_used = provider
                break
            except Exception as exc:
                errors.append(f"{provider}: {exc}")

        _last_generation_meta.set({
            "providers_tried": providers,
            "provider_used": provider_used,
            "fallback_errors": list(errors),
        })

        if not img_bytes:
            raise RuntimeError(" | ".join(errors) or "No se pudo generar la imagen con ningún proveedor configurado")

        self.ensure_dir()
        filename = f"gen_{uuid.uuid4().hex[:12]}.{ext}"
        file_path = os.path.join(GENERATED_IMAGES_DIR, filename)
        with open(file_path, "wb") as f:
            f.write(img_bytes)

        return f"/generated-images/{filename}", prompt


image_gen_service = ImageGenerationService()
