"""Utilidades de salud del sistema (BD y uptime), sin dependencias de FastAPI.

Se usan tanto en el ``lifespan`` como en los endpoints ``/health`` para que
la verificación de BD tenga **una sola implementación** (DRY).
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from time import monotonic
from typing import Optional

import sqlalchemy as sa

try:  # importado como subpaquete del proyecto (fastapi dev main.py)
    from ..database.session import async_session
except ImportError:  # importado como módulo de primer nivel
    from database.session import async_session

logger: logging.Logger = logging.getLogger("inventario.health")

_INICIO: float = monotonic()

# SQLSTATE / mensajes que indican fallo de autenticación (NO reintentables).
_PATRON_AUTH = re.compile(
    r"18456|28000|login failed|invalid connection string attribute|"
    r"password authentication failed|access denied",
    re.IGNORECASE,
)

# SQLSTATE de red/servidor caído (SÍ reintentables).
_PATRON_TRANSITORIO = re.compile(
    r"08001|08006|08S01|connection refused|timeout|timed out|"
    r"temporarily unavailable|ssl provider",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DatabaseProbe:
    """Resultado inmutable de un ``SELECT 1`` contra SQL Server."""

    ok: bool
    latency_ms: float
    error: Optional[str]


def uptime_seconds() -> float:
    """Segundos transcurridos desde que se importó este módulo."""
    return monotonic() - _INICIO


def es_error_autenticacion(mensaje: str) -> bool:
    """Indica si el error es de credenciales y por tanto no se reintenta."""
    return bool(_PATRON_AUTH.search(mensaje))


def es_error_transitorio(mensaje: str) -> bool:
    """Indica si el error parece de red/timeout y merece reintento."""
    return bool(_PATRON_TRANSITORIO.search(mensaje))


async def ping_database(timeout: float) -> DatabaseProbe:
    """Ejecuta ``SELECT 1`` con timeout y devuelve latencia + error.

    Args:
        timeout: Segundos máximos permitidos para la consulta.

    Returns:
        ``DatabaseProbe`` con ``ok``, ``latency_ms`` y ``error``.
    """

    async def _consulta() -> int:
        async with async_session() as sesion:
            resultado = await sesion.execute(sa.text("SELECT 1"))
            valor = resultado.scalar()
            return int(valor) if valor is not None else -1

    inicio: float = monotonic()
    try:
        valor: int = await asyncio.wait_for(_consulta(), timeout=timeout)
        latencia: float = (monotonic() - inicio) * 1000.0
        if valor == 1:
            return DatabaseProbe(ok=True, latency_ms=latencia, error=None)
        return DatabaseProbe(
            ok=False,
            latency_ms=latencia,
            error=f"SELECT 1 devolvió {valor} (se esperaba 1)",
        )
    except asyncio.TimeoutError:
        latencia = (monotonic() - inicio) * 1000.0
        return DatabaseProbe(
            ok=False,
            latency_ms=latencia,
            error=f"Timeout de BD tras {timeout:.1f}s",
        )
    except Exception as exc:  # noqa: BLE001 - se reporta como estado de salud
        latencia = (monotonic() - inicio) * 1000.0
        mensaje: str = f"{type(exc).__name__}: {exc}"
        logger.debug("Fallo de sonda de BD: %s", mensaje)
        return DatabaseProbe(ok=False, latency_ms=latencia, error=mensaje)
