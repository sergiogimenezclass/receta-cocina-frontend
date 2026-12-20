import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import httpx
from sqlmodel import Session

from app.core.config import settings
from app.db.models import SystemAlert

logger = logging.getLogger(__name__)


class AlertService:
    """
    Registra alertas administrativas en SQLite (visibles en el Panel Admin)
    y opcionalmente dispara notificaciones en tiempo real vía Telegram o Webhook/ntfy.sh.
    """

    def has_external_channel(self) -> bool:
        has_tg = bool(
            (settings.ALERT_TELEGRAM_BOT_TOKEN or "").strip()
            and (settings.ALERT_TELEGRAM_CHAT_ID or "").strip()
        )
        has_webhook = bool((settings.ALERT_WEBHOOK_URL or "").strip())
        return has_tg or has_webhook

    async def _send_telegram(self, text: str) -> bool:
        token = (settings.ALERT_TELEGRAM_BOT_TOKEN or "").strip()
        chat_id = (settings.ALERT_TELEGRAM_CHAT_ID or "").strip()
        if not token or not chat_id:
            return False
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(url, json={"chat_id": chat_id, "text": text})
                return resp.status_code == 200
        except Exception as exc:
            logger.warning("No se pudo enviar alerta por Telegram: %s", exc)
            return False

    async def _send_webhook(self, severity: str, category: str, title: str, text: str, details: Dict[str, Any]) -> bool:
        url = (settings.ALERT_WEBHOOK_URL or "").strip()
        if not url:
            return False
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                lower_url = url.lower()
                if "ntfy.sh" in lower_url:
                    priority = "high" if severity == "error" else "default"
                    tags = "rotating_light" if severity == "error" else "warning"
                    resp = await client.post(
                        url,
                        content=text.encode("utf-8"),
                        headers={
                            "Title": f"Antirrecetario: {title}"[:120],
                            "Priority": priority,
                            "Tags": tags,
                        },
                    )
                    return 200 <= resp.status_code < 300
                if "discord.com/api/webhooks" in lower_url:
                    resp = await client.post(url, json={"content": text[:1950]})
                    return 200 <= resp.status_code < 300
                resp = await client.post(
                    url,
                    json={
                        "app": "Antirrecetario",
                        "severity": severity,
                        "category": category,
                        "title": title,
                        "text": text,
                        "details": details,
                    },
                )
                return 200 <= resp.status_code < 300
        except Exception as exc:
            logger.warning("No se pudo enviar alerta por webhook: %s", exc)
            return False

    async def record_and_notify(
        self,
        session: Session,
        severity: str,
        category: str,
        title: str,
        message: str,
        user_email: Optional[str] = None,
        plate_name: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> SystemAlert:
        now = datetime.now(timezone.utc).isoformat()
        details_dict = details or {}
        alert = SystemAlert(
            id=f"alert_{uuid.uuid4().hex[:12]}",
            severity=severity,
            category=category,
            title=title[:200],
            message=message[:1000],
            user_email=user_email,
            plate_name=plate_name,
            details_json=json.dumps(details_dict, ensure_ascii=False),
            resolved=False,
            notified_externally=False,
            created_at=now,
        )
        session.add(alert)
        session.commit()
        session.refresh(alert)

        icon = "🚨" if severity == "error" else ("⚠️" if severity == "warning" else "ℹ️")
        lines = [f"{icon} [Antirrecetario] {title}"]
        if user_email:
            lines.append(f"Usuario: {user_email}")
        if plate_name:
            lines.append(f"Plato: {plate_name}")
        lines.append(f"Detalle: {message[:500]}")
        text_payload = "\n".join(lines)

        logger.warning("SYSTEM_ALERT [%s/%s] %s — %s", severity, category, title, message)

        sent_tg = await self._send_telegram(text_payload)
        sent_wh = await self._send_webhook(severity, category, title, text_payload, details_dict)
        if sent_tg or sent_wh:
            alert.notified_externally = True
            session.add(alert)
            session.commit()
            session.refresh(alert)

        return alert


alert_service = AlertService()
