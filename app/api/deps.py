from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session
from app.core.config import settings
from app.db.models import User
from app.db.session import get_session
from app.services.auth_service import auth_service

def require_current_user(
    request: Request,
    session: Session = Depends(get_session)
) -> User:
    """
    Dependencia estricta para endpoints privados.
    Valida la cookie de sesión HttpOnly (JWT firmado con JWT_SECRET_KEY)
    y verifica que el usuario exista en SQLite. Si falla, devuelve HTTP 401.
    """
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    user = auth_service.get_user_from_session_token(session, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Debés iniciar sesión con Google para acceder a este recurso."
        )
    return user
