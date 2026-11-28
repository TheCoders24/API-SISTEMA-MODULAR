"""Punto de entrada de la API (SQL Server, sin MongoDB)."""

import asyncio
import logging
from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .core.config import settings
from .database.base import Base  # noqa: F401 - mantiene el contrato del proyecto
from .database.session import async_session, engine

# Rutas de negocio
from .Login.auth import get_current_active_user
from .Login.routes import router as login_router
from .categoria.presentation.routes.categoria_router import categoria_router
from .proveedores.presentation.routes.proveedores_router import proveedores_router
from .productos.presentation.routes import router as productos_router
from .Ventas import router as ventas_router
from .reportes.presentation.routes.routes_reportes_metricas import router as metricas_router
from .metricas.presentation.routes import router as dashboard_metricas_router
from .api_keys.presentation.router import api_key_router

# Tiempo real y monitoreo
from .webSocket.presentation.websocket.routes import router as websocket_router
from .monitoring.monitoreodb.endpoint import router as monitoring_router
from .v2.message_routes import router_v2_ as v2_router
from .RegistroLogs.presentation.middleware import LogSecurityMiddleware

# Observabilidad (SQL Server)
from .observability_logs.config import ObservabilityConfig
from .observability_logs.infrastructure.middleware import ObservabilityMiddleware
from .observability_logs.infrastructure.sqlserver.connection import sqlserver_connection
from .observability_logs.infrastructure.sqlserver.repository import SQLServerLogRepository
from .observability_logs.infrastructure.websocket import WebSocketPublisher
from .observability_logs.application.service import ObservabilityLogService
from .observability_logs.application.alerts import SecurityAlertService
from .observability_logs.presentation import logs_router, ws_router
from .observability_logs.presentation.router import set_repository as set_log_repository

logging.basicConfig(
    level=logging.DEBUG if settings.ENVIRONMENT == "development" else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("inventario")

_alert_task: asyncio.Task | None = None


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
    global _alert_task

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

    logger.info("SQL Server listo: %s", sqlserver_connection.is_connected())
    yield

    if _alert_task:
        _alert_task.cancel()
        try:
            await _alert_task
        except asyncio.CancelledError:
            pass
    sqlserver_connection.close()
    await engine.dispose()


app = FastAPI(
    title="API Inventario - Sistema Modular",
    version="2.0.0",
    debug=settings.ENVIRONMENT == "development",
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
_ws_publisher = WebSocketPublisher() if ObservabilityConfig().ws_enabled else None
app.add_middleware(
    ObservabilityMiddleware,
    log_service=_log_service,
    ws_publisher=_ws_publisher,
)
app.add_middleware(LogSecurityMiddleware)


@app.middleware("http")
async def trace_logging(request: Request, call_next):
    logger.debug("%s %s", request.method, request.url.path)
    return await call_next(request)


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(login_router)

# Todas estas rutas requieren JWT válido.
protegidos = [
    productos_router,
    categoria_router,
    proveedores_router,
    ventas_router,
    metricas_router,
    dashboard_metricas_router,
]
# api_key_router NO lleva dependencia global: /validate es público y usa X-API-KEY.
for router in protegidos:
    app.include_router(router, dependencies=[Depends(get_current_active_user)])

# /validate es público (X-API-KEY); el resto ya exige JWT dentro del router.
app.include_router(api_key_router)

# logs_router ya trae el prefijo /admin/logs y ws_router el prefijo /ws.
app.include_router(logs_router, dependencies=[Depends(get_current_active_user)])
app.include_router(ws_router)

app.include_router(websocket_router)
app.include_router(monitoring_router, prefix="/monitoring")
app.include_router(v2_router, prefix="/v2")


@app.get("/health", tags=["health"])
async def health():
    return {
        "status": "ok",
        "sql_server": bool(sqlserver_connection.is_connected()),
    }


@app.get("/", tags=["health"])
async def root():
    return {
        "status": "operational",
        "database": "sql_server",
        "sql_server": bool(sqlserver_connection.is_connected()),
    }


if __name__ == "__main__":
    uvicorn.run("run:app", host="0.0.0.0", port=8000, reload=True)
