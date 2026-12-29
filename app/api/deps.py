from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session
from app.core.config import settings
from app.db.models import User
from app.db.session import get_session
from app.services.access_service import access_service
from app.services.auth_service import auth_service
from app.services.view_as_service import view_as_service

def require_authenticated_user(
    request: Request,
    session: Session = Depends(get_session)
) -> User:
    """Valida cookie JWT y existencia del usuario real en SQLite (sin chequear whitelist)."""
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    user = auth_service.get_user_from_session_token(session, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Debés iniciar sesión con Google para acceder a este recurso."
        )
    return user

def require_current_user(
    request: Request,
    real_user: User = Depends(require_authenticated_user),
    session: Session = Depends(get_session)
) -> User:
    """
    Dependencia estricta para endpoints privados de la app.
    Exige sesión válida (401) Y estar habilitado en la whitelist (403).
    Si el usuario real es superadmin con cookie view-as activa, devuelve el usuario demo efectivo.
    """
    effective_user, _ = view_as_service.resolve_effective_user(request, session, real_user)
    access = access_service.resolve_user_access(session, effective_user)
    if not access["authorized"]:
        reason = access["reason"] or "not_authorized"
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=reason
        )
    return effective_user

def require_superadmin(
    real_user: User = Depends(require_authenticated_user),
    session: Session = Depends(get_session)
) -> User:
    """Valida SIEMPRE contra el usuario real del JWT (permite salir de vista previa en cualquier momento)."""
    access = access_service.resolve_user_access(session, real_user)
    if access["role"] != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el administrador principal puede acceder a este panel."
        )
    return real_user

def require_nutritionist(
    user: User = Depends(require_current_user),
    session: Session = Depends(get_session)
) -> User:
    access = access_service.resolve_user_access(session, user)
    if access["role"] not in ("nutritionist", "superadmin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo nutricionistas habilitados pueden gestionar pacientes."
        )
    return user
