"""Interfaz del repositorio de reportes (Dependency Inversion)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional

from .entities import FilaReporte, Reporte


class ReporteRepository(ABC):
    """Contrato de persistencia; la infraestructura lo implementa."""

    @abstractmethod
    async def listar(self, skip: int, limit: int) -> List[Reporte]:
        """Catálogo paginado de reportes."""

    @abstractmethod
    async def obtener(self, reporte_id: int) -> Optional[Reporte]:
        """Detalle de un reporte o None."""

    @abstractmethod
    async def guardar(self, reporte: Reporte) -> int:
        """Persiste un reporte generado y devuelve su ID real."""

    @abstractmethod
    async def ventas_por_fecha(
        self, inicio: datetime, fin: datetime
    ) -> List[FilaReporte]:
        """Agregación de ventas por día dentro del rango."""

    @abstractmethod
    async def productos_mas_vendidos(
        self, inicio: datetime, fin: datetime
    ) -> List[FilaReporte]:
        """Top de productos por cantidad vendida."""

    @abstractmethod
    async def stock_actual(self) -> List[FilaReporte]:
        """Stock agrupado por producto."""
