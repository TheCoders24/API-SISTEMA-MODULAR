"""Punto de entrada de la API (SQL Server, sin MongoDB)."""

import asyncio
import logging
import time
from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .core.config import settings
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


async def _alert_worker(alert_service: SecurityAlertService, interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await alert_service.analyze_and_alert()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error en el worker de alertas")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _alert_task, _message_task

    sqlserver_connection.initialize()
    await sqlserver_connection.verify_connection()

    config = ObservabilityConfig()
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

    log_repository = SQLServerLogRepository()
    set_log_repository(log_repository)

    if config.alerts_enabled:
        alert_service = SecurityAlertService(log_repository)
        _alert_task = asyncio.create_task(
            _alert_worker(alert_service, config.alert_check_interval)
        )

    _message_task = asyncio.create_task(message_worker())

    logger.info("SQL Server listo: %s", sqlserver_connection.is_connected())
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


app = FastAPI(
    title="API Inventario - Sistema Modular",
    version="2.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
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


@app.middleware("http")
async def trace_logging(request: Request, call_next):
    logger.debug("%s %s", request.method, request.url.path)
    inicio = time.perf_counter()
    response = await call_next(request)
    observe_request(request.method, response.status_code, time.perf_counter() - inicio)
    return response


# ---------------------------------------------------------------------------
# Routers (centralizados en wiring.py)
# ---------------------------------------------------------------------------
register_routers(app)


@app.get("/health", tags=["health"])
async def health():
    return {
        "status": "ok",
        "sql_server": bool(sqlserver_connection.is_connected()),
    }


@app.get("/health/live", tags=["health"])
async def health_live():
    return {"status": "alive"}


@app.get("/health/ready", tags=["health"])
async def health_ready():
    try:
        async with async_session() as session:
            result = await session.execute(sa.text("SELECT 1"))
            ok = result.scalar() == 1
    except Exception:
        ok = False
    return {"status": "ready" if ok else "unavailable", "database": ok}


@app.get("/metrics", tags=["health"], include_in_schema=False)
async def metrics():
    return prometheus_response()


@app.get("/", tags=["health"])
async def root():
    return {
        "status": "operational",
        "database": "sql_server",
        "sql_server": bool(sqlserver_connection.is_connected()),
    }


if __name__ == "__main__":
    uvicorn.run("run:app", host="0.0.0.0", port=8000, reload=True)
