from typing import List, Optional
from pydantic import BaseModel, Field
from app.schemas.auth import ImageQuotaRead

class ImageGenerateRequest(BaseModel):
    plate_name: str = Field(..., min_length=2, max_length=160)
    ingredients: List[str] = Field(default_factory=list)
    modo: str = Field(default="caliente")

class ImageGenerateResponse(BaseModel):
    ok: bool = True
    image_url: str
    quota: ImageQuotaRead
