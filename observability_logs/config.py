# observability_logs/config.py
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ObservabilityConfig(BaseSettings):
    """Configuración del módulo de observabilidad (SQL Server)."""

    log_retention_days: int = Field(90, validation_alias="OBS_LOG_RETENTION_DAYS")
    ws_enabled: bool = Field(True, validation_alias="OBS_WS_ENABLED")
    ws_max_connections: int = Field(1000, validation_alias="OBS_WS_MAX_CONNECTIONS")
    alerts_enabled: bool = Field(True, validation_alias="OBS_ALERTS_ENABLED")
    alert_check_interval: int = Field(60, validation_alias="OBS_ALERT_CHECK_INTERVAL")

    # Ignora variables de entorno de otros módulos (DATABASE_URL, SECRET_KEY, ...).
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
