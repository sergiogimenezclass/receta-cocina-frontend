import re
import uuid
from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from app.api.deps import require_superadmin
from app.db.models import AuthorizedAccount, User
from app.db.session import get_session
from app.schemas.panel import NutritionistCreate, NutritionistRead, NutritionistUpdate
from app.services.access_service import access_service, current_month_key, normalize_email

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
    return [_serialize_nutritionist(session, acc, mk) for acc in accounts]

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
