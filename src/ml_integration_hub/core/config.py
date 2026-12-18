from functools import lru_cache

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
    sql_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
