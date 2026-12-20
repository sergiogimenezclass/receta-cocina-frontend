import json
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session
from app.api.deps import require_current_user
from app.db.models import ImageGenerationLog, User
from app.db.session import get_session
from app.schemas.auth import ImageQuotaRead
from app.schemas.images import ImageGenerateRequest, ImageGenerateResponse
from app.services.access_service import access_service, current_month_key, normalize_email
from app.services.alert_service import alert_service
from app.services.image_gen_service import image_gen_service

router = APIRouter(prefix="/images", tags=["Generación de Imágenes IA"])

def _first_id(quads: dict, key: str):
    vals = quads.get(key) or []
    return vals[0] if isinstance(vals, list) and len(vals) > 0 else None

def _second_id(quads: dict, key: str):
    vals = quads.get(key) or []
    return vals[1] if isinstance(vals, list) and len(vals) > 1 else None

@router.get("/quota", response_model=ImageQuotaRead)
def get_my_image_quota(
    current_user: User = Depends(require_current_user),
    session: Session = Depends(get_session)
):
    access = access_service.resolve_user_access(session, current_user)
    return ImageQuotaRead(**access["image_quota"])

@router.post("/generate", response_model=ImageGenerateResponse)
async def generate_plate_image(
    req: ImageGenerateRequest,
    current_user: User = Depends(require_current_user),
    session: Session = Depends(get_session)
):
    """
    Genera una foto nueva con IA para un plato, descuenta 1 unidad del cupo mensual
    y guarda el registro completo (prompt usuario, salida IA, prompt de imagen y cuadrantes)
    en estado 'pending' para revisión previa antes de incorporarlo al catálogo maestro.
    """
    access = access_service.resolve_user_access(session, current_user)
    quota = access["image_quota"]

    if not quota["can_generate"]:
        if access["role"] == "patient" and quota["pool_limit_month"] is not None and quota["pool_used_month"] >= quota["pool_limit_month"]:
            detail = "El consultorio de tu nutricionista alcanzó el límite mensual de imágenes."
        else:
            detail = "Alcanzaste tu límite mensual de imágenes generadas con IA."
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)

    image_gen_service.reset_generation_meta()
    try:
        gen_result = await image_gen_service.generate_plate_image(
            plate_name=req.plate_name,
            ingredients=req.ingredients,
            modo=req.modo,
        )
        if isinstance(gen_result, tuple):
            image_url, image_prompt = gen_result
        else:
            image_url = gen_result
            image_prompt = image_gen_service.build_plate_prompt(req.plate_name, req.ingredients, req.modo)
    except Exception as err:
        meta = image_gen_service.get_last_generation_meta()
        await alert_service.record_and_notify(
            session=session,
            severity="error",
            category="image_generation_failed",
            title="Fallo al generar foto IA",
            message=str(err),
            user_email=normalize_email(current_user.email),
            plate_name=req.plate_name.strip(),
            details={
                "providers_tried": meta.get("providers_tried") or image_gen_service.get_provider_chain(),
                "errors": meta.get("fallback_errors") or [str(err)],
                "ingredients": req.ingredients or [],
                "modo": req.modo,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo generar la imagen con IA: {err}"
        )

    meta = image_gen_service.get_last_generation_meta()
    fallback_errors = meta.get("fallback_errors") or []
    if fallback_errors:
        provider_used = meta.get("provider_used") or "respaldo"
        await alert_service.record_and_notify(
            session=session,
            severity="warning",
            category="image_provider_fallback",
            title=f"Fallback de imagen activado (usó {provider_used})",
            message=" | ".join(fallback_errors),
            user_email=normalize_email(current_user.email),
            plate_name=req.plate_name.strip(),
            details={
                "provider_used": provider_used,
                "providers_tried": meta.get("providers_tried") or [],
                "errors": fallback_errors,
            },
        )

    modo = req.modo.lower() if req.modo and req.modo.lower() in ("caliente", "frio") else "caliente"
    quads = req.quadrants or {}
    ai_payload = {
        "titulo": req.plate_name.strip(),
        "pasos": req.ai_steps or [],
        "ingredients": req.ingredients or [],
        "quadrants": quads,
        "modo": modo,
    }

    mk = current_month_key()
    log_id = f"img_{uuid.uuid4().hex[:12]}"
    log_entry = ImageGenerationLog(
        id=log_id,
        user_id=current_user.id,
        user_email=normalize_email(current_user.email),
        nutritionist_email=access["nutritionist_email"],
        month_key=mk,
        plate_name=req.plate_name.strip(),
        image_url=image_url,
        user_prompt=(req.user_prompt or "").strip(),
        ai_response_json=json.dumps(ai_payload, ensure_ascii=False),
        image_prompt=image_prompt,
        modo=modo,
        proteina_id=_first_id(quads, "Proteina"),
        carbo_id=_first_id(quads, "Carbohidrato"),
        vegetal_id=_first_id(quads, "Vegetal"),
        vegetal_secundario_id=_second_id(quads, "Vegetal"),
        grasa_id=_first_id(quads, "Grasa"),
        review_status="pending",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    session.add(log_entry)
    session.commit()

    updated_access = access_service.resolve_user_access(session, current_user)
    return ImageGenerateResponse(
        ok=True,
        log_id=log_id,
        image_url=image_url,
        review_status="pending",
        quota=ImageQuotaRead(**updated_access["image_quota"]),
    )
