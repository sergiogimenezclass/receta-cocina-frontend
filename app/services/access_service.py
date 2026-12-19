from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func
from sqlmodel import Session, select
from app.core.config import settings
from app.db.models import AuthorizedAccount, ImageGenerationLog, User

def normalize_email(email: str) -> str:
    return (email or "").strip().lower()

def current_month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")

class AccessService:
    """
    Resuelve roles (superadmin, nutritionist, patient, pending),
    autorización por whitelist y cálculo de cupos mensuales de imágenes y pacientes.
    """

    def is_superadmin_email(self, email: str) -> bool:
        return normalize_email(email) in settings.get_superadmin_emails()

    def get_account_by_email(self, session: Session, email: str) -> Optional[AuthorizedAccount]:
        norm = normalize_email(email)
        if not norm:
            return None
        return session.exec(
            select(AuthorizedAccount).where(AuthorizedAccount.email == norm)
        ).first()

    def count_patients(self, session: Session, nutritionist_email: str, active_only: bool = False) -> int:
        norm = normalize_email(nutritionist_email)
        stmt = select(func.count(AuthorizedAccount.id)).where(
            AuthorizedAccount.role == "patient",
            AuthorizedAccount.owner_nutritionist_email == norm,
        )
        if active_only:
            stmt = stmt.where(AuthorizedAccount.is_active == True)
        return int(session.exec(stmt).one() or 0)

    def count_images_for_pool(
        self, session: Session, nutritionist_email: str, month_key: Optional[str] = None
    ) -> int:
        norm = normalize_email(nutritionist_email)
        mk = month_key or current_month_key()
        stmt = select(func.count(ImageGenerationLog.id)).where(
            ImageGenerationLog.nutritionist_email == norm,
            ImageGenerationLog.month_key == mk,
        )
        return int(session.exec(stmt).one() or 0)

    def count_images_for_user(
        self, session: Session, user_email: str, month_key: Optional[str] = None
    ) -> int:
        norm = normalize_email(user_email)
        mk = month_key or current_month_key()
        stmt = select(func.count(ImageGenerationLog.id)).where(
            ImageGenerationLog.user_email == norm,
            ImageGenerationLog.month_key == mk,
        )
        return int(session.exec(stmt).one() or 0)

    def resolve_user_access(self, session: Session, user: User) -> Dict[str, Any]:
        email = normalize_email(user.email)
        mk = current_month_key()

        # 1. Superadmin: acceso total e ilimitado
        if self.is_superadmin_email(email):
            used_self = self.count_images_for_user(session, email, mk)
            return {
                "role": "superadmin",
                "authorized": True,
                "reason": None,
                "nutritionist_email": None,
                "image_quota": {
                    "month_key": mk,
                    "used_month": used_self,
                    "limit_month": None,
                    "remaining": None,
                    "unlimited": True,
                    "can_generate": True,
                    "pool_used_month": used_self,
                    "pool_limit_month": None,
                },
            }

        # 2. Buscar en whitelist authorized_accounts
        account = self.get_account_by_email(session, email)
        if not account:
            return {
                "role": "pending",
                "authorized": False,
                "reason": "not_authorized",
                "nutritionist_email": None,
                "image_quota": {
                    "month_key": mk,
                    "used_month": 0,
                    "limit_month": 0,
                    "remaining": 0,
                    "unlimited": False,
                    "can_generate": False,
                    "pool_used_month": 0,
                    "pool_limit_month": 0,
                },
            }

        if not account.is_active:
            return {
                "role": account.role,
                "authorized": False,
                "reason": "account_paused",
                "nutritionist_email": account.owner_nutritionist_email,
                "image_quota": {
                    "month_key": mk,
                    "used_month": 0,
                    "limit_month": 0,
                    "remaining": 0,
                    "unlimited": False,
                    "can_generate": False,
                    "pool_used_month": 0,
                    "pool_limit_month": 0,
                },
            }

        # 3. Nutricionista activo
        if account.role == "nutritionist":
            pool_used = self.count_images_for_pool(session, email, mk)
            pool_limit = max(0, int(account.max_images_per_month or 0))
            remaining = max(0, pool_limit - pool_used)
            return {
                "role": "nutritionist",
                "authorized": True,
                "reason": None,
                "nutritionist_email": email,
                "image_quota": {
                    "month_key": mk,
                    "used_month": pool_used,
                    "limit_month": pool_limit,
                    "remaining": remaining,
                    "unlimited": False,
                    "can_generate": remaining > 0,
                    "pool_used_month": pool_used,
                    "pool_limit_month": pool_limit,
                },
            }

        # 4. Paciente activo: requiere que su nutricionista también esté activo
        nutri_email = normalize_email(account.owner_nutritionist_email or "")
        nutri = self.get_account_by_email(session, nutri_email) if nutri_email else None
        if not nutri or nutri.role != "nutritionist" or not nutri.is_active:
            return {
                "role": "patient",
                "authorized": False,
                "reason": "nutritionist_paused",
                "nutritionist_email": nutri_email or None,
                "image_quota": {
                    "month_key": mk,
                    "used_month": 0,
                    "limit_month": 0,
                    "remaining": 0,
                    "unlimited": False,
                    "can_generate": False,
                    "pool_used_month": 0,
                    "pool_limit_month": 0,
                },
            }

        pool_used = self.count_images_for_pool(session, nutri_email, mk)
        pool_limit = max(0, int(nutri.max_images_per_month or 0))
        pool_remaining = max(0, pool_limit - pool_used)

        user_used = self.count_images_for_user(session, email, mk)
        personal_cap = max(0, int(account.max_images_per_month or 0))

        if personal_cap > 0:
            personal_remaining = max(0, personal_cap - user_used)
            effective_remaining = min(personal_remaining, pool_remaining)
            effective_limit = personal_cap
        else:
            effective_remaining = pool_remaining
            effective_limit = pool_limit

        return {
            "role": "patient",
            "authorized": True,
            "reason": None,
            "nutritionist_email": nutri_email,
            "image_quota": {
                "month_key": mk,
                "used_month": user_used,
                "limit_month": effective_limit,
                "remaining": effective_remaining,
                "unlimited": False,
                "can_generate": effective_remaining > 0,
                "pool_used_month": pool_used,
                "pool_limit_month": pool_limit,
            },
        }

access_service = AccessService()
