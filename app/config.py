from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="REPOLENS_", extra="ignore")
    database_url: str = "postgresql+asyncpg://repolens:repolens@localhost:5432/repolens"
    admin_api_key: str = "change-me"
    max_payload_bytes: int = 1_048_576
    rate_limit_per_minute: int = 60
    cursor_secret: str = "development-cursor-secret"


@lru_cache
def get_settings() -> Settings:
    return Settings()
