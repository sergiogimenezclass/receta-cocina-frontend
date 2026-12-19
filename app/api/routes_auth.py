from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlmodel import Session
from app.core.config import settings
from app.db.session import get_session
from app.schemas.auth import (
    AuthConfigResponse,
    AuthLoginResponse,
    AuthSessionResponse,
    GoogleAuthRequest,
    ImageQuotaRead,
    UserRead,
)
from app.services.access_service import access_service
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["Autenticación Google OAuth"])

def _is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "").lower()
    return request.url.scheme == "https" or forwarded_proto == "https"

def _build_user_read(session: Session, user) -> UserRead:
    access = access_service.resolve_user_access(session, user)
    return UserRead(
        id=user.id,
        email=user.email,
        nombre=user.nombre,
        avatar_url=user.avatar_url,
        role=access["role"],
        authorized=access["authorized"],
        reason=access["reason"],
        image_quota=ImageQuotaRead(**access["image_quota"])
    )

@router.get("/config", response_model=AuthConfigResponse)
def get_auth_config():
    client_id = settings.GOOGLE_CLIENT_ID.strip()
    return AuthConfigResponse(
        google_client_id=client_id,
        enabled=bool(client_id)
    )

@router.post("/google", response_model=AuthLoginResponse)
def login_with_google(
    req: GoogleAuthRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session)
):
    """
    Valida el ID Token emitido por Google Identity Services,
    registra o actualiza el usuario en SQLite y emite cookie de sesión HttpOnly.
    """
    try:
        google_payload = auth_service.verify_google_id_token(req.credential)
    except ValueError as err:
        raise HTTPException(status_code=401, detail=f"Token de Google inválido: {err}")
    except Exception as err:
        raise HTTPException(status_code=503, detail=f"No se pudo verificar con Google: {err}")

    user = auth_service.get_or_create_google_user(session, google_payload)
    session_jwt = auth_service.create_session_token(user)

    # Cookie host-only (sin domain explícito) para aislar sesiones entre subdominios
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=session_jwt,
        httponly=True,
        secure=_is_https_request(request),
        samesite="lax",
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        path="/"
    )

    return AuthLoginResponse(
        ok=True,
        user=_build_user_read(session, user)
    )

@router.get("/me", response_model=AuthSessionResponse)
def get_current_session(
    request: Request,
    session: Session = Depends(get_session)
):
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    user = auth_service.get_user_from_session_token(session, token)
    if not user:
        return AuthSessionResponse(authenticated=False, user=None)

    return AuthSessionResponse(
        authenticated=True,
        user=_build_user_read(session, user)
    )

@router.post("/logout")
def logout(request: Request, response: Response):
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=_is_https_request(request),
        samesite="lax"
    )
    return {"ok": True}
