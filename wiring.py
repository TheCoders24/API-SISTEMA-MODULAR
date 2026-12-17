"""Registro centralizado de routers de la API.

Contrato canónico: todo el negocio vive bajo ``/api/v1``. La infraestructura
(``/health*``, ``/metrics``, ``/``, ``/docs``) queda fuera del versionado.
"""

from typing import Final

from fastapi import Depends, FastAPI

from .api_keys.presentation.router import router as api_key_router
from .categoria.presentation.routes.categoria_router import categoria_router
from .inventario.presentation.router import router as inventario_router
from .Login.auth import get_current_active_user
from .Login.routes import router as login_router
from .metricas.presentation.routes import router as dashboard_metricas_router
from .modulo_reportes.presentation.router import router as reportes_router
from .monitoring.monitoreodb.endpoint import router as monitoring_router
from .observability_logs.presentation import logs_router, ws_router
from .productos.presentation.routes import router as productos_router
from .proveedores.presentation.routes.proveedores_router import proveedores_router
from .RegistroLogs.presentation.router import router as seguridad_router
from .reportes.presentation.routes.routes_reportes_metricas import (
    router as metricas_router,
)
from .Roles_system.roles_system import require_roles
from .Ventas import router as ventas_router
from .webSocket.presentation.websocket.routes import router as websocket_router

API_V1: Final[str] = "/api/v1"


def register_routers(app: FastAPI) -> None:
    """Monta cada router una sola vez bajo el prefijo canónico."""

    # Auth: ruta canónica y visible en OpenAPI.
    app.include_router(login_router, prefix=API_V1)

    protegidos = (
        productos_router,
        categoria_router,
        proveedores_router,
        ventas_router,
        metricas_router,
        dashboard_metricas_router,
        inventario_router,
    )
    for router in protegidos:
        app.include_router(
            router,
            prefix=API_V1,
            dependencies=[Depends(get_current_active_user)],
        )

    # API Keys (validate es público; el resto ya exige JWT/scopes).
    app.include_router(api_key_router, prefix=API_V1)

    admin_deps = [
        Depends(get_current_active_user),
        Depends(require_roles("admin")),
    ]
    app.include_router(logs_router, prefix=API_V1, dependencies=admin_deps)
    app.include_router(ws_router, prefix=API_V1)
    app.include_router(seguridad_router, prefix=API_V1)

    # HTTP admin + WebSocket de negocio (/api/v1/ws/connect/...).
    app.include_router(websocket_router, prefix=API_V1)

    app.include_router(
        monitoring_router,
        prefix=f"{API_V1}/monitoring",
        dependencies=admin_deps,
    )

    # TAREA 5: módulo reportes (rutas sin slash final, ver TAREA 6).
    app.include_router(
        reportes_router,
        prefix=API_V1,
        dependencies=[Depends(get_current_active_user)],
    )
