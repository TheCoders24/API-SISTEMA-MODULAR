from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional

class Settings(BaseSettings):
    # Base
    PROJECT_NAME: str = "Sistema de Inventario y WebSocket"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "production"
    DEBUG: bool = False

    # Security
    SECRET_KEY: str
    DEV_SECRET: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    DEV_TOKEN_LIFETIME: Optional[int] = None
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database (SQL Server: mssql+aioodbc://...)
    DATABASE_URL: str
    DB_POOL_MIN: int = 1
    DB_POOL_MAX: int = 20

    # WebSocket
    WS_HEARTBEAT_INTERVAL: int = 25
    WS_TIMEOUT: int = 30
    WS_MAX_CONNECTIONS: int = 1000

    # CORS
    CORS_ORIGINS: List[str] = ["*"]

    # Rate Limiting
    RATE_LIMIT_PER_MINUTE: int = 60

    @field_validator("SECRET_KEY")
    @classmethod
    def _validar_secreto(cls, valor: str) -> str:
        if len(valor) < 32 or "cambia" in valor.lower():
            raise ValueError(
                "SECRET_KEY debe tener al menos 32 caracteres y no ser un placeholder"
            )
        return valor

    @model_validator(mode="after")
    def _validar_entorno(self):
        if self.ENVIRONMENT not in {"development", "local"}:
            if self.CORS_ORIGINS == ["*"]:
                raise ValueError("CORS_ORIGINS no puede ser '*' fuera de desarrollo")
            if any(origin.startswith("http://") for origin in self.CORS_ORIGINS):
                raise ValueError("CORS_ORIGINS debe usar HTTPS fuera de desarrollo")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()