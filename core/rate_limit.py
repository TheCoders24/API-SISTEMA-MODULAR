"""Rate limiting por tiers (TAREA 6).

Se implementa un **middleware propio con ventana deslizante en memoria**
frente a ``slowapi`` porque:
- evita una dependencia nueva;
- permite excluir rutas de monitorización con una sola condición;
- en una API monoinstancia (desarrollo) es suficiente y determinista.

En producción multi-instancia, sustituir el dict por Redis (mismo contrato).
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger: logging.Logger = logging.getLogger("inventario.rate_limit")

# Rutas NUNCA limitadas (monitorización y documentación).
EXCLUIDAS: frozenset[str] = frozenset(
    {"/health", "/health/live", "/health/ready", "/docs", "/openapi.json", "/metrics"}
)

# Límites por tier: (peticiones, ventana en segundos).
LOGIN_LIMIT: tuple[int, int] = (10, 60)
LECTURA_LIMIT: tuple[int, int] = (120, 60)
ESCRITURA_LIMIT: tuple[int, int] = (30, 60)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limita por IP + tier de ruta."""

    def __init__(self, app) -> None:
        super().__init__(app)
        self._ventanas: Dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        ruta: str = request.url.path
        if ruta in EXCLUIDAS or ruta.startswith("/docs"):
            return await call_next(request)

        ip: str = request.client.host if request.client else "unknown"

        if ruta in {"/api/v1/auth/login", "/api/v1/auth/register"}:
            maximo, ventana = LOGIN_LIMIT
            tier = "auth"
        elif request.method in {"GET", "HEAD", "OPTIONS"}:
            maximo, ventana = LECTURA_LIMIT
            tier = "lectura"
        else:
            maximo, ventana = ESCRITURA_LIMIT
            tier = "escritura"

        clave: str = f"{tier}:{ip}"
        ahora: float = time.monotonic()
        cola: Deque[float] = self._ventanas[clave]

        while cola and ahora - cola[0] > ventana:
            cola.popleft()

        if len(cola) >= maximo:
            logger.warning("Rate limit [%s] excedido para %s en %s", tier, ip, ruta)
            return JSONResponse(
                status_code=429,
                content={
                    "type": "https://api.miapp.com/errors/rate-limit",
                    "title": "Demasiadas peticiones",
                    "status": 429,
                    "detail": f"Límite de {maximo} peticiones por {ventana}s excedido",
                    "instance": ruta,
                },
                headers={"Retry-After": str(ventana)},
            )

        cola.append(ahora)
        return await call_next(request)
