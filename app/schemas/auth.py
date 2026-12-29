from typing import Optional
from pydantic import BaseModel, Field

class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10, description="ID Token JWT entregado por Google Identity Services")

class ImageQuotaRead(BaseModel):
    month_key: str
    used_month: int = 0
    limit_month: Optional[int] = 0
    remaining: Optional[int] = 0
    unlimited: bool = False
    can_generate: bool = False
    pool_used_month: int = 0
    pool_limit_month: Optional[int] = 0

class UserRead(BaseModel):
    id: str
    email: str
    nombre: str
    avatar_url: Optional[str] = None
    role: str = "pending"
    real_role: str = "pending"
    is_impersonating: bool = False
    authorized: bool = False
    reason: Optional[str] = None
    image_quota: Optional[ImageQuotaRead] = None

class AuthConfigResponse(BaseModel):
    google_client_id: str
    enabled: bool

class AuthSessionResponse(BaseModel):
    authenticated: bool
    user: Optional[UserRead] = None

class AuthLoginResponse(BaseModel):
    ok: bool = True
    user: UserRead
