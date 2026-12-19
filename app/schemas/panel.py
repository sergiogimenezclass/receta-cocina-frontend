from typing import List, Optional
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
