"""DTOs de reportes (Pydantic v2)."""

from __future__ import annotations

from datetime import datetime
from typing import List

from pydantic import BaseModel, Field, model_validator


class GenerarReporteDTO(BaseModel):
    """Solicitud de generación de reporte."""

    nombre: str = Field(..., min_length=1, max_length=100)
    tipo: str = Field(..., pattern="^(ventas|productos|inventario)$")
    fecha_inicio: datetime
    fecha_fin: datetime

    @model_validator(mode="after")
    def validar_rango(self) -> "GenerarReporteDTO":
        """La fecha de inicio no puede ser posterior al fin."""
        if self.fecha_inicio > self.fecha_fin:
            raise ValueError("fecha_inicio no puede ser mayor que fecha_fin")
        return self


class FilaDTO(BaseModel):
    etiqueta: str
    valor: float
    cantidad: int


class ReporteOut(BaseModel):
    id: int
    nombre: str
    tipo: str
    descripcion: str
    fecha_creacion: datetime
    estado: str
    filas: List[FilaDTO] = []
