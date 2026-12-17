from typing import Optional
from pydantic import BaseModel, Field

class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10, description="ID Token JWT entregado por Google Identity Services")

class UserRead(BaseModel):
    id: str
    email: str
    nombre: str
    avatar_url: Optional[str] = None

class AuthConfigResponse(BaseModel):
    google_client_id: str
    enabled: bool

class AuthSessionResponse(BaseModel):
    authenticated: bool
    user: Optional[UserRead] = None

class AuthLoginResponse(BaseModel):
    ok: bool = True
    user: UserRead
