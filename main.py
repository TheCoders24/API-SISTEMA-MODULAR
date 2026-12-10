<<<<<<< HEAD
import asyncio
import sys
import os
import logging
import traceback  # 👈 Importante para ver el error real
from pathlib import Path
from fastapi import FastAPI, Request # 👈 Añadido Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from logging.config import dictConfig

# =======================================================
# CONFIGURACIÓN DE PATH
# =======================================================
ROOT_DIR = Path(__file__).parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
=======
﻿"""Punto de entrada de la API (SQL Server, sin MongoDB).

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
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .core.config import settings
from .core.health import es_error_autenticacion, ping_database, uptime_seconds
from .shared.presentation.exception_handlers import registrar_handlers
from .shared.presentation.trace import nuevo_trace_id
from .core.rate_limit import RateLimitMiddleware
from .core.metrics import observe_request, prometheus_response
from .database.base import Base  # noqa: F401 - mantiene el contrato del proyecto
from .database.session import async_session, engine

from .RegistroLogs.presentation.middleware import LogSecurityMiddleware
from .webSocket.application.message_worker import message_worker
from .wiring import register_routers

# Observabilidad (SQL Server)
from .observability_logs.config import ObservabilityConfig
from .observability_logs.infrastructure.middleware import ObservabilityMiddleware
from .observability_logs.infrastructure.sqlserver.connection import sqlserver_connection
from .observability_logs.infrastructure.sqlserver.repository import SQLServerLogRepository
from .observability_logs.infrastructure.websocket import ws_publisher
from .observability_logs.application.service import ObservabilityLogService
from .observability_logs.application.alerts import SecurityAlertService
from .observability_logs.presentation.router import set_repository as set_log_repository

logging.basicConfig(
    level=logging.DEBUG if settings.ENVIRONMENT == "development" else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("inventario")

_alert_task: asyncio.Task | None = None
_message_task: asyncio.Task | None = None
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

os.environ["PYTHONPATH"] = str(ROOT_DIR)

<<<<<<< HEAD
# =======================================================
# IMPORTS LOCALES
# =======================================================
from .database.base import Base
from .Login.routes import router as login_router
from .categoria.presentation.routes.categoria_router import categoria_router
from .proveedores.presentation.routes.proveedores_router import proveedores_router
from .productos.presentation.routes import router as productos_router
from .Ventas import router as ventas_router
from .reportes.presentation.routes.routes_reportes_metricas import router as metricas_router

# =======================================================
# LOGGING (DEBUG CONFIG)
# =======================================================
LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "default": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "formatter": "standard",
        }
    },
    "loggers": {
        "uvicorn": {"handlers": ["default"], "level": "DEBUG"},
        "uvicorn.error": {"level": "DEBUG"},
        "fastapi": {"handlers": ["default"], "level": "DEBUG"},
    },
}
dictConfig(LOG_CONFIG)
logger = logging.getLogger("uvicorn")

# =======================================================
# API KEYS
# =======================================================
try:
    from .Api_keys_Session.presentation.routes.api_keys_router import api_key_router
    print("✅ API Keys module imported successfully")
except Exception: # Cambiado a Exception para capturar todo
    print("⚠️ API Keys module error:")
    traceback.print_exc()
    api_key_router = None

# =======================================================
# OBSERVABILITY IMPORTS (CON DEBUG REAL)
# =======================================================
OBSERVABILITY_AVAILABLE = False

try:
    from observability_logs.infrastructure.mongodb.connection import mongodb_connection
    from observability_logs.infrastructure.mongodb.repository import MongoDBLogRepository
    from observability_logs.infrastructure.middleware import ObservabilityMiddleware
    from observability_logs.infrastructure.websocket import WebSocketPublisher
    from observability_logs.application.service import ObservabilityLogService
    from observability_logs.application.alerts import SecurityAlertService
    from observability_logs.presentation import logs_router, ws_router
    from observability_logs.config import ObservabilityConfig

    OBSERVABILITY_AVAILABLE = True
    print("✅ Observability module imported successfully")

except Exception: # 🛠️ Si falla el import, veremos POR QUÉ
    print("❌ ERROR CRÍTICO IMPORTANDO OBSERVABILIDAD:")
    traceback.print_exc()

# =======================================================
# APP
# =======================================================
app = FastAPI(
    title="API Inventario - Sistema Modular",
    version="2.0.0",
    debug=True 
)

# =======================================================
# MIDDLEWARE DE INSPECCIÓN (DEBUG EN TIEMPO REAL)
# =======================================================
@app.middleware("http")
async def inspect_requests(request: Request, call_next):
    logger.debug(f"🔥 Recibiendo: {request.method} {request.url.path}")
    response = await call_next(request)
    logger.debug(f"✅ Finalizado: {request.url.path} -> Status {response.status_code}")
    return response

# =======================================================
# OBSERVABILITY SETUP
# =======================================================
if OBSERVABILITY_AVAILABLE:
    try:
        config = ObservabilityConfig()
        mongodb_connection.initialize(config)
        log_repository = MongoDBLogRepository()
        log_service = ObservabilityLogService(log_repository)
        ws_publisher = WebSocketPublisher() if config.ws_enabled else None
        alert_service = SecurityAlertService(log_repository)

        app.add_middleware(
            ObservabilityMiddleware,
            log_service=log_service,
            ws_publisher=ws_publisher
        )

        @app.on_event("startup")
        async def start_alert_worker():
            if config.alerts_enabled:
                asyncio.create_task(alert_worker(alert_service, config.alert_check_interval))

        @app.on_event("shutdown")
        async def shutdown_mongo():
            mongodb_connection.close()

        app.include_router(logs_router, prefix="/observability/logs")
        app.include_router(ws_router, prefix="/observability/ws")
        print("✅ Observability initialized correctly")

    except Exception:
        OBSERVABILITY_AVAILABLE = False
        print("❌ ERROR CONFIGURANDO OBSERVABILIDAD:")
        traceback.print_exc()

# =======================================================
# CORS Y ROUTERS (Igual que los tenías)
# =======================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
=======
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

    await _esperar_base_de_datos()

    sqlserver_connection.initialize()
    await sqlserver_connection.verify_connection()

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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

<<<<<<< HEAD
app.include_router(login_router)
app.include_router(productos_router)
app.include_router(categoria_router)
app.include_router(proveedores_router)
app.include_router(ventas_router)
app.include_router(metricas_router, prefix="/api/metricas")
if api_key_router:
    app.include_router(api_key_router)

@app.on_event("startup")
async def debug_routes():
    for route in app.routes:
        logger.debug(f"Route: {route.path}")

@app.get("/")
async def root():
    return {
        "status": "operational",
        "observability": OBSERVABILITY_AVAILABLE,
        "mongodb": "connected" if (OBSERVABILITY_AVAILABLE and mongodb_connection.is_connected()) else "disconnected"
    }

async def alert_worker(alert_service, interval: int):
    while True:
        await asyncio.sleep(interval)
        try:
            alert_service.analyze_and_alert()
        except Exception as e:
            logger.error(f"❌ Alert worker error: {e}")

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, log_level="debug")
=======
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


@app.middleware("http")
async def trace_logging(request: Request, call_next):
    """Correlaciona trazas y mide latencia de cada peticion."""
    traza: str = nuevo_trace_id()
    logger.debug("[traceId=%s] %s %s", traza, request.method, request.url.path)
    inicio = time.perf_counter()
    response = await call_next(request)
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

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
