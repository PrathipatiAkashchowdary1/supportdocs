from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "1.0.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    storage_path: str = "../storage"
    cors_origins: str = "http://localhost:5173"
    max_upload_size: int = 5 * 1024 * 1024
    login_rate_limit_per_minute: int = 10
    soffice_timeout_seconds: int = 120
    pdf_max_concurrent: int = 1  # PDF conversions at once PER WORKER PROCESS; the rest wait (LibreOffice needs about 500 MB each)
    pdf_queue_wait_seconds: int = 180  # how long a conversion waits for a free slot before giving up
    backup_dir: str | None = None  # where `python -m app.ops.backup` writes; also monitored by the health dashboard

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_root(self) -> Path:
        return Path(self.storage_path).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
