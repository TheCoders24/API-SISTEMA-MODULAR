"""Identificador de traza por petición (contextvars, seguro con asyncio)."""

from __future__ import annotations

from contextvars import ContextVar
from uuid import uuid4

_trace_id: ContextVar[str] = ContextVar("trace_id", default="")


def nuevo_trace_id() -> str:
    """Genera y fija un traceId para la petición actual."""
    valor: str = str(uuid4())
    _trace_id.set(valor)
    return valor


def trace_id_actual() -> str:
    """Devuelve el traceId de la petición actual (o uno nuevo si no hay)."""
    return _trace_id.get() or str(uuid4())
