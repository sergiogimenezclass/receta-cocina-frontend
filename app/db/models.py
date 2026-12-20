from typing import Optional
from sqlmodel import SQLModel, Field

class Component(SQLModel, table=True):
    __tablename__ = "components"

    id: str = Field(primary_key=True)
    user_id: Optional[str] = Field(default=None, index=True)
    nombre: str = Field(index=True)
    categoria: str = Field(index=True)  # Proteina, Carbohidrato, Vegetal, Grasa
    tags: str = Field(default="[]")     # JSON string de tags
    unidad_por_defecto: str = Field(default="gramos")
    es_personalizado: bool = Field(default=False)

class CatalogPlate(SQLModel, table=True):
    __tablename__ = "catalog_plates"

    id: str = Field(primary_key=True)
    cuadrante: str = Field(default="superior_izq")
    nombre: str = Field(index=True)
    modo: str = Field(index=True, default="caliente")  # caliente | frio
    proteina_id: Optional[str] = Field(default=None, index=True)
    carbo_id: Optional[str] = Field(default=None, index=True)
    vegetal_id: Optional[str] = Field(default=None, index=True)
    vegetal_secundario_id: Optional[str] = Field(default=None, index=True)
    grasa_id: Optional[str] = Field(default=None, index=True)
    tiempo_min: int = Field(default=15)
    descripcion: str = Field(default="")
    prompt_cuadrante: str = Field(default="")
    tags: str = Field(default="[]")  # JSON string
    imagen_url: str = Field(default="")
    lote_id: str = Field(default="", index=True)
    lote_tema: str = Field(default="")

class User(SQLModel, table=True):
    __tablename__ = "users"

    id: str = Field(primary_key=True)
    google_sub: str = Field(unique=True, index=True)
    email: str = Field(index=True)
    nombre: str = Field(default="")
    avatar_url: Optional[str] = Field(default=None)
    created_at: str = Field(default="")
    last_login_at: str = Field(default="")

class UserPlate(SQLModel, table=True):
    __tablename__ = "user_plates"

    id: str = Field(primary_key=True)
    user_id: Optional[str] = Field(default=None, index=True)
    nombre: str = Field(index=True)
    fecha_creacion: str = Field(index=True)
    modo: str = Field(default="caliente")
    proteina_ids: str = Field(default="[]")  # JSON string
    carbo_ids: str = Field(default="[]")     # JSON string
    vegetal_ids: str = Field(default="[]")   # JSON string
    grasa_ids: str = Field(default="[]")     # JSON string
    catalog_plate_id: Optional[str] = Field(default=None)
    imagen_url: Optional[str] = Field(default=None)
    pasos: str = Field(default="[]")         # JSON string
    es_favorito: bool = Field(default=False, index=True)

class WeeklyPlanner(SQLModel, table=True):
    __tablename__ = "weekly_planner"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[str] = Field(default=None, index=True)
    dia_semana: str = Field(index=True)  # lunes..domingo
    turno: str = Field(index=True)       # almuerzo | cena
    user_plate_id: Optional[str] = Field(default=None)
    catalog_plate_id: Optional[str] = Field(default=None)

class AuthorizedAccount(SQLModel, table=True):
    __tablename__ = "authorized_accounts"

    id: str = Field(primary_key=True)
    email: str = Field(unique=True, index=True)
    nombre: str = Field(default="")
    role: str = Field(index=True)  # "nutritionist" | "patient"
    is_active: bool = Field(default=True, index=True)
    owner_nutritionist_email: Optional[str] = Field(default=None, index=True)
    max_patients: int = Field(default=0)
    max_images_per_month: int = Field(default=0)
    created_at: str = Field(default="")
    updated_at: str = Field(default="")

class ImageGenerationLog(SQLModel, table=True):
    __tablename__ = "image_generation_logs"

    id: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    user_email: str = Field(index=True)
    nutritionist_email: Optional[str] = Field(default=None, index=True)
    month_key: str = Field(index=True)  # YYYY-MM
    plate_name: str = Field(default="")
    image_url: str = Field(default="")
    user_prompt: str = Field(default="")
    ai_response_json: str = Field(default="{}")
    image_prompt: str = Field(default="")
    modo: str = Field(default="caliente")
    proteina_id: Optional[str] = Field(default=None)
    carbo_id: Optional[str] = Field(default=None)
    vegetal_id: Optional[str] = Field(default=None)
    vegetal_secundario_id: Optional[str] = Field(default=None)
    grasa_id: Optional[str] = Field(default=None)
    review_status: str = Field(default="pending", index=True)  # pending | approved | rejected
    approved_catalog_plate_id: Optional[str] = Field(default=None)
    reviewed_at: Optional[str] = Field(default=None)
    created_at: str = Field(default="")


class SystemAlert(SQLModel, table=True):
    __tablename__ = "system_alerts"

    id: str = Field(primary_key=True)
    severity: str = Field(default="error", index=True)  # error | warning | info
    category: str = Field(default="image_generation_failed", index=True)
    title: str = Field(default="")
    message: str = Field(default="")
    user_email: Optional[str] = Field(default=None, index=True)
    plate_name: Optional[str] = Field(default=None)
    details_json: str = Field(default="{}")
    resolved: bool = Field(default=False, index=True)
    resolved_at: Optional[str] = Field(default=None)
    notified_externally: bool = Field(default=False)
    created_at: str = Field(default="")
