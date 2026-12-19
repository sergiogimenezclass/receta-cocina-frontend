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
from app.services.image_gen_service import image_gen_service

router = APIRouter(prefix="/images", tags=["Generación de Imágenes IA"])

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
    Genera una foto nueva con IA para un plato y descuenta 1 unidad del cupo mensual
    del paciente y de la bolsa mensual de su nutricionista.
    """
    access = access_service.resolve_user_access(session, current_user)
    quota = access["image_quota"]

    if not quota["can_generate"]:
        if access["role"] == "patient" and quota["pool_limit_month"] is not None and quota["pool_used_month"] >= quota["pool_limit_month"]:
            detail = "El consultorio de tu nutricionista alcanzó el límite mensual de imágenes."
        else:
            detail = "Alcanzaste tu límite mensual de imágenes generadas con IA."
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)

    try:
        image_url = await image_gen_service.generate_plate_image(
            plate_name=req.plate_name,
            ingredients=req.ingredients,
            modo=req.modo,
        )
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo generar la imagen con IA: {err}"
        )

    mk = current_month_key()
    log_entry = ImageGenerationLog(
        id=f"img_{uuid.uuid4().hex[:12]}",
        user_id=current_user.id,
        user_email=normalize_email(current_user.email),
        nutritionist_email=access["nutritionist_email"],
        month_key=mk,
        plate_name=req.plate_name.strip(),
        image_url=image_url,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    session.add(log_entry)
    session.commit()

    updated_access = access_service.resolve_user_access(session, current_user)
    return ImageGenerateResponse(
        ok=True,
        image_url=image_url,
        quota=ImageQuotaRead(**updated_access["image_quota"]),
    )
