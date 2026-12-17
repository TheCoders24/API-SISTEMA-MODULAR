"""Punto de entrada de la API (SQL Server, sin MongoDB).

TAREA 2: el lifespan tolera caÃ­das transitorias de BD con reintentos y
backoff exponencial + jitter, pero falla rÃ¡pido ante errores de autenticaciÃ³n
(18456), que reintentar no cura.
"""

import asyncio
import logging
import random
import time
from contextlib import asynccontextmanager

import sqlalchemy as sa
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .core.health import es_error_autenticacion, ping_database, uptime_seconds
from .core.idempotency import IdempotencyMiddleware
from .core.metrics import observe_request, prometheus_response
from .core.rate_limit import RateLimitMiddleware
from .database.base import Base  # noqa: F401 - mantiene el contrato del proyecto
from .database.session import async_session, engine
from .Login.auth import validate_jwt_configuration
from .observability_logs.application.alerts import SecurityAlertService
from .observability_logs.application.service import ObservabilityLogService

# Observabilidad (SQL Server)
from .observability_logs.config import ObservabilityConfig
from .observability_logs.infrastructure.middleware import ObservabilityMiddleware
from .observability_logs.infrastructure.sqlserver.connection import sqlserver_connection
from .observability_logs.infrastructure.sqlserver.repository import SQLServerLogRepository
from .observability_logs.infrastructure.websocket import ws_publisher
from .observability_logs.presentation.router import set_repository as set_log_repository
from .RegistroLogs.presentation.middleware import LogSecurityMiddleware
from .shared.presentation.exception_handlers import registrar_handlers
from .shared.presentation.trace import nuevo_trace_id
from .webSocket.application.message_worker import message_worker
from .wiring import register_routers

logging.basicConfig(
    level=logging.DEBUG if settings.ENVIRONMENT == "development" else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("inventario")

_alert_task: asyncio.Task | None = None
_message_task: asyncio.Task | None = None


async def _alert_worker(alert_service: SecurityAlertService, interval: int) -> None:
    """Worker periÃ³dico de alertas de seguridad."""
    while True:
        await asyncio.sleep(interval)
        try:
            await alert_service.analyze_and_alert()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error en el worker de alertas")


async def _esperar_base_de_datos() -> None:
    """Espera a que SQL Server estÃ© listo antes de declarar el startup exitoso.

    Estrategia: backoff exponencial con jitter **implementado a mano** con
    ``asyncio``. Se eligiÃ³ esta vÃ­a frente a ``tenacity`` para no aÃ±adir una
    dependencia mÃ¡s al proyecto y porque el criterio de fail-fast (18456)
    necesita inspeccionar el mensaje de error del ``DatabaseProbe``, algo que
    aquÃ­ estÃ¡ bajo nuestro control directo.
    """
    intentos: int = settings.DB_STARTUP_MAX_ATTEMPTS

    for intento in range(1, intentos + 1):
        sonda = await ping_database(settings.DB_STARTUP_TIMEOUT)

        if sonda.ok:
            logger.info(
                "SQL Server listo en intento %d/%d (latencia %.1f ms)",
                intento,
                intentos,
                sonda.latency_ms,
            )
            return

        # Fail-fast inteligente: credenciales invÃ¡lidas no se curan reintentando.
        if es_error_autenticacion(sonda.error or ""):
            logger.error(
                "Error de autenticaciÃ³n contra SQL Server (18456). "
                "Abortando sin reintentos: %s",
                sonda.error,
            )
            raise RuntimeError(
                "Credenciales de SQL Server invÃ¡lidas. "
                "Revisa DB_PASSWORD en .env y ejecuta scripts/fix_sqlserver_login.sql"
            )

        if intento >= intentos:
            logger.error(
                "SQL Server no disponible tras %d intentos. Ãšltimo error: %s",
                intentos,
                sonda.error,
            )
            raise RuntimeError(f"SQL Server no disponible: {sonda.error}")

        # Backoff exponencial con jitter (evita thundering herd).
        espera: float = min(
            settings.DB_STARTUP_BASE_DELAY * (2 ** (intento - 1)),
            settings.DB_STARTUP_MAX_DELAY,
        )
        espera += random.uniform(0.0, espera * 0.25)
        logger.warning(
            "Intento %d/%d fallido (%s). Reintentando en %.2fs",
            intento,
            intentos,
            sonda.error,
            espera,
        )
        await asyncio.sleep(espera)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida: prepara BD, observabilidad y workers; los limpia al salir."""
    global _alert_task, _message_task

    validate_jwt_configuration()
    await _esperar_base_de_datos()

    sqlserver_connection.initialize()
    await sqlserver_connection.verify_connection()

    try:
        from .core.idempotency import asegurar_tabla_idempotencia

        await asegurar_tabla_idempotencia()
    except Exception:
        logger.exception(
            "No se pudo asegurar dbo.idempotency_keys al arrancar (no bloqueante)"
        )

    config = ObservabilityConfig()
    # La limpieza es mantenimiento, no cruza el arranque si el procedure
    # todavÃ­a no existe: se registra y se continÃºa (robustez del lifespan).
    try:
        async with async_session() as session:
            await session.execute(
                sa.text(
                    """
                    EXEC dbo.usp_cleanup_maintenance
                        @retention_days = :retencion,
                        @log_retention_days = :logs
                    """
                ),
                {
                    "retencion": config.log_retention_days,
                    "logs": config.log_retention_days,
                },
            )
            await session.commit()
    except Exception:
        logger.exception("No se pudo ejecutar usp_cleanup_maintenance (no bloqueante)")

    log_repository = SQLServerLogRepository()
    set_log_repository(log_repository)

    if config.alerts_enabled:
        alert_service = SecurityAlertService(log_repository)
        _alert_task = asyncio.create_task(
            _alert_worker(alert_service, config.alert_check_interval)
        )

    _message_task = asyncio.create_task(message_worker())

    logger.info(
        "Application startup complete (uptime %.1fs, BD=%s)",
        uptime_seconds(),
        sqlserver_connection.is_connected(),
    )
    yield

    for tarea in (_alert_task, _message_task):
        if tarea:
            tarea.cancel()
            try:
                await tarea
            except asyncio.CancelledError:
                pass
    sqlserver_connection.close()
    await engine.dispose()
    logger.info("Application shutdown complete")


app = FastAPI(
    title="API Inventario - Sistema Modular",
    version="2.0.0",
    description=(
        "API de negocio del Sistema Modular (inventario, ventas, proveedores, "
        "reportes, métricas, observabilidad y WebSocket). Todo el negocio vive "
        "bajo el prefijo canónico `/api/v1`; la infraestructura (`/health*`, "
        "`/metrics`, `/docs`) queda fuera del versionado. Errores en formato "
        "RFC 7807 con `traceId` correlacionable con la cabecera `X-Request-ID`."
    ),
    openapi_tags=[
        {"name": "auth", "description": "Autenticación RS256, refresh y logout"},
        {"name": "API Keys", "description": "Gestión de claves de API con scopes"},
        {"name": "ventas", "description": "Ventas, anulaciones y devoluciones"},
        {"name": "inventario", "description": "Stock, movimientos, pedidos y clientes"},
        {"name": "productos", "description": "Catálogo de productos"},
        {"name": "categorias", "description": "Categorías de productos"},
        {"name": "proveedores", "description": "Gestión de proveedores"},
        {"name": "reportes", "description": "Reportes y exportaciones"},
        {"name": "metricas", "description": "Métricas y dashboard"},
        {"name": "observability", "description": "Logs y alertas de seguridad"},
        {"name": "monitoring", "description": "Monitoreo de BD y conexiones"},
        {"name": "websocket", "description": "WebSocket en tiempo real"},
        {"name": "health", "description": "Salud y métricas Prometheus"},
    ],
    debug=settings.DEBUG,
    lifespan=lifespan,
    redirect_slashes=False,  # TAREA 6: eliminar 307 innecesarios.
)

# ---------------------------------------------------------------------------
# Middlewares
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_log_service = ObservabilityLogService(SQLServerLogRepository())
_ws_publisher = ws_publisher if ObservabilityConfig().ws_enabled else None
app.add_middleware(
    ObservabilityMiddleware,
    log_service=_log_service,
    ws_publisher=_ws_publisher,
)
app.add_middleware(LogSecurityMiddleware)
# TAREA 6: tiers de rate limiting (excluye /health, /docs, /openapi.json).
app.add_middleware(RateLimitMiddleware)
# Idempotencia para POST críticos con cabecera `Idempotency-Key`.
app.add_middleware(IdempotencyMiddleware)


@app.middleware("http")
async def trace_logging(request: Request, call_next):
    """Correlaciona trazas y mide latencia de cada peticion."""
    traza: str = nuevo_trace_id(request.headers.get("X-Request-ID"))
    logger.debug("[traceId=%s] %s %s", traza, request.method, request.url.path)
    inicio = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = traza
    observe_request(request.method, response.status_code, time.perf_counter() - inicio)
    return response


# ---------------------------------------------------------------------------
# Routers (centralizados en wiring.py)
# ---------------------------------------------------------------------------
register_routers(app)

# TAREA 3: manejo global de excepciones (RFC 7807). [reload]
registrar_handlers(app)

# Health checks (TAREA 2): verificaciÃ³n real de BD, excluidos de rate limiting.
from .health import router as health_router  # noqa: E402

app.include_router(health_router)


@app.get("/metrics", tags=["health"], include_in_schema=False)
async def metrics():
    """MÃ©tricas Prometheus."""
    return prometheus_response()


@app.get("/", tags=["health"])
async def root():
    """InformaciÃ³n bÃ¡sica del servicio."""
    return {
        "status": "operational",
        "database": "sql_server",
        "sql_server": bool(sqlserver_connection.is_connected()),
    }


if __name__ == "__main__":
    uvicorn.run("run:app", host="0.0.0.0", port=8000, reload=True)

