from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT = "change-me-in-production-use-a-long-random-string"
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "HARG03 CRM"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = _INSECURE_DEFAULT
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "sqlite:///./sales360.db"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    FRONTEND_URL: str = "http://localhost:5173"

    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 10

    ENABLE_SCHEDULER: bool = True
    SCHEDULER_INTERVAL_MINUTES: int = 5

    EMAIL_PROVIDER: str = "console"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    EMAIL_FROM: str = "no-reply@sales360.local"

    PAYMENT_PROVIDER: str = "none"
    PAYMENT_WEBHOOK_SECRET: str = ""

    DEV_EXPOSE_RESET_TOKEN: bool = True

    @property
    def resolved_database_url(self) -> str:
        """Relative SQLite paths are resolved against the backend folder (not the shell's cwd)."""
        url = self.DATABASE_URL
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////") and ":memory:" not in url:
            rel = url.replace("sqlite:///", "", 1)
            if not Path(rel).is_absolute():
                return f"sqlite:///{(BACKEND_DIR / rel).resolve().as_posix()}"
        return url

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def validate_for_runtime(self) -> None:
        if self.is_production:
            if self.SECRET_KEY == _INSECURE_DEFAULT or len(self.SECRET_KEY) < 32:
                raise RuntimeError("SECRET_KEY must be set to a strong value (32+ chars) in production.")
            if self.DEV_EXPOSE_RESET_TOKEN:
                raise RuntimeError("DEV_EXPOSE_RESET_TOKEN must be false in production.")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
