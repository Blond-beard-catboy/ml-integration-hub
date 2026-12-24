from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ML Integration Hub"
    app_env: str = "local"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(
        default="postgresql+asyncpg://mlhub:mlhub-local-only@localhost:55432/ml_integration_hub"
    )
    rabbitmq_url: str = "amqp://mlhub:mlhub-local-only@localhost:5672//"
    uploads_dir: Path = Path("data/uploads")
    max_image_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    max_image_pixels: int = Field(default=25_000_000, ge=1_000_000, le=100_000_000)
    sql_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
