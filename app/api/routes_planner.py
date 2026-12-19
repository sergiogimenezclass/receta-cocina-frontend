from fastapi import APIRouter, Depends
from sqlmodel import Session
from app.api.deps import require_current_user
from app.db.models import User
from app.db.session import get_session
from app.services.plate_service import plate_service
from app.schemas.plates import WeeklyPlannerPayload, PlannerSlot

router = APIRouter(prefix="/planner", tags=["Planificador Semanal"])

@router.get("", response_model=WeeklyPlannerPayload)
def get_planner(
    current_user: User = Depends(require_current_user),
    session: Session = Depends(get_session)
):
    items = plate_service.get_planner(session, user_id=current_user.id)
    slots = []
    for item in items:
        slots.append(PlannerSlot(
            dia_semana=item.dia_semana,
            turno=item.turno,
            plate_id=item.catalog_plate_id or item.user_plate_id,
            is_catalog=bool(item.catalog_plate_id)
        ))
    return WeeklyPlannerPayload(slots=slots)

@router.put("")
def update_planner(
    payload: WeeklyPlannerPayload,
    current_user: User = Depends(require_current_user),
    session: Session = Depends(get_session)
):
    plate_service.update_planner_slots(session, payload.slots, user_id=current_user.id)
    return {"ok": True, "message": "Planificador actualizado"}
