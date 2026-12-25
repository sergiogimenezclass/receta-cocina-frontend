import hashlib
import json
import logging
import re
import time
from typing import Dict, Any, List, Optional, Tuple
import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 600  # 10 minutos
_CACHE_MAX_ENTRIES = 200

_CATEGORY_ORDER = (
    ("Proteina", "P"),
    ("Vegetal", "V"),
    ("Carbohidrato", "C"),
    ("Grasa", "G"),
)

_ASSEMBLE_SYSTEM_RULES = """Sos el motor de "Antirrecetario" (cocina rápida argentina).
Reglas:
1. Erratas/jerga: interpretá tipeo móvil ("panta"->Palta, "pechu"->Pechuga, "verduras varias"->Wok Mixto, "fideos"->Pasta).
2. Exclusiones: descartá ingredientes negados ("sin X", "no voy a usar X").
3. Arrays: devolvé TODOS los IDs coincidentes de la biblioteca en proteina_ids, vegetal_ids, carbo_ids, grasa_ids. Si un ingrediente no es exacto, elegí el más cercano e integralo en los pasos. Si falta una categoría, dejá [] (no inventes).
4. sugerencia_opcional: consejo breve SOLO si falta alguna categoría; si no, null.
5. pasos: exactamente 3 pasos breves en voseo argentino (cortá, salteá, serví). Cero tecnicismos (no "filetear" verduras/palta, no "en cuñas", no "en pluma").
6. modo: "caliente" o "frio". titulo: simple y directo.
JSON estricto:
{"proteina_ids":[],"vegetal_ids":[],"carbo_ids":[],"grasa_ids":[],"modo":"caliente","titulo":"","pasos":["","",""],"sugerencia_opcional":null}"""

_REFINE_SYSTEM_RULES = """Sos el asistente de cocina rápida de "Antirrecetario".
Generá exactamente 3 pasos breves y directos (1-2 oraciones c/u) en voseo argentino (cortá, salteá, dorá, serví), sin tecnicismos (no "filetear" verduras/palta, no "en cuñas", no "en pluma").
JSON estricto:
{"titulo":"Nombre simple del plato","pasos":["Paso 1","Paso 2","Paso 3"]}"""


class DeepSeekBackendService:
    """
    Servicio de backend para interactuar con DeepSeek API (OpenAI compatible) vía HTTPX asíncrono.
    Optimizado para bajo consumo de tokens:
      - Biblioteca compacta y ordenada determinísticamente en el mensaje system (maximiza Context Caching).
      - Límites explícitos de max_tokens de salida.
      - Caché en memoria TTL para evitar recomputar consultas repetidas.
      - Registro de uso real de tokens (prompt_tokens, cache_hit, completion_tokens).
    """

    BASE_URL = "https://api.deepseek.com/chat/completions"

    def __init__(self):
        self._cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self.last_usage: Dict[str, Any] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def _cache_get(self, key: str) -> Optional[Dict[str, Any]]:
        entry = self._cache.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._cache.pop(key, None)
            return None
        return json.loads(json.dumps(value))

    def _cache_set(self, key: str, value: Dict[str, Any]) -> None:
        now = time.monotonic()
        if len(self._cache) >= _CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in self._cache.items() if exp <= now]
            for k in expired:
                self._cache.pop(k, None)
            if len(self._cache) >= _CACHE_MAX_ENTRIES:
                oldest_key = next(iter(self._cache))
                self._cache.pop(oldest_key, None)
        self._cache[key] = (now + _CACHE_TTL_SECONDS, json.loads(json.dumps(value)))

    def _format_components_compact(self, components_summary: List[Dict[str, Any]]) -> str:
        grouped: Dict[str, List[Tuple[str, str]]] = {cat: [] for cat, _ in _CATEGORY_ORDER}
        extras: List[Tuple[str, str]] = []

        for c in components_summary or []:
            cid = str(c.get("id", "")).strip()
            name = str(c.get("nombre", "")).strip()
            cat = str(c.get("categoria", "")).strip()
            if not cid or not name:
                continue
            if cat in grouped:
                grouped[cat].append((cid, name))
            else:
                extras.append((cid, name))

        lines = []
        for cat, short in _CATEGORY_ORDER:
            items = sorted(grouped[cat], key=lambda item: item[0])
            if items:
                joined = "|".join(f"{cid}={name}" for cid, name in items)
                lines.append(f"{short}:{joined}")

        if extras:
            items = sorted(extras, key=lambda item: item[0])
            joined = "|".join(f"{cid}={name}" for cid, name in items)
            lines.append(f"O:{joined}")

        return "\n".join(lines)

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        if not text:
            raise ValueError("Respuesta vacía de DeepSeek")

        clean = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE)
        clean = clean.replace("```", "").strip()

        try:
            return json.loads(clean)
        except Exception:
            match = re.search(r"\{[\s\S]*\}", clean)
            if match:
                return json.loads(match.group(0))
            raise ValueError(f"No se pudo parsear el JSON de DeepSeek: {text[:200]}")

    async def _call_deepseek_api(
        self,
        prompt_text: str,
        system_instruction: str = "",
        max_tokens: int = 320,
    ) -> Dict[str, Any]:
        api_key = settings.DEEPSEEK_API_KEY
        if not api_key or len(api_key.strip()) < 5:
            raise ValueError("DEEPSEEK_API_KEY_MISSING")

        trimmed_key = api_key.strip()
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt_text})

        payload = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {trimmed_key}",
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(self.BASE_URL, json=payload, headers=headers)

            if resp.status_code == 200:
                data = resp.json()
                usage = data.get("usage") or {}
                self.last_usage = usage
                if usage:
                    logger.info(
                        "DeepSeek usage: prompt=%s (cache_hit=%s, cache_miss=%s) completion=%s total=%s",
                        usage.get("prompt_tokens"),
                        usage.get("prompt_cache_hit_tokens", 0),
                        usage.get("prompt_cache_miss_tokens", 0),
                        usage.get("completion_tokens"),
                        usage.get("total_tokens"),
                    )
                choices = data.get("choices", [])
                if not choices:
                    raise RuntimeError("DeepSeek no devolvió choices")
                content = choices[0].get("message", {}).get("content", "")
                return self._parse_json_response(content)
            else:
                error_detail = resp.text[:200]
                raise RuntimeError(f"DeepSeek API HTTP {resp.status_code}: {error_detail}")

    async def assemble_from_text(
        self,
        query_text: str,
        components_summary: List[Dict[str, Any]],
        current_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        compact_catalog = self._format_components_compact(components_summary)
        # Biblioteca estática al final del system prompt para maximizar DeepSeek Context Caching
        system_instruction = f"{_ASSEMBLE_SYSTEM_RULES}\n\nBIBLIOTECA (id=nombre):\n{compact_catalog}"

        clean_query = re.sub(r"\s+", " ", (query_text or "").strip())
        context_parts = []
        if current_context:
            for label, key in (
                ("P", "proteina"),
                ("V", "vegetal"),
                ("C", "carbohidrato"),
                ("G", "grasa"),
            ):
                val = (current_context.get(key) or "").strip()
                if val and val.lower() != "sin selección":
                    context_parts.append(f"{label}:{val}")
            if context_parts:
                mode_ctx = current_context.get("modo", "caliente")
                context_parts.append(f"Modo:{mode_ctx}")

        if context_parts:
            prompt_text = f"Actual({'; '.join(context_parts)}). Si pide cambio, conservá el resto.\nPedido: {clean_query}"
        else:
            prompt_text = f"Pedido: {clean_query}"

        cache_raw = f"assemble|{clean_query.lower()}|{context_parts}|{hashlib.md5(compact_catalog.encode('utf-8')).hexdigest()}"
        cached = self._cache_get(cache_raw)
        if cached is not None:
            logger.info("DeepSeek assemble cache HIT (0 tokens)")
            return cached

        result = await self._call_deepseek_api(prompt_text, system_instruction, max_tokens=320)
        self._cache_set(cache_raw, result)
        return result

    async def refine_steps(
        self,
        components_summary: List[Dict[str, Any]],
        mode: str = "caliente",
    ) -> Dict[str, Any]:
        names = ", ".join(
            sorted(
                f"{c.get('categoria', '')}:{c.get('nombre', '')}"
                for c in (components_summary or [])
                if c.get("nombre")
            )
        )
        norm_mode = (mode or "caliente").strip().lower()
        cache_raw = f"refine|{norm_mode}|{names.lower()}"
        cached = self._cache_get(cache_raw)
        if cached is not None:
            logger.info("DeepSeek refine cache HIT (0 tokens)")
            return cached

        prompt_text = f"Modo: {norm_mode.upper()}. Ingredientes: {names}."
        result = await self._call_deepseek_api(prompt_text, _REFINE_SYSTEM_RULES, max_tokens=220)
        self._cache_set(cache_raw, result)
        return result


deepseek_backend_service = DeepSeekBackendService()
