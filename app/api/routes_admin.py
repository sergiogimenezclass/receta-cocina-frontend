import json
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlmodel import Session, select
from app.api.deps import require_superadmin
from app.db.models import AuthorizedAccount, CatalogPlate, ImageGenerationLog, SystemAlert, User
from app.db.session import get_session
from app.schemas.panel import (
    ApprovePhotoRequest,
    BatchApprovePhotosRequest,
    GeneratedPhotoReviewRead,
    NutritionistCreate,
    NutritionistRead,
    NutritionistUpdate,
    SystemAlertRead,
    ViewAsRequest,
)
from app.services.access_service import access_service, current_month_key, normalize_email
from app.services.alert_service import alert_service
from app.services.matcher_service import matcher_service
from app.services.view_as_service import DEMO_EMAILS, VIEW_AS_COOKIE_NAME, view_as_service

router = APIRouter(prefix="/admin", tags=["Panel Superadmin"])

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def _validate_email(raw: str) -> str:
    email = normalize_email(raw)
    if not EMAIL_REGEX.match(email):
        raise HTTPException(status_code=400, detail="Ingresá un correo electrónico válido.")
    return email

def _serialize_nutritionist(session: Session, acc: AuthorizedAccount, mk: str) -> NutritionistRead:
    user_exists = session.exec(select(User.id).where(User.email == acc.email)).first() is not None
    return NutritionistRead(
        id=acc.id,
        email=acc.email,
        nombre=acc.nombre,
        is_active=acc.is_active,
        max_patients=acc.max_patients,
        active_patients=access_service.count_patients(session, acc.email, active_only=True),
        total_patients=access_service.count_patients(session, acc.email, active_only=False),
        max_images_per_month=acc.max_images_per_month,
        images_used_month=access_service.count_images_for_pool(session, acc.email, mk),
        has_logged_in=user_exists,
        created_at=acc.created_at,
    )

@router.get("/nutritionists", response_model=List[NutritionistRead])
def list_nutritionists(
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    mk = current_month_key()
    accounts = session.exec(
        select(AuthorizedAccount)
        .where(AuthorizedAccount.role == "nutritionist")
        .order_by(AuthorizedAccount.created_at.desc())
    ).all()
    return [_serialize_nutritionist(session, acc, mk) for acc in accounts if acc.email not in DEMO_EMAILS]

@router.post("/nutritionists", response_model=NutritionistRead)
def create_nutritionist(
    payload: NutritionistCreate,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    email = _validate_email(payload.email)
    if access_service.is_superadmin_email(email):
        raise HTTPException(status_code=400, detail="Ese correo pertenece al administrador principal.")

    existing = access_service.get_account_by_email(session, email)
    if existing:
        raise HTTPException(status_code=409, detail="Ese correo ya está registrado en la lista de acceso.")

    now_iso = datetime.now(timezone.utc).isoformat()
    acc = AuthorizedAccount(
        id=f"nut_{uuid.uuid4().hex[:10]}",
        email=email,
        nombre=(payload.nombre or "").strip() or email.split("@")[0],
        role="nutritionist",
        is_active=True,
        owner_nutritionist_email=None,
        max_patients=payload.max_patients,
        max_images_per_month=payload.max_images_per_month,
        created_at=now_iso,
        updated_at=now_iso,
    )
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _serialize_nutritionist(session, acc, current_month_key())

@router.patch("/nutritionists/{account_id}", response_model=NutritionistRead)
def update_nutritionist(
    account_id: str,
    payload: NutritionistUpdate,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    acc = session.get(AuthorizedAccount, account_id)
    if not acc or acc.role != "nutritionist":
        raise HTTPException(status_code=404, detail="Nutricionista no encontrado.")

    if payload.nombre is not None:
        acc.nombre = payload.nombre.strip() or acc.email.split("@")[0]
    if payload.max_patients is not None:
        acc.max_patients = payload.max_patients
    if payload.max_images_per_month is not None:
        acc.max_images_per_month = payload.max_images_per_month
    if payload.is_active is not None:
        acc.is_active = payload.is_active

    acc.updated_at = datetime.now(timezone.utc).isoformat()
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _serialize_nutritionist(session, acc, current_month_key())

@router.delete("/nutritionists/{account_id}")
def delete_nutritionist(
    account_id: str,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    acc = session.get(AuthorizedAccount, account_id)
    if not acc or acc.role != "nutritionist":
        raise HTTPException(status_code=404, detail="Nutricionista no encontrado.")

    # Eliminar también las autorizaciones de sus pacientes asociados
    patients = session.exec(
        select(AuthorizedAccount).where(
            AuthorizedAccount.role == "patient",
            AuthorizedAccount.owner_nutritionist_email == acc.email,
        )
    ).all()
    for p in patients:
        session.delete(p)

    session.delete(acc)
    session.commit()
    return {"ok": True, "deleted_patients": len(patients)}

# ==========================================================
# COLA DE CURACIÓN DE FOTOS GENERADAS CON IA
# ==========================================================

def _serialize_generated_photo(log: ImageGenerationLog) -> GeneratedPhotoReviewRead:
    ai_resp = {}
    try:
        ai_resp = json.loads(log.ai_response_json or "{}")
    except Exception:
        ai_resp = {}
    return GeneratedPhotoReviewRead(
        id=log.id,
        user_email=log.user_email,
        nutritionist_email=log.nutritionist_email,
        month_key=log.month_key,
        plate_name=log.plate_name,
        image_url=log.image_url,
        user_prompt=log.user_prompt or "",
        ai_response=ai_resp,
        image_prompt=log.image_prompt or "",
        modo=log.modo or "caliente",
        proteina_id=log.proteina_id,
        carbo_id=log.carbo_id,
        vegetal_id=log.vegetal_id,
        vegetal_secundario_id=log.vegetal_secundario_id,
        grasa_id=log.grasa_id,
        review_status=log.review_status or "pending",
        approved_catalog_plate_id=log.approved_catalog_plate_id,
        reviewed_at=log.reviewed_at,
        created_at=log.created_at,
    )

def _next_catalog_plate_id(session: Session) -> str:
    existing_ids = session.exec(select(CatalogPlate.id)).all()
    max_num = 308
    for cid in existing_ids:
        m = re.match(r"^plate_cat_(\d+)$", str(cid or ""))
        if m:
            num = int(m.group(1))
            if num > max_num:
                max_num = num
    return f"plate_cat_{max_num + 1}"

def _approve_single_log(
    session: Session,
    log: ImageGenerationLog,
    overrides: Optional[ApprovePhotoRequest] = None,
) -> CatalogPlate:
    if log.review_status == "approved" and log.approved_catalog_plate_id:
        existing_plate = session.get(CatalogPlate, log.approved_catalog_plate_id)
        if existing_plate:
            return existing_plate

    ai_resp = {}
    try:
        ai_resp = json.loads(log.ai_response_json or "{}")
    except Exception:
        ai_resp = {}

    nombre = (overrides.nombre.strip() if overrides and overrides.nombre else None) or log.plate_name or "Plato Curado IA"
    modo = (overrides.modo.lower() if overrides and overrides.modo else None) or log.modo or "caliente"
    if modo not in ("caliente", "frio"):
        modo = "caliente"

    proteina_id = overrides.proteina_id if overrides and overrides.proteina_id is not None else log.proteina_id
    carbo_id = overrides.carbo_id if overrides and overrides.carbo_id is not None else log.carbo_id
    vegetal_id = overrides.vegetal_id if overrides and overrides.vegetal_id is not None else log.vegetal_id
    vegetal_sec_id = (
        overrides.vegetal_secundario_id
        if overrides and overrides.vegetal_secundario_id is not None
        else log.vegetal_secundario_id
    )
    grasa_id = overrides.grasa_id if overrides and overrides.grasa_id is not None else log.grasa_id

    pasos = ai_resp.get("pasos") or []
    default_desc = " ".join(pasos[:2]) if pasos else (log.user_prompt or nombre)
    descripcion = (overrides.descripcion.strip() if overrides and overrides.descripcion else None) or default_desc

    ingredients = ai_resp.get("ingredients") or []
    tags = [str(t).strip().lower() for t in ingredients if str(t).strip()]

    new_plate_id = _next_catalog_plate_id(session)
    plate = CatalogPlate(
        id=new_plate_id,
        cuadrante="curado_ia",
        nombre=nombre,
        modo=modo,
        proteina_id=proteina_id or None,
        carbo_id=carbo_id or None,
        vegetal_id=vegetal_id or None,
        vegetal_secundario_id=vegetal_sec_id or None,
        grasa_id=grasa_id or None,
        tiempo_min=20,
        descripcion=descripcion,
        prompt_cuadrante=log.image_prompt or "",
        tags=json.dumps(tags, ensure_ascii=False),
        imagen_url=log.image_url,
        lote_id="lote_ia_curado",
        lote_tema="Fotos generadas por usuarios y aprobadas",
    )
    session.add(plate)

    log.plate_name = nombre
    log.modo = modo
    log.proteina_id = plate.proteina_id
    log.carbo_id = plate.carbo_id
    log.vegetal_id = plate.vegetal_id
    log.vegetal_secundario_id = plate.vegetal_secundario_id
    log.grasa_id = plate.grasa_id
    log.review_status = "approved"
    log.approved_catalog_plate_id = new_plate_id
    log.reviewed_at = datetime.now(timezone.utc).isoformat()
    session.add(log)
    return plate

@router.get("/generated-images", response_model=List[GeneratedPhotoReviewRead])
def list_generated_images_for_review(
    status: str = Query("pending", pattern="^(pending|approved|rejected|all)$"),
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    stmt = select(ImageGenerationLog).order_by(ImageGenerationLog.created_at.desc())
    if status != "all":
        stmt = stmt.where(ImageGenerationLog.review_status == status)
    logs = session.exec(stmt).all()
    return [_serialize_generated_photo(lg) for lg in logs]

@router.post("/generated-images/{log_id}/approve", response_model=GeneratedPhotoReviewRead)
def approve_generated_image(
    log_id: str,
    payload: Optional[ApprovePhotoRequest] = None,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    log = session.get(ImageGenerationLog, log_id)
    if not log:
        raise HTTPException(status_code=404, detail="Registro de imagen no encontrado.")

    _approve_single_log(session, log, payload)
    session.commit()
    session.refresh(log)
    matcher_service.reload_cache(session)
    return _serialize_generated_photo(log)

@router.post("/generated-images/approve-batch")
def approve_generated_images_batch(
    payload: BatchApprovePhotosRequest,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    approved_ids = []
    for log_id in payload.ids:
        log = session.get(ImageGenerationLog, log_id)
        if not log or log.review_status == "approved":
            continue
        plate = _approve_single_log(session, log, None)
        approved_ids.append({"log_id": log.id, "catalog_plate_id": plate.id})

    if approved_ids:
        session.commit()
        matcher_service.reload_cache(session)

    return {"ok": True, "approved_count": len(approved_ids), "approved": approved_ids}

@router.post("/generated-images/{log_id}/reject", response_model=GeneratedPhotoReviewRead)
def reject_generated_image(
    log_id: str,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    log = session.get(ImageGenerationLog, log_id)
    if not log:
        raise HTTPException(status_code=404, detail="Registro de imagen no encontrado.")

    log.review_status = "rejected"
    log.reviewed_at = datetime.now(timezone.utc).isoformat()
    session.add(log)
    session.commit()
    session.refresh(log)
    return _serialize_generated_photo(log)

@router.get("/generated-images/export-approved")
def export_approved_catalog_plates(
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    logs = session.exec(
        select(ImageGenerationLog)
        .where(ImageGenerationLog.review_status == "approved")
        .order_by(ImageGenerationLog.reviewed_at.asc())
    ).all()

    exported = []
    for lg in logs:
        if not lg.approved_catalog_plate_id:
            continue
        plate = session.get(CatalogPlate, lg.approved_catalog_plate_id)
        if not plate:
            continue
        tags = []
        try:
            tags = json.loads(plate.tags or "[]")
        except Exception:
            tags = []
        exported.append({
            "id": plate.id,
            "cuadrante": plate.cuadrante,
            "nombre": plate.nombre,
            "modo": plate.modo,
            "proteina_id": plate.proteina_id,
            "carbo_id": plate.carbo_id,
            "vegetal_id": plate.vegetal_id,
            "vegetal_secundario_id": plate.vegetal_secundario_id,
            "grasa_id": plate.grasa_id,
            "tiempo_min": plate.tiempo_min,
            "descripcion": plate.descripcion,
            "prompt_cuadrante": plate.prompt_cuadrante,
            "tags": tags,
            "imagen_url": plate.imagen_url,
            "lote_id": plate.lote_id,
            "lote_tema": plate.lote_tema,
            "user_prompt_origen": lg.user_prompt,
        })

    return {"total": len(exported), "platos": exported}


# ============================================================
# Alertas del Sistema (fallos o fallback en generación de fotos IA)
# ============================================================

def _serialize_alert(alert: SystemAlert) -> SystemAlertRead:
    try:
        details = json.loads(alert.details_json or "{}")
    except Exception:
        details = {}
    return SystemAlertRead(
        id=alert.id,
        severity=alert.severity,
        category=alert.category,
        title=alert.title,
        message=alert.message,
        user_email=alert.user_email,
        plate_name=alert.plate_name,
        details=details,
        resolved=alert.resolved,
        resolved_at=alert.resolved_at,
        notified_externally=alert.notified_externally,
        created_at=alert.created_at,
    )

@router.get("/alerts")
def list_system_alerts(
    status: str = Query(default="open", pattern="^(open|resolved|all)$"),
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    stmt = select(SystemAlert)
    if status == "open":
        stmt = stmt.where(SystemAlert.resolved == False)
    elif status == "resolved":
        stmt = stmt.where(SystemAlert.resolved == True)
    alerts = session.exec(stmt.order_by(SystemAlert.created_at.desc()).limit(100)).all()
    open_count = len(session.exec(select(SystemAlert).where(SystemAlert.resolved == False)).all())
    return {
        "open_count": open_count,
        "external_channel_configured": alert_service.has_external_channel(),
        "alerts": [_serialize_alert(a) for a in alerts],
    }

@router.post("/alerts/{alert_id}/resolve", response_model=SystemAlertRead)
def resolve_system_alert(
    alert_id: str,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    alert = session.get(SystemAlert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alerta no encontrada.")
    alert.resolved = True
    alert.resolved_at = datetime.now(timezone.utc).isoformat()
    session.add(alert)
    session.commit()
    session.refresh(alert)
    return _serialize_alert(alert)

@router.post("/alerts/resolve-all")
def resolve_all_system_alerts(
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    open_alerts = session.exec(select(SystemAlert).where(SystemAlert.resolved == False)).all()
    now = datetime.now(timezone.utc).isoformat()
    for alert in open_alerts:
        alert.resolved = True
        alert.resolved_at = now
        session.add(alert)
    if open_alerts:
        session.commit()
    return {"ok": True, "resolved_count": len(open_alerts)}

@router.post("/alerts/test", response_model=SystemAlertRead)
async def send_test_alert(
    admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    alert = await alert_service.record_and_notify(
        session=session,
        severity="info",
        category="test_alert",
        title="Prueba de alerta del sistema",
        message="Verificación manual del canal de alertas de Antirrecetario.",
        user_email=normalize_email(admin.email),
        details={"source": "admin_panel_test"},
    )
    return _serialize_alert(alert)


# ============================================================
# Modo "Ver como..." (Vista previa interactiva solo para Superadmin)
# ============================================================

def _is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").lower()
    return request.url.scheme == "https" or forwarded_proto == "https"

@router.post("/view-as")
def set_view_as_role(
    payload: ViewAsRequest,
    request: Request,
    response: Response,
    _admin: User = Depends(require_superadmin),
    session: Session = Depends(get_session)
):
    is_https = _is_https_request(request)
    if payload.role == "superadmin":
        response.delete_cookie(
            key=VIEW_AS_COOKIE_NAME,
            path="/",
            httponly=True,
            secure=is_https,
            samesite="lax",
        )
        return {"ok": True, "view_as": None}

    view_as_service.ensure_demo_accounts(session)
    response.set_cookie(
        key=VIEW_AS_COOKIE_NAME,
        value=payload.role,
        httponly=True,
        secure=is_https,
        samesite="lax",
        max_age=60 * 60 * 12,  # 12 horas
        path="/",
    )
    return {"ok": True, "view_as": payload.role}

