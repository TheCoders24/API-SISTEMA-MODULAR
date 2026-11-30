"""Repositorio SQLAlchemy async de reportes (TAREA 5).

SUPOSICIONES del esquema (coherentes con database/models.py):
- `ventas(id, fecha, total)` y `detalle_ventas(venta_id, producto_id, cantidad, precio)`
- `productos(id, nombre, stock, precio)`
Se usan agregaciones con SQL parametrizado.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from ..domain.entities import FilaReporte, Reporte
from ..domain.repositories import ReporteRepository

logger: logging.Logger = logging.getLogger(__name__)


class SQLReporteRepository(ReporteRepository):
    """Implementación concreta sobre SQL Server."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def listar(self, skip: int, limit: int) -> List[Reporte]:
        """Catálogo real desde SQL Server (paginado)."""
        sql = sa.text(
            """
            SELECT id, nombre, tipo, ISNULL(descripcion, N'') AS descripcion,
                   fecha_creacion, estado
            FROM dbo.reportes_generados
            ORDER BY id DESC
            OFFSET :skip ROWS FETCH NEXT :limit ROWS ONLY
            """
        )
        filas = await self.session.execute(sql, {"skip": skip, "limit": limit})
        return [
            Reporte(
                id=int(f.id),
                nombre=f.nombre,
                tipo=f.tipo,
                descripcion=f.descripcion,
                fecha_creacion=f.fecha_creacion,
                estado=f.estado,
            )
            for f in filas.mappings().all()
        ]

    async def obtener(self, reporte_id: int) -> Optional[Reporte]:
        """Busca en SQL Server; None si no existe."""
        sql = sa.text(
            """
            SELECT id, nombre, tipo, ISNULL(descripcion, N'') AS descripcion,
                   fecha_creacion, estado
            FROM dbo.reportes_generados WHERE id = :id
            """
        )
        fila = (await self.session.execute(sql, {"id": reporte_id})).mappings().first()
        if fila is None:
            return None
        return Reporte(
            id=int(fila.id),
            nombre=fila.nombre,
            tipo=fila.tipo,
            descripcion=fila.descripcion,
            fecha_creacion=fila.fecha_creacion,
            estado=fila.estado,
        )

    async def guardar(self, reporte: Reporte) -> int:
        """Inserta el reporte y devuelve el ID generado por SQL Server."""
        sql = sa.text(
            """
            INSERT INTO dbo.reportes_generados (nombre, tipo, descripcion, estado)
            OUTPUT INSERTED.id
            VALUES (:nombre, :tipo, :descripcion, :estado)
            """
        )
        try:
            resultado = await self.session.execute(
                sql,
                {
                    "nombre": reporte.nombre,
                    "tipo": reporte.tipo,
                    "descripcion": reporte.descripcion,
                    "estado": reporte.estado,
                },
            )
            await self.session.commit()
            return int(resultado.scalar_one())
        except Exception:
            await self.session.rollback()
            logger.exception("Error al guardar reporte generado")
            raise

    async def ventas_por_fecha(
        self, inicio: datetime, fin: datetime
    ) -> List[FilaReporte]:
        """Suma de ventas por día (CAST a date para agrupar)."""
        sql = sa.text(
            """
            SELECT CAST(fecha AS date) AS dia,
                   ISNULL(SUM(total), 0) AS total,
                   COUNT(*) AS cantidad
            FROM dbo.ventas
            WHERE fecha >= :inicio AND fecha <= :fin
            GROUP BY CAST(fecha AS date)
            ORDER BY dia
            """
        )
        filas = await self.session.execute(sql, {"inicio": inicio, "fin": fin})
        return [
            FilaReporte(str(fila.dia), float(fila.total), int(fila.cantidad))
            for fila in filas.mappings().all()
        ]

    async def productos_mas_vendidos(
        self, inicio: datetime, fin: datetime
    ) -> List[FilaReporte]:
        """Top 20 productos por cantidad vendida en el rango."""
        sql = sa.text(
            """
            SELECT TOP (20) p.nombre AS etiqueta,
                   ISNULL(SUM(d.cantidad * d.precio), 0) AS valor,
                   ISNULL(SUM(d.cantidad), 0) AS cantidad
            FROM dbo.detalle_ventas d
            INNER JOIN dbo.ventas v ON v.id = d.venta_id
            INNER JOIN dbo.productos p ON p.id = d.producto_id
            WHERE v.fecha >= :inicio AND v.fecha <= :fin
            GROUP BY p.nombre
            ORDER BY cantidad DESC
            """
        )
        filas = await self.session.execute(sql, {"inicio": inicio, "fin": fin})
        return [
            FilaReporte(fila.etiqueta, float(fila.valor), int(fila.cantidad))
            for fila in filas.mappings().all()
        ]

    async def stock_actual(self) -> List[FilaReporte]:
        """Stock y valoración actual por producto."""
        sql = sa.text(
            """
            SELECT nombre AS etiqueta,
                   ISNULL(stock * precio, 0) AS valor,
                   ISNULL(stock, 0) AS cantidad
            FROM dbo.productos
            ORDER BY nombre
            """
        )
        filas = await self.session.execute(sql)
        return [
            FilaReporte(fila.etiqueta, float(fila.valor), int(fila.cantidad))
            for fila in filas.mappings().all()
        ]
