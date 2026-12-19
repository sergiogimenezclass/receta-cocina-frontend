from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from app.schemas.auth import ImageQuotaRead

class ImageGenerateRequest(BaseModel):
    plate_name: str = Field(..., min_length=2, max_length=160)
    ingredients: List[str] = Field(default_factory=list)
    modo: str = Field(default="caliente")
    user_prompt: str = Field(default="", max_length=1000)
    ai_steps: List[str] = Field(default_factory=list)
    quadrants: Dict[str, List[str]] = Field(default_factory=dict)

class ImageGenerateResponse(BaseModel):
    ok: bool = True
    log_id: str = ""
    image_url: str
    review_status: str = "pending"
    quota: ImageQuotaRead
