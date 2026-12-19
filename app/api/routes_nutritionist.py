import re
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from app.api.deps import require_nutritionist
from app.db.models import AuthorizedAccount, User
from app.db.session import get_session
from app.schemas.panel import (
    NutritionistSummaryResponse,
    PatientCreate,
    PatientRead,
    PatientUpdate,
)
from app.services.access_service import access_service, current_month_key, normalize_email

router = APIRouter(prefix="/nutritionist", tags=["Panel Nutricionista"])

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def _validate_email(raw: str) -> str:
    email = normalize_email(raw)
    if not EMAIL_REGEX.match(email):
        raise HTTPException(status_code=400, detail="Ingresá un correo electrónico válido.")
    return email

def _get_nutri_limits(session: Session, user: User) -> tuple[str, int, int]:
    email = normalize_email(user.email)
    if access_service.is_superadmin_email(email):
        return email, 9999, 999999

    acc = access_service.get_account_by_email(session, email)
    if not acc or acc.role != "nutritionist" or not acc.is_active:
        raise HTTPException(status_code=403, detail="Tu cuenta de nutricionista no está activa.")
    return email, max(0, int(acc.max_patients or 0)), max(0, int(acc.max_images_per_month or 0))

def _serialize_patient(session: Session, acc: AuthorizedAccount, mk: str) -> PatientRead:
    user_exists = session.exec(select(User.id).where(User.email == acc.email)).first() is not None
    return PatientRead(
        id=acc.id,
        email=acc.email,
        nombre=acc.nombre,
        is_active=acc.is_active,
        max_images_per_month=acc.max_images_per_month,
        images_used_month=access_service.count_images_for_user(session, acc.email, mk),
        has_logged_in=user_exists,
        created_at=acc.created_at,
    )

@router.get("/summary", response_model=NutritionistSummaryResponse)
def get_nutritionist_summary(
    current_user: User = Depends(require_nutritionist),
    session: Session = Depends(get_session)
):
    nutri_email, max_patients, max_images = _get_nutri_limits(session, current_user)
    mk = current_month_key()

    patients = session.exec(
        select(AuthorizedAccount)
        .where(
            AuthorizedAccount.role == "patient",
            AuthorizedAccount.owner_nutritionist_email == nutri_email,
        )
        .order_by(AuthorizedAccount.created_at.desc())
    ).all()

    active_count = sum(1 for p in patients if p.is_active)
    pool_used = access_service.count_images_for_pool(session, nutri_email, mk)

    return NutritionistSummaryResponse(
        month_key=mk,
        max_patients=max_patients,
        active_patients=active_count,
        total_patients=len(patients),
        max_images_per_month=max_images,
        images_used_month=pool_used,
        images_remaining_month=max(0, max_images - pool_used),
        patients=[_serialize_patient(session, p, mk) for p in patients],
    )

@router.post("/patients", response_model=PatientRead)
def create_patient(
    payload: PatientCreate,
    current_user: User = Depends(require_nutritionist),
    session: Session = Depends(get_session)
):
    nutri_email, max_patients, _ = _get_nutri_limits(session, current_user)
    email = _validate_email(payload.email)

    if email == nutri_email or access_service.is_superadmin_email(email):
        raise HTTPException(status_code=400, detail="No podés cargar tu propio correo como paciente.")

    active_patients = access_service.count_patients(session, nutri_email, active_only=True)
    if active_patients >= max_patients:
        raise HTTPException(
            status_code=400,
            detail=f"Alcanzaste tu límite máximo de {max_patients} pacientes activos."
        )

    existing = access_service.get_account_by_email(session, email)
    if existing:
        raise HTTPException(status_code=409, detail="Ese correo ya está autorizado en el sistema.")

    now_iso = datetime.now(timezone.utc).isoformat()
    acc = AuthorizedAccount(
        id=f"pat_{uuid.uuid4().hex[:10]}",
        email=email,
        nombre=(payload.nombre or "").strip() or email.split("@")[0],
        role="patient",
        is_active=True,
        owner_nutritionist_email=nutri_email,
        max_patients=0,
        max_images_per_month=payload.max_images_per_month,
        created_at=now_iso,
        updated_at=now_iso,
    )
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _serialize_patient(session, acc, current_month_key())

@router.patch("/patients/{account_id}", response_model=PatientRead)
def update_patient(
    account_id: str,
    payload: PatientUpdate,
    current_user: User = Depends(require_nutritionist),
    session: Session = Depends(get_session)
):
    nutri_email, max_patients, _ = _get_nutri_limits(session, current_user)
    acc = session.get(AuthorizedAccount, account_id)
    if not acc or acc.role != "patient" or acc.owner_nutritionist_email != nutri_email:
        raise HTTPException(status_code=404, detail="Paciente no encontrado.")

    if payload.is_active is True and not acc.is_active:
        active_patients = access_service.count_patients(session, nutri_email, active_only=True)
        if active_patients >= max_patients:
            raise HTTPException(
                status_code=400,
                detail=f"No podés reactivar este paciente: ya tenés {max_patients} pacientes activos."
            )

    if payload.nombre is not None:
        acc.nombre = payload.nombre.strip() or acc.email.split("@")[0]
    if payload.max_images_per_month is not None:
        acc.max_images_per_month = payload.max_images_per_month
    if payload.is_active is not None:
        acc.is_active = payload.is_active

    acc.updated_at = datetime.now(timezone.utc).isoformat()
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _serialize_patient(session, acc, current_month_key())

@router.delete("/patients/{account_id}")
def delete_patient(
    account_id: str,
    current_user: User = Depends(require_nutritionist),
    session: Session = Depends(get_session)
):
    nutri_email, _, _ = _get_nutri_limits(session, current_user)
    acc = session.get(AuthorizedAccount, account_id)
    if not acc or acc.role != "patient" or acc.owner_nutritionist_email != nutri_email:
        raise HTTPException(status_code=404, detail="Paciente no encontrado.")

    session.delete(acc)
    session.commit()
    return {"ok": True}
