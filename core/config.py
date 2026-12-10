<<<<<<< HEAD
from pydantic_settings import BaseSettings
from pydantic import PostgresDsn
from typing import List, Optional
import secrets
import json

class Settings(BaseSettings):
    # Base
    PROJECT_NAME: str = "Sistema de Inventario y WebSocket"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "production"

    # Security
    SECRET_KEY: str = secrets.token_urlsafe(32)
=======
"""Configuración centralizada de la aplicación (pydantic-settings).

Principio aplicado: **Single Source of Truth**. La URL de SQL Server NO se
escribe a mano en el `.env` con caracteres especiales sin escapar: se construye
con ``sqlalchemy.engine.URL.create``, que codifica usuario/contraseña por
nosotros. Así se evita el error 18456 por un ``!``, ``@`` o ``&`` mal escapado.

Si por compatibilidad se definió ``DATABASE_URL`` en el entorno, se usa tal
cual (debe estar correctamente codificada). En caso contrario se arma desde
las variables atómicas DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD.
"""

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL
from typing import List, Optional


class Settings(BaseSettings):
    """Valores de configuración validados al arrancar (fail-fast)."""

    # ------------------------------------------------------------------ Base
    PROJECT_NAME: str = "Sistema de Inventario y WebSocket"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "production"
    DEBUG: bool = False

    # -------------------------------------------------------------- Security
    SECRET_KEY: str
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    DEV_SECRET: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    DEV_TOKEN_LIFETIME: Optional[int] = None
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

<<<<<<< HEAD
    # Database
    DATABASE_URL: Optional[PostgresDsn] = None
    SQLALCHEMY_DATABASE_URL: Optional[str] = None
    MONGODB_URL_DATABASE: Optional[str] = None
    MONGO_URI_APIKEYS: Optional[str] = None
    DB_POOL_MIN: int = 1
    DB_POOL_MAX: int = 20

    # WebSocket
=======
    # -------------------------------------------------------------- Database
    # Compatibilidad: si existe, se usa tal cual.
    DATABASE_URL: Optional[str] = None
    # Forma recomendada: variables atómicas (sin escapar manualmente).
    DB_HOST: str = "localhost"
    DB_PORT: int = 1433
    DB_NAME: str = "db_sistema_inventario"
    DB_USER: str = "inventario_app"
    DB_PASSWORD: Optional[str] = None
    DB_DRIVER: str = "ODBC Driver 18 for SQL Server"
    DB_ENCRYPT: bool = True
    DB_TRUST_CERT: bool = True
    DB_POOL_MIN: int = 1
    DB_POOL_MAX: int = 20

    # ------------------------------------------------------------ WebSocket
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    WS_HEARTBEAT_INTERVAL: int = 25
    WS_TIMEOUT: int = 30
    WS_MAX_CONNECTIONS: int = 1000

<<<<<<< HEAD
    # CORS
    CORS_ORIGINS: List[str] = ["*"]

    # Rate Limiting
    RATE_LIMIT_PER_MINUTE: int = 60

    class Config:
        env_file = ".env"
        case_sensitive = True
        
        # 🔥 **ESTA ES LA LÍNEA QUE FALTA - SOLUCIÓN DEFINITIVA**
        extra = "ignore"  # ← ¡SOLO ESTO!
        
        @classmethod
        def customise_sources(cls, init_settings, env_settings, file_secret_settings):
            def parse_env_settings(settings):
                if 'CORS_ORIGINS' in settings:
                    settings['CORS_ORIGINS'] = json.loads(settings['CORS_ORIGINS'])
                return settings
            return (init_settings, parse_env_settings, file_secret_settings)

settings = Settings()
=======
    # ------------------------------------------------------------------ CORS
    CORS_ORIGINS: List[str] = ["*"]

    # --------------------------------------------------------- Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 60

    # ------------------------------------------------------------- Lifespan
    # TAREA 2: reintentos con backoff exponencial + jitter.
    DB_STARTUP_MAX_ATTEMPTS: int = 6
    DB_STARTUP_BASE_DELAY: float = 0.5   # segundos
    DB_STARTUP_MAX_DELAY: float = 8.0    # techo del backoff
    DB_STARTUP_TIMEOUT: float = 5.0      # timeout por SELECT 1
    HEALTH_DB_TIMEOUT: float = 2.0       # timeout corto para /health

    @field_validator("SECRET_KEY")
    @classmethod
    def _validar_secreto(cls, valor: str) -> str:
        """Rechaza secretos cortos o placeholders (fail-fast en arranque)."""
        if len(valor) < 32 or "cambia" in valor.lower():
            raise ValueError(
                "SECRET_KEY debe tener al menos 32 caracteres y no ser un placeholder"
            )
        return valor

    @model_validator(mode="after")
    def _validar_entorno(self):
        """CORS abierto y HTTP solo se permiten en desarrollo."""
        if self.ENVIRONMENT not in {"development", "local"}:
            if self.CORS_ORIGINS == ["*"]:
                raise ValueError("CORS_ORIGINS no puede ser '*' fuera de desarrollo")
            if any(origin.startswith("http://") for origin in self.CORS_ORIGINS):
                raise ValueError("CORS_ORIGINS debe usar HTTPS fuera de desarrollo")
        return self

    @property
    def database_url(self) -> str:
        """Devuelve la URL de SQL Server lista para ``create_async_engine``.

        ``URL.create`` escapa automáticamente la contraseña y construye el
        querystring con ``odbc_connect`` seguro para ODBC Driver 18.
        """
        if self.DATABASE_URL:
            return self.DATABASE_URL
        if not self.DB_PASSWORD:
            raise ValueError(
                "Configura DATABASE_URL o bien DB_PASSWORD (variables atómicas)"
            )
        return URL.create(
            "mssql+aioodbc",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
            query={
                "driver": self.DB_DRIVER,
                "Encrypt": "yes" if self.DB_ENCRYPT else "no",
                "TrustServerCertificate": "yes" if self.DB_TRUST_CERT else "no",
            },
        ).render_as_string(hide_password=False)

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
