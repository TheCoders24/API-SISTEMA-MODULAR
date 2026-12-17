"""Identificador de traza por petición (contextvars, seguro con asyncio)."""

from __future__ import annotations

from contextvars import ContextVar
from uuid import uuid4

_trace_id: ContextVar[str] = ContextVar("trace_id", default="")


def _valor_externo_valido(valor: str | None) -> bool:
    """Acepta solo IDs cortos y seguros recibidos por cabecera."""
    if not valor or not (8 <= len(valor) <= 64):
        return False
    return all(c.isalnum() or c in "-_." for c in valor)


def nuevo_trace_id(valor: str | None = None) -> str:
    """Fija el traceId de la petición actual (reutiliza uno externo válido)."""
    if _valor_externo_valido(valor):
        assert valor is not None
        _trace_id.set(valor)
        return valor
    generado: str = str(uuid4())
    _trace_id.set(generado)
    return generado


def trace_id_actual() -> str:
    """Devuelve el traceId de la petición actual (o uno nuevo si no hay)."""
    return _trace_id.get() or str(uuid4())
