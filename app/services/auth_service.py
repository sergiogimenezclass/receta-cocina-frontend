import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
import jwt
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from sqlmodel import Session, select
from app.core.config import settings
from app.db.models import User

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

class AuthService:
    """
    Servicio de autenticación con Google Identity Services (ID Token)
    y sesiones firmadas con JWT en cookie HttpOnly.
    """

    def verify_google_id_token(self, token: str) -> Dict[str, Any]:
        client_id = settings.GOOGLE_CLIENT_ID.strip()
        if not client_id:
            raise ValueError("GOOGLE_CLIENT_ID no está configurado en el servidor")

        request_adapter = google_requests.Request()
        payload = google_id_token.verify_oauth2_token(token, request_adapter, client_id)

        issuer = payload.get("iss")
        if issuer not in GOOGLE_ISSUERS:
            raise ValueError("Emisor (iss) del token de Google inválido")

        if not payload.get("sub") or not payload.get("email"):
            raise ValueError("El token de Google no contiene identidad válida (sub/email)")

        return payload

    def get_or_create_google_user(self, session: Session, google_payload: Dict[str, Any]) -> User:
        now_iso = datetime.now(timezone.utc).isoformat()
        google_sub = str(google_payload["sub"])
        email = str(google_payload["email"])
        nombre = str(google_payload.get("name") or email.split("@")[0])
        avatar_url = google_payload.get("picture")

        user = session.exec(select(User).where(User.google_sub == google_sub)).first()
        if user:
            user.email = email
            user.nombre = nombre
            user.avatar_url = avatar_url
            user.last_login_at = now_iso
            session.add(user)
            session.commit()
            session.refresh(user)
            return user

        user = User(
            id=f"usr_{uuid.uuid4().hex[:12]}",
            google_sub=google_sub,
            email=email,
            nombre=nombre,
            avatar_url=avatar_url,
            created_at=now_iso,
            last_login_at=now_iso
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user

    def create_session_token(self, user: User) -> str:
        now = datetime.now(timezone.utc)
        exp = now + timedelta(seconds=settings.SESSION_MAX_AGE_SECONDS)
        payload = {
            "sub": user.id,
            "email": user.email,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp())
        }
        return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")

    def decode_session_token(self, token: str) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        try:
            return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
        except jwt.PyJWTError:
            return None

    def get_user_from_session_token(self, session: Session, token: Optional[str]) -> Optional[User]:
        if not token:
            return None
        payload = self.decode_session_token(token)
        if not payload or not payload.get("sub"):
            return None
        return session.get(User, payload["sub"])

auth_service = AuthService()
