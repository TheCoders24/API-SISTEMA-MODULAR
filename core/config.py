"""Configuración centralizada de la aplicación (pydantic-settings).

Principio aplicado: **Single Source of Truth**. La URL de SQL Server NO se
escribe a mano en el `.env` con caracteres especiales sin escapar: se construye
con ``sqlalchemy.engine.URL.create``, que codifica usuario/contraseña por
nosotros. Así se evita el error 18456 por un ``!``, ``@`` o ``&`` mal escapado.

Si por compatibilidad se definió ``DATABASE_URL`` en el entorno, se usa tal
cual (debe estar correctamente codificada). En caso contrario se arma desde
las variables atómicas DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD.
"""

from typing import List, Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Valores de configuración validados al arrancar (fail-fast)."""

    # ------------------------------------------------------------------ Base
    PROJECT_NAME: str = "Sistema de Inventario y WebSocket"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "production"
    DEBUG: bool = False

    # ----------------------------------------------------------- Servidor ASGI
    # Puerto/host con los que se espera ejecutar la app. Se usan para el
    # fail-fast de puerto (evita arrancar BD/workers si el bind va a fallar).
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    PORT_PREFLIGHT_ENABLED: bool = True

    # -------------------------------------------------------------- Security
    SECRET_KEY: str
    DEV_SECRET: Optional[str] = None
    # RS256: el backend firma con la clave privada y el frontend verifica con
    # la pública (publicada en JWKS). Ya no se comparte un secreto simétrico.
    ALGORITHM: str = "RS256"
    JWT_PRIVATE_KEY_PATH: str = "keys/jwt_private.pem"
    JWT_PUBLIC_KEY_PATH: str = "keys/jwt_public.pem"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    DEV_TOKEN_LIFETIME: Optional[int] = None
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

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
    WS_HEARTBEAT_INTERVAL: int = 25
    WS_TIMEOUT: int = 30
    WS_MAX_CONNECTIONS: int = 1000

    # ------------------------------------------------------------------ CORS
    CORS_ORIGINS: List[str] = ["*"]

    # --------------------------------------------------------- Rate limiting
    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_BACKEND: str = "memory"  # "memory" | "sql"
    TENANTS_ENABLED: bool = False
    TENANTS: List[str] = ["default"]

    # ------------------------------------------------------ Seguridad/anti-abuso
    # Reglas definibles por entorno (no hardcodeadas). En desarrollo puedes relajarlas.
    SECURITY_BLOCK_ENABLED: bool = True
    SECURITY_MAX_ATTEMPTS: int = 10
    SECURITY_WINDOW_MINUTES: int = 30
    SECURITY_BLOCK_DURATION_MINUTES: int = 60
    SECURITY_EXCLUDED_PATHS: List[str] = [
        "/api/v1/auth/",
        "/api/v1/api-keys/",
        "/api/v1/ws/",
        "/api/v1/websocket/",
        "/metrics",
        "/health",
    ]

    # ------------------------------------------------------------------- Cache
    CACHE_ENABLED: bool = False
    CACHE_BACKEND: str = "sql"  # sql (SQL Server, multi-instancia)
    CACHE_DEFAULT_TTL: int = 60
    CACHE_METRICS_TTL: int = 30
    CACHE_DASHBOARD_TTL: int = 60
    CACHE_BYPASS_TOKEN: Optional[str] = None

    # --------------------------------------------------------- Event-driven/worker
    EVENT_WORKER_ENABLED: bool = True
    EVENT_WORKER_INTERVAL: float = 1.0
    EVENT_WORKER_BATCH_SIZE: int = 100
    EVENT_WORKER_LEASE_SECONDS: int = 30
    EVENT_WORKER_MAX_RETRIES: int = 5
    DISPATCHER_POLLING_ENABLED: bool = False  # False: worker event-driven; True: polling legacy
    DISPATCHER_POLLING_INTERVAL: float = 5.0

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
