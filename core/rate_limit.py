"""Rate limiting por tiers.

Dos backends seleccionables con ``RATE_LIMIT_BACKEND``:

- ``memory`` (por defecto): ventana deslizante en memoria por proceso. Suficiente
  en desarrollo o monoinstancia y determinista para las pruebas.
- ``sql``: contador de ventana fija persistido en ``dbo.rate_limits`` (SQL Server),
  compartido entre workers/instancias. Si SQL falla, hace *fallback* al backend
  en memoria para no tumbar el tráfico por un problema de observabilidad.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Callable, Deque, Dict

import sqlalchemy as sa
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings

logger: logging.Logger = logging.getLogger("inventario.rate_limit")

# Rutas NUNCA limitadas (monitorización y documentación).
EXCLUIDAS: frozenset[str] = frozenset(
    {"/health", "/health/live", "/health/ready", "/docs", "/openapi.json", "/metrics"}
)

# Límites por tier: (peticiones, ventana en segundos).
LOGIN_LIMIT: tuple[int, int] = (10, 60)
LECTURA_LIMIT: tuple[int, int] = (120, 60)
ESCRITURA_LIMIT: tuple[int, int] = (30, 60)


async def chequear_rate_limit_sql(
    clave: str,
    tier: str,
    maximo: int,
    ventana: int,
    *,
    session_factory: Callable[[], object] | None = None,
) -> tuple[bool, int]:
    """Incrementa el contador en SQL Server y decide si la petición pasa.

    Devuelve ``(permitido, retry_after_segundos)``. Usa un bloqueo de fila
    (``UPDLOCK, HOLDLOCK``) para que dos peticiones concurrentes no se pisen.
    """
    if session_factory is None:
        from ..database.session import async_session as session_factory  # noqa: F811

    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    async with session_factory() as session:  # type: ignore[operator]
        async with session.begin():
            fila = (
                await session.execute(
                    sa.text(
                        """
                        SELECT id, count, period_end
                        FROM dbo.rate_limits WITH (UPDLOCK, HOLDLOCK)
                        WHERE identifier = :identifier AND event_type = :event_type
                        """
                    ),
                    {"identifier": clave, "event_type": tier},
                )
            ).mappings().first()

            if fila is None:
                await session.execute(
                    sa.text(
                        """
                        INSERT INTO dbo.rate_limits
                            (identifier, event_type, count, period_start, period_end)
                        VALUES (:identifier, :event_type, 1, :inicio, :fin)
                        """
                    ),
                    {
                        "identifier": clave,
                        "event_type": tier,
                        "inicio": ahora,
                        "fin": ahora + timedelta(seconds=ventana),
                    },
                )
                return True, 0

            fin: datetime = fila["period_end"]
            if fin <= ahora:
                await session.execute(
                    sa.text(
                        """
                        UPDATE dbo.rate_limits
                        SET count = 1, period_start = :inicio, period_end = :fin
                        WHERE id = :id
                        """
                    ),
                    {
                        "id": fila["id"],
                        "inicio": ahora,
                        "fin": ahora + timedelta(seconds=ventana),
                    },
                )
                return True, 0

            nuevo = int(fila["count"]) + 1
            if nuevo > maximo:
                restante = max(1, int((fin - ahora).total_seconds()))
                return False, restante

            await session.execute(
                sa.text("UPDATE dbo.rate_limits SET count = :count WHERE id = :id"),
                {"count": nuevo, "id": fila["id"]},
            )
            return True, 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limita por IP + tier de ruta."""

    def __init__(self, app, backend: str | None = None) -> None:
        super().__init__(app)
        self._ventanas: Dict[str, Deque[float]] = defaultdict(deque)
        self._backend: str = (backend or settings.RATE_LIMIT_BACKEND).lower()

    def _chequear_memoria(self, clave: str, maximo: int, ventana: int) -> tuple[bool, int]:
        ahora: float = time.monotonic()
        cola: Deque[float] = self._ventanas[clave]
        while cola and ahora - cola[0] > ventana:
            cola.popleft()
        if len(cola) >= maximo:
            return False, ventana
        cola.append(ahora)
        return True, 0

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

        if self._backend == "sql":
            try:
                permitido, retry_after = await chequear_rate_limit_sql(
                    clave, tier, maximo, ventana
                )
            except Exception:
                logger.exception(
                    "Rate limit SQL no disponible; usando respaldo en memoria"
                )
                permitido, retry_after = self._chequear_memoria(clave, maximo, ventana)
        else:
            permitido, retry_after = self._chequear_memoria(clave, maximo, ventana)

        if not permitido:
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
                headers={"Retry-After": str(retry_after)},
            )

        return await call_next(request)
