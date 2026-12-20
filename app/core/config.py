import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    AI_PROVIDER: str = "deepseek"  # "deepseek" | "gemini"
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_MODEL: str = "deepseek-chat"
    GEMINI_API_KEY: str = ""
    IMAGE_PROVIDER: str = "stability"  # "stability" | "cloudflare" | "gemini"
    STABILITY_API_KEY: str = ""
    STABILITY_MODEL: str = "sd3.5-flash"  # "sd3.5-flash" | "core" | "sd3.5-medium" | "sd3.5-large-turbo" | "sd3.5-large" | "ultra"
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_API_TOKEN: str = ""
    CLOUDFLARE_IMAGE_MODEL: str = "@cf/black-forest-labs/flux-2-klein-4b"
    CLOUDFLARE_IMAGE_SIZE: int = 1024
    GEMINI_IMAGE_MODEL: str = "gemini-3.1-flash-image"
    ALERT_TELEGRAM_BOT_TOKEN: str = ""
    ALERT_TELEGRAM_CHAT_ID: str = ""
    ALERT_WEBHOOK_URL: str = ""
    HOST: str = "127.0.0.1"
    PORT: int = 8001
    DEBUG: bool = True
    DATABASE_URL: str = "sqlite:///data/antirecetario.db"
    RATE_LIMIT_DELAY_SECONDS: float = 1.0
    GOOGLE_CLIENT_ID: str = ""
    JWT_SECRET_KEY: str = "antirecetario-dev-secret-change-in-prod"
    SESSION_COOKIE_NAME: str = "antirecetario_session"
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 30  # 30 días
    ALLOWED_ORIGINS: str = "https://antirrecetario.com.ar,https://test.antirrecetario.com.ar,https://recetas.studioia.dev"
    SUPERADMIN_EMAILS: str = "gimenezsergio123@gmail.com"

    def get_superadmin_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.SUPERADMIN_EMAILS.split(",") if e.strip()}

    def get_allowed_origins(self) -> list[str]:
        origins = [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]
        if self.DEBUG:
            for local_origin in (
                "http://127.0.0.1:8001",
                "http://localhost:8001",
                "http://127.0.0.1:8002",
                "http://localhost:8002",
            ):
                if local_origin not in origins:
                    origins.append(local_origin)
        return origins

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

# Fallbacks si están en os.environ
if not settings.DEEPSEEK_API_KEY and "DEEPSEEK_API_KEY" in os.environ:
    settings.DEEPSEEK_API_KEY = os.environ["DEEPSEEK_API_KEY"]

if not settings.GEMINI_API_KEY and "GEMINI_API_KEY" in os.environ:
    settings.GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

if not settings.STABILITY_API_KEY and "STABILITY_API_KEY" in os.environ:
    settings.STABILITY_API_KEY = os.environ["STABILITY_API_KEY"]

if not settings.CLOUDFLARE_ACCOUNT_ID and "CLOUDFLARE_ACCOUNT_ID" in os.environ:
    settings.CLOUDFLARE_ACCOUNT_ID = os.environ["CLOUDFLARE_ACCOUNT_ID"]

if not settings.CLOUDFLARE_API_TOKEN and "CLOUDFLARE_API_TOKEN" in os.environ:
    settings.CLOUDFLARE_API_TOKEN = os.environ["CLOUDFLARE_API_TOKEN"]

if not settings.ALERT_TELEGRAM_BOT_TOKEN and "ALERT_TELEGRAM_BOT_TOKEN" in os.environ:
    settings.ALERT_TELEGRAM_BOT_TOKEN = os.environ["ALERT_TELEGRAM_BOT_TOKEN"]

if not settings.ALERT_TELEGRAM_CHAT_ID and "ALERT_TELEGRAM_CHAT_ID" in os.environ:
    settings.ALERT_TELEGRAM_CHAT_ID = os.environ["ALERT_TELEGRAM_CHAT_ID"]

if not settings.ALERT_WEBHOOK_URL and "ALERT_WEBHOOK_URL" in os.environ:
    settings.ALERT_WEBHOOK_URL = os.environ["ALERT_WEBHOOK_URL"]

if not settings.GOOGLE_CLIENT_ID and "GOOGLE_CLIENT_ID" in os.environ:
    settings.GOOGLE_CLIENT_ID = os.environ["GOOGLE_CLIENT_ID"]

if settings.JWT_SECRET_KEY == "antirecetario-dev-secret-change-in-prod" and "JWT_SECRET_KEY" in os.environ:
    settings.JWT_SECRET_KEY = os.environ["JWT_SECRET_KEY"]
