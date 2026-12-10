"""Rutas HTTP del módulo reportes (TAREA 5)."""

from __future__ import annotations

import csv
import io
from typing import List

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

try:  # importado como subpaquete del proyecto
    from ...database.session import get_db
    from ...Login.auth import get_current_active_user
except ImportError:  # importado como paquete de primer nivel
    from database.session import get_db
    from Login.auth import get_current_active_user

from ..application.dto import GenerarReporteDTO, ReporteOut
from ..application.service import ReporteService
from ..infrastructure.repository import SQLReporteRepository

router = APIRouter(prefix="/reportes", tags=["reportes"])


def get_service(db: AsyncSession = Depends(get_db)) -> ReporteService:
    """Inyección de dependencias del caso de uso."""
    return ReporteService(SQLReporteRepository(db))


@router.get("", response_model=List[ReporteOut])
async def listar_reportes(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    _: dict = Depends(get_current_active_user),
    service: ReporteService = Depends(get_service),
) -> list:
    """Lista el catálogo de reportes disponibles (paginado)."""
    reportes = await service.listar(skip, limit)
    return [
        ReporteOut(
            id=r.id,
            nombre=r.nombre,
            tipo=r.tipo,
            descripcion=r.descripcion,
            fecha_creacion=r.fecha_creacion,
            estado=r.estado,
        )
        for r in reportes
    ]


@router.get("/{reporte_id}", response_model=ReporteOut)
async def obtener_reporte(
    reporte_id: int,
    _: dict = Depends(get_current_active_user),
    service: ReporteService = Depends(get_service),
) -> ReporteOut:
    """Detalle de un reporte; 404 si no existe (handler RFC 7807)."""
    r = await service.obtener(reporte_id)
    return ReporteOut(
        id=r.id,
        nombre=r.nombre,
        tipo=r.tipo,
        descripcion=r.descripcion,
        fecha_creacion=r.fecha_creacion,
        estado=r.estado,
        filas=r.filas or [],
    )


@router.post("/generar", response_model=ReporteOut, status_code=status.HTTP_201_CREATED)
async def generar_reporte(
    datos: GenerarReporteDTO,
    _: dict = Depends(get_current_active_user),
    service: ReporteService = Depends(get_service),
) -> ReporteOut:
    """Genera un reporte con datos reales; fechas inválidas -> 422."""
    r = await service.generar(
        datos.nombre, datos.tipo, datos.fecha_inicio, datos.fecha_fin
    )
    return ReporteOut(
        id=r.id,
        nombre=r.nombre,
        tipo=r.tipo,
        descripcion=r.descripcion,
        fecha_creacion=r.fecha_creacion,
        estado=r.estado,
        filas=r.filas or [],
    )


@router.get("/{reporte_id}/export")
async def exportar_reporte(
    reporte_id: int,
    formato: str = Query("csv", pattern="^(csv|excel|pdf)$"),
    _: dict = Depends(get_current_active_user),
    service: ReporteService = Depends(get_service),
) -> StreamingResponse:
    """Exporta en CSV (stdlib, sin dependencias externas)."""
    if formato != "csv":
        # Excel/PDF requieren openpyxl/reportlab: se documenta y se rechaza
        # explícitamente en lugar de inventar un archivo vacío.
        from fastapi import HTTPException

        raise HTTPException(
            status_code=422,
            detail=f"El formato '{formato}' requiere una dependencia adicional; use CSV",
        )

    reporte = await service.obtener(reporte_id)
    buffer = io.StringIO()
    escritor = csv.writer(buffer)
    escritor.writerow(["etiqueta", "valor", "cantidad"])
    for fila in reporte.filas or []:
        escritor.writerow([fila["etiqueta"], fila["valor"], fila["cantidad"]])
    buffer.seek(0)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="reporte_{reporte_id}.csv"'
        },
    )
