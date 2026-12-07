from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_DB = "postgresql+asyncpg://turnflow:turnflow_dev_pass@localhost:5432/turnflow"
DEFAULT_JWT_SECRET = "cambia-esto-clave-solo-para-desarrollo-local"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"

    database_url: str = LOCAL_DB
    test_database_url: str | None = None

    jwt_secret: str = DEFAULT_JWT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 14

    # Cookie del refresh token. En producción: secure=True (solo HTTPS).
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Argon2id: valores por defecto de argon2-cffi (RFC 9106, perfil de baja memoria).
    argon2_time_cost: int = 3
    argon2_memory_cost_kib: int = 65536
    argon2_parallelism: int = 4

    rate_limit_enabled: bool = True
    cors_origins: str = "http://localhost:3000"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def check_production_safety(self) -> None:
        """En producción, arrancar con la configuración de ejemplo sería un agujero: se aborta."""
        if not self.is_production:
            return
        problems = []
        if (
            self.jwt_secret == DEFAULT_JWT_SECRET
            or "cambia-esto" in self.jwt_secret
            or len(self.jwt_secret) < 32
        ):
            problems.append("JWT_SECRET debe ser aleatorio y de al menos 32 caracteres")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE debe ser true")
        if not self.rate_limit_enabled:
            problems.append("RATE_LIMIT_ENABLED no puede estar desactivado")
        if problems:
            raise RuntimeError("Configuración insegura para producción: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()