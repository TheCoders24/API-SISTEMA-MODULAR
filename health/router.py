"""Endpoints de health check con verificación REAL de SQL Server.

- ``/health``     -> 200 si la BD responde, 503 si no.
- ``/health/live`` -> 200 siempre (para Kubernetes liveness; evita reinicios
                      por caídas transitorias de BD).
- ``/health/ready`` -> mismo criterio que /health (readiness).

Estas rutas están excluidas del rate limiting (ver TAREA 6).
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter
from fastapi.responses import JSONResponse

try:  # importado como subpaquete del proyecto
    from ..core.config import settings
    from ..core.health import ping_database, uptime_seconds
except ImportError:  # importado como paquete de primer nivel
    from core.config import settings
    from core.health import ping_database, uptime_seconds

logger: logging.Logger = logging.getLogger("inventario.health")

router = APIRouter(tags=["health"])


def _payload(probe: Any, estado: str) -> Dict[str, Any]:
    """Construye el cuerpo común de las respuestas de salud."""
    return {
        "status": estado,
        "database": {
            "status": "up" if probe.ok else "down",
            "latency_ms": round(probe.latency_ms, 2),
            "error": probe.error,
        },
        "uptime_seconds": round(uptime_seconds(), 2),
        "version": settings.VERSION,
    }


@router.get("/health", include_in_schema=False)
async def health() -> JSONResponse:
    """Salud completa: BD real + uptime."""
    sonda = await ping_database(settings.HEALTH_DB_TIMEOUT)
    ok: bool = sonda.ok
    if not ok:
        logger.warning("Health check fallido: %s", sonda.error)
    return JSONResponse(
        status_code=200 if ok else 503,
        content=_payload(sonda, "healthy" if ok else "unhealthy"),
    )


@router.get("/health/ready", include_in_schema=False)
async def health_ready() -> JSONResponse:
    """Readiness: la app puede atender peticiones solo si la BD responde."""
    sonda = await ping_database(settings.HEALTH_DB_TIMEOUT)
    return JSONResponse(
        status_code=200 if sonda.ok else 503,
        content=_payload(sonda, "ready" if sonda.ok else "not_ready"),
    )


@router.get("/health/live", include_in_schema=False)
async def health_live() -> JSONResponse:
    """Liveness: el proceso está vivo (no depende de la BD)."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "alive",
            "uptime_seconds": round(uptime_seconds(), 2),
        },
    )
