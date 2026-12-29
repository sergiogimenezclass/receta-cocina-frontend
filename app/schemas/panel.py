from typing import List, Literal, Optional
from pydantic import BaseModel, Field

class NutritionistCreate(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    nombre: str = Field(default="", max_length=120)
    max_patients: int = Field(default=10, ge=0, le=5000)
    max_images_per_month: int = Field(default=50, ge=0, le=50000)

class NutritionistUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=120)
    max_patients: Optional[int] = Field(default=None, ge=0, le=5000)
    max_images_per_month: Optional[int] = Field(default=None, ge=0, le=50000)
    is_active: Optional[bool] = None

class NutritionistRead(BaseModel):
    id: str
    email: str
    nombre: str
    is_active: bool
    max_patients: int
    active_patients: int
    total_patients: int
    max_images_per_month: int
    images_used_month: int
    has_logged_in: bool
    created_at: str

class PatientCreate(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    nombre: str = Field(default="", max_length=120)
    max_images_per_month: int = Field(default=0, ge=0, le=5000)

class PatientUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=120)
    max_images_per_month: Optional[int] = Field(default=None, ge=0, le=5000)
    is_active: Optional[bool] = None

class PatientRead(BaseModel):
    id: str
    email: str
    nombre: str
    is_active: bool
    max_images_per_month: int
    images_used_month: int
    has_logged_in: bool
    created_at: str

class NutritionistSummaryResponse(BaseModel):
    month_key: str
    max_patients: int
    active_patients: int
    total_patients: int
    max_images_per_month: int
    images_used_month: int
    images_remaining_month: int
    patients: List[PatientRead]

class GeneratedPhotoReviewRead(BaseModel):
    id: str
    user_email: str
    nutritionist_email: Optional[str] = None
    month_key: str
    plate_name: str
    image_url: str
    user_prompt: str
    ai_response: dict
    image_prompt: str
    modo: str
    proteina_id: Optional[str] = None
    carbo_id: Optional[str] = None
    vegetal_id: Optional[str] = None
    vegetal_secundario_id: Optional[str] = None
    grasa_id: Optional[str] = None
    review_status: str
    approved_catalog_plate_id: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: str

class ApprovePhotoRequest(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=160)
    descripcion: Optional[str] = Field(default=None, max_length=500)
    modo: Optional[str] = None
    proteina_id: Optional[str] = None
    carbo_id: Optional[str] = None
    vegetal_id: Optional[str] = None
    vegetal_secundario_id: Optional[str] = None
    grasa_id: Optional[str] = None

class BatchApprovePhotosRequest(BaseModel):
    ids: List[str] = Field(..., min_length=1)

class SystemAlertRead(BaseModel):
    id: str
    severity: str
    category: str
    title: str
    message: str
    user_email: Optional[str] = None
    plate_name: Optional[str] = None
    details: dict
    resolved: bool
    resolved_at: Optional[str] = None
    notified_externally: bool
    created_at: str

class ViewAsRequest(BaseModel):
    role: Literal["superadmin", "nutritionist", "patient"]
