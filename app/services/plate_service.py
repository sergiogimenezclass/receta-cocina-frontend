import json
import uuid
from datetime import datetime, timezone
from typing import List
from sqlmodel import Session, select
from app.db.models import UserPlate, WeeklyPlanner
from app.schemas.plates import UserPlateCreate, PlannerSlot

class PlateService:
    def get_user_plates(self, session: Session, user_id: str) -> List[UserPlate]:
        return list(
            session.exec(
                select(UserPlate)
                .where(UserPlate.user_id == user_id)
                .order_by(UserPlate.fecha_creacion.desc())
            ).all()
        )

    def create_user_plate(self, session: Session, plate_in: UserPlateCreate, user_id: str) -> UserPlate:
        plate = UserPlate(
            id=str(uuid.uuid4()),
            user_id=user_id,
            nombre=plate_in.nombre,
            fecha_creacion=datetime.now(timezone.utc).isoformat(),
            modo=plate_in.modo,
            proteina_ids=json.dumps(plate_in.proteina_ids),
            carbo_ids=json.dumps(plate_in.carbo_ids),
            vegetal_ids=json.dumps(plate_in.vegetal_ids),
            grasa_ids=json.dumps(plate_in.grasa_ids),
            catalog_plate_id=plate_in.catalog_plate_id,
            imagen_url=plate_in.imagen_url,
            pasos=json.dumps(plate_in.pasos),
            es_favorito=plate_in.es_favorito
        )
        session.add(plate)
        session.commit()
        session.refresh(plate)
        return plate

    def delete_user_plate(self, session: Session, plate_id: str, user_id: str) -> bool:
        plate = session.exec(
            select(UserPlate).where(UserPlate.id == plate_id, UserPlate.user_id == user_id)
        ).first()
        if not plate:
            return False
        session.delete(plate)
        session.commit()
        return True

    def get_planner(self, session: Session, user_id: str) -> List[WeeklyPlanner]:
        return list(
            session.exec(select(WeeklyPlanner).where(WeeklyPlanner.user_id == user_id)).all()
        )

    def update_planner_slots(self, session: Session, slots: List[PlannerSlot], user_id: str):
        # Limpiar solo el planner del usuario autenticado y reemplazar
        existing = session.exec(
            select(WeeklyPlanner).where(WeeklyPlanner.user_id == user_id)
        ).all()
        for item in existing:
            session.delete(item)

        for s in slots:
            wp = WeeklyPlanner(
                user_id=user_id,
                dia_semana=s.dia_semana,
                turno=s.turno,
                user_plate_id=s.plate_id if not s.is_catalog else None,
                catalog_plate_id=s.plate_id if s.is_catalog else None
            )
            session.add(wp)
        session.commit()

plate_service = PlateService()
