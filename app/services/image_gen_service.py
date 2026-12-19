import base64
import os
import uuid
from typing import List, Tuple
import httpx
from app.core.config import settings

GENERATED_IMAGES_DIR = os.path.join("data", "generated_images")

class ImageGenerationService:
    """
    Genera fotos cenitales realistas de platos caseros usando Google Gemini Image API
    y las almacena en data/generated_images/.
    """

    def ensure_dir(self) -> str:
        os.makedirs(GENERATED_IMAGES_DIR, exist_ok=True)
        return GENERATED_IMAGES_DIR

    def build_plate_prompt(self, plate_name: str, ingredients: List[str], modo: str = "caliente") -> str:
        ing_text = ", ".join([i.strip() for i in ingredients if i and i.strip()]) or plate_name
        temp_desc = "fresh cold bowl or salad" if modo == "frio" else "warm freshly cooked home meal"
        return (
            f"Strict 90-degree top-down overhead food photography of a single round white ceramic plate "
            f"centered on a light warm linen tabletop. Dish: {plate_name} ({temp_desc}). "
            f"Visible homemade Argentine ingredients: {ing_text}. "
            f"Natural daylight, appetizing realistic textures, clean minimalist plating, no text, no watermark, no hands."
        )

    async def _call_gemini_image_api(self, prompt: str) -> Tuple[bytes, str]:
        api_key = settings.GEMINI_API_KEY.strip()
        if not api_key or len(api_key) < 5:
            raise ValueError("GEMINI_API_KEY no configurada en el servidor")

        last_err = None
        async with httpx.AsyncClient(timeout=60.0) as client:
            # 1. Intentar Gemini 2.5 Flash Image (generateContent con modalidad IMAGE)
            for model in ("gemini-2.5-flash-image", "gemini-2.0-flash-exp-image-generation"):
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

            # 2. Fallback a Imagen 3 predict
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={api_key}"
                payload = {
                    "instances": [{"prompt": prompt}],
                    "parameters": {"sampleCount": 1, "aspectRatio": "1:1"},
                }
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    preds = data.get("predictions", [])
                    if preds and preds[0].get("bytesBase64Encoded"):
                        return base64.b64decode(preds[0]["bytesBase64Encoded"]), "png"
                else:
                    last_err = f"imagen-3.0 HTTP {resp.status_code}: {resp.text[:180]}"
            except Exception as exc:
                last_err = f"imagen-3.0: {exc}"

        raise RuntimeError(last_err or "No se pudo generar la imagen con Gemini")

    async def generate_plate_image(self, plate_name: str, ingredients: List[str], modo: str = "caliente") -> Tuple[str, str]:
        prompt = self.build_plate_prompt(plate_name, ingredients, modo)
        img_bytes, ext = await self._call_gemini_image_api(prompt)

        self.ensure_dir()
        filename = f"gen_{uuid.uuid4().hex[:12]}.{ext}"
        file_path = os.path.join(GENERATED_IMAGES_DIR, filename)
        with open(file_path, "wb") as f:
            f.write(img_bytes)

        return f"/generated-images/{filename}", prompt

image_gen_service = ImageGenerationService()
