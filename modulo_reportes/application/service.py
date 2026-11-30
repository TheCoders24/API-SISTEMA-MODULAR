"""Servicios de aplicación de reportes."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import List

try:
    from ...shared.domain.exceptions import EntityNotFoundError
except ImportError:
    from shared.domain.exceptions import EntityNotFoundError

from ..domain.entities import Reporte
from ..domain.repositories import ReporteRepository

logger: logging.Logger = logging.getLogger(__name__)


class ReporteService:
    """Orquesta la generación y consulta de reportes."""

    def __init__(self, repositorio: ReporteRepository) -> None:
        self.repositorio = repositorio

    async def listar(self, skip: int, limit: int) -> List[Reporte]:
        """Devuelve el catálogo paginado."""
        return await self.repositorio.listar(skip, limit)

    async def obtener(self, reporte_id: int) -> Reporte:
        """Devuelve un reporte o lanza 404 de dominio."""
        reporte: Reporte | None = await self.repositorio.obtener(reporte_id)
        if reporte is None:
            raise EntityNotFoundError("Reporte", reporte_id)
        return reporte

    async def generar(
        self,
        nombre: str,
        tipo: str,
        inicio: datetime,
        fin: datetime,
    ) -> Reporte:
        """Genera un reporte con datos reales agregados de SQL Server."""
        if tipo == "ventas":
            filas = await self.repositorio.ventas_por_fecha(inicio, fin)
        elif tipo == "productos":
            filas = await self.repositorio.productos_mas_vendidos(inicio, fin)
        else:
            filas = await self.repositorio.stock_actual()

        descripcion: str = (
            f"Reporte {tipo} generado entre {inicio.date()} y {fin.date()}"
        )
        nuevo = Reporte(
            id=0,
            nombre=nombre,
            tipo=tipo,
            descripcion=descripcion,
            fecha_creacion=datetime.utcnow(),
            estado="Completado",
            filas=[fila.__dict__ for fila in filas],
        )
        identificador: int = await self.repositorio.guardar(nuevo)
        # dataclass frozen: se reconstruye con el ID real de SQL Server.
        return Reporte(
            id=identificador,
            nombre=nuevo.nombre,
            tipo=nuevo.tipo,
            descripcion=nuevo.descripcion,
            fecha_creacion=nuevo.fecha_creacion,
            estado=nuevo.estado,
            filas=nuevo.filas,
        )
