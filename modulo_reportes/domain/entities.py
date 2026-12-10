"""Entidades de dominio de reportes (sin SQLAlchemy ni FastAPI)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List


@dataclass(frozen=True)
class Reporte:
    """Reporte generado o disponible en el catálogo."""

    id: int
    nombre: str
    tipo: str
    descripcion: str
    fecha_creacion: datetime
    estado: str = "Completado"
    filas: List[dict] | None = None


@dataclass(frozen=True)
class FilaReporte:
    """Fila de datos agregados de un reporte."""

    etiqueta: str
    valor: float
    cantidad: int
