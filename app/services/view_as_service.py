from datetime import datetime, timezone
from typing import Optional, Tuple
from fastapi import Request
from sqlmodel import Session, select

from app.db.models import AuthorizedAccount, User
from app.services.access_service import access_service

VIEW_AS_COOKIE_NAME = "antirecetario_view_as"
VALID_VIEW_AS_ROLES = {"nutritionist", "patient"}

DEMO_NUTRITIONIST_EMAIL = "demo-nutri@antirrecetario.local"
DEMO_PATIENT_EMAIL = "demo-paciente@antirrecetario.local"
DEMO_EMAILS = {DEMO_NUTRITIONIST_EMAIL, DEMO_PATIENT_EMAIL}


class ViewAsService:
    """
    Permite al Superadmin previsualizar e interactuar completamente como Nutricionista
    o Paciente usando cuentas sandbox aisladas (demo-nutri / demo-paciente),
    sin mezclar ni ensuciar los datos de nutricionistas o pacientes reales.
    """

    def ensure_demo_accounts(self, session: Session) -> Tuple[User, User]:
        now = datetime.now(timezone.utc).isoformat()
        changed = False

        # 1. Cuenta autorizada de Nutricionista demo
        nutri_acc = session.exec(
            select(AuthorizedAccount).where(AuthorizedAccount.email == DEMO_NUTRITIONIST_EMAIL)
        ).first()
        if not nutri_acc:
            nutri_acc = AuthorizedAccount(
                id="auth_demo_nutri",
                email=DEMO_NUTRITIONIST_EMAIL,
                nombre="Nutricionista (Prueba)",
                role="nutritionist",
                is_active=True,
                owner_nutritionist_email=None,
                max_patients=5,
                max_images_per_month=20,
                created_at=now,
                updated_at=now,
            )
            session.add(nutri_acc)
            changed = True

        # 2. Cuenta autorizada de Paciente demo (bajo el Nutricionista demo)
        pat_acc = session.exec(
            select(AuthorizedAccount).where(AuthorizedAccount.email == DEMO_PATIENT_EMAIL)
        ).first()
        if not pat_acc:
            pat_acc = AuthorizedAccount(
                id="auth_demo_patient",
                email=DEMO_PATIENT_EMAIL,
                nombre="Paciente (Prueba)",
                role="patient",
                is_active=True,
                owner_nutritionist_email=DEMO_NUTRITIONIST_EMAIL,
                max_patients=0,
                max_images_per_month=5,
                created_at=now,
                updated_at=now,
            )
            session.add(pat_acc)
            changed = True

        # 3. Usuarios físicos aislados en `users` para separar platos/imágenes demo de los del Admin
        nutri_user = session.exec(select(User).where(User.email == DEMO_NUTRITIONIST_EMAIL)).first()
        if not nutri_user:
            nutri_user = User(
                id="usr_demo_nutri",
                google_sub="demo_sub_nutri",
                email=DEMO_NUTRITIONIST_EMAIL,
                nombre="Nutricionista (Prueba)",
                avatar_url="",
                created_at=now,
                last_login_at=now,
            )
            session.add(nutri_user)
            changed = True

        pat_user = session.exec(select(User).where(User.email == DEMO_PATIENT_EMAIL)).first()
        if not pat_user:
            pat_user = User(
                id="usr_demo_patient",
                google_sub="demo_sub_patient",
                email=DEMO_PATIENT_EMAIL,
                nombre="Paciente (Prueba)",
                avatar_url="",
                created_at=now,
                last_login_at=now,
            )
            session.add(pat_user)
            changed = True

        if changed:
            session.commit()
            session.refresh(nutri_user)
            session.refresh(pat_user)

        return nutri_user, pat_user

    def resolve_effective_user(
        self,
        request: Request,
        session: Session,
        real_user: User,
    ) -> Tuple[User, Optional[str]]:
        if not real_user or not access_service.is_superadmin_email(real_user.email):
            return real_user, None

        view_as = (request.cookies.get(VIEW_AS_COOKIE_NAME) or "").strip().lower()
        if view_as not in VALID_VIEW_AS_ROLES:
            return real_user, None

        nutri_user, pat_user = self.ensure_demo_accounts(session)
        if view_as == "nutritionist":
            return nutri_user, "nutritionist"
        return pat_user, "patient"


view_as_service = ViewAsService()
