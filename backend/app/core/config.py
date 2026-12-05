from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_DB = "postgresql+asyncpg://turnflow:turnflow_dev_pass@localhost:5432/turnflow"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = LOCAL_DB
    test_database_url: str | None = None
    jwt_secret: str = "cambia-esto"
    access_token_minutes: int = 15
    cors_origins: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()