"""Registro centralizado de routers de la API.

Mantiene `main.py` delgado y evita duplicar dependencias de autenticación.
"""

from fastapi import Depends, FastAPI

from .Login.auth import get_current_active_user
from .Roles_system.roles_system import require_roles
from .Login.routes import router as login_router
from .api_keys.presentation.router import api_key_router
from .categoria.presentation.routes.categoria_router import categoria_router
from .metricas.presentation.routes import router as dashboard_metricas_router
from .inventario.presentation.router import router as inventario_router
from .monitoring.monitoreodb.endpoint import router as monitoring_router
from .observability_logs.presentation import logs_router, ws_router
from .RegistroLogs.presentation.router import router as seguridad_router
from .productos.presentation.routes import router as productos_router
from .proveedores.presentation.routes.proveedores_router import proveedores_router
from .reportes.presentation.routes.routes_reportes_metricas import (
    router as metricas_router,
)
from .v2.message_routes import router_v2_ as v2_router
from .modulo_reportes.presentation.router import router as reportes_router
from .Ventas import router as ventas_router
from .webSocket.presentation.websocket.routes import router as websocket_router


def register_routers(app: FastAPI) -> None:
    """Monta todos los routers con su autenticación correspondiente."""
    app.include_router(login_router)
    # Alias versionado que consume el frontend: /api/v1/auth/login, etc.
    app.include_router(login_router, prefix="/api/v1", include_in_schema=False)

    protegidos = [
        productos_router,
        categoria_router,
        proveedores_router,
        ventas_router,
        metricas_router,
        dashboard_metricas_router,
        inventario_router,
    ]
    for router in protegidos:
        app.include_router(router, dependencies=[Depends(get_current_active_user)])

    # Alias versionados /v1 para las rutas de negocio.
    for router in protegidos:
        app.include_router(
            router,
            prefix="/api/v1",
            dependencies=[Depends(get_current_active_user)],
            include_in_schema=True,
        )

    # /api-keys/validate es público y usa X-API-KEY; el resto ya exige JWT/scopes.
    app.include_router(api_key_router)

    app.include_router(
        logs_router,
        dependencies=[Depends(get_current_active_user), Depends(require_roles("admin"))],
    )
    app.include_router(ws_router)
    app.include_router(seguridad_router)

    app.include_router(websocket_router)
    app.include_router(
        monitoring_router,
        prefix="/monitoring",
        dependencies=[Depends(get_current_active_user), Depends(require_roles("admin"))],
    )
    app.include_router(v2_router, prefix="/v2")

    # TAREA 5: módulo reportes (rutas sin slash final, ver TAREA 6).
    app.include_router(
        reportes_router, dependencies=[Depends(get_current_active_user)]
    )
