"""Alertas persistidas en SQL Server (dbo.security_alerts)."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import sqlalchemy as sa

from ....database.session import async_session
from ...domain.entities.Alertas import (
    Alerta,
    EstadisticasAlertas,
    TipoAlerta,
    SeveridadAlerta,
)
from ...domain.repositories.alertas_repository import AlertasRepository


def _tipo(valor: Optional[str]) -> TipoAlerta:
    try:
        return TipoAlerta((valor or "advertencia").lower())
    except ValueError:
        return TipoAlerta.ADVERTENCIA


def _severidad(valor: Optional[str]) -> SeveridadAlerta:
    try:
        return SeveridadAlerta((valor or "media").lower())
    except ValueError:
        return SeveridadAlerta.MEDIA


class AlertasRepositoryImpl(AlertasRepository):
    async def _todos(self, sql: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        async with async_session() as session:
            result = await session.execute(sa.text(sql), params or {})
            return [dict(row) for row in result.mappings()]

    @staticmethod
    def _entidad(fila: Dict[str, Any]) -> Alerta:
        meta = fila.get("metadata") or {}
        if isinstance(meta, str):
            import json
            try:
                meta = json.loads(meta)
            except ValueError:
                meta = {}
        return Alerta(
            id=f"alerta_{fila['id']}",
            tipo=_tipo(meta.get("tipo")),
            titulo=fila.get("description") or fila.get("alert_type") or "Alerta",
            descripcion=fila.get("alert_type") or "",
            metrica_id=meta.get("metrica_id", ""),
            severidad=_severidad(fila.get("severity")),
            fecha_deteccion=fila.get("created_at") or datetime.now(timezone.utc).replace(tzinfo=None),
            accion_recomendada=meta.get("accion_recomendada"),
            resuelta=bool(fila.get("is_resolved")),
        )

    async def obtener_alertas_activas(
        self,
        severidad: Optional[SeveridadAlerta] = None,
        tipo: Optional[TipoAlerta] = None,
    ) -> List[Alerta]:
        filas = await self._todos(
            """
            SELECT id, alert_type, severity, description, metadata,
                   is_resolved, created_at
            FROM dbo.security_alerts
            WHERE is_resolved = 0
            ORDER BY created_at DESC
            """
        )
        alertas = [self._entidad(f) for f in filas]

        # Alertas en vivo por stock bajo (no requieren persistencia).
        stock = await self._todos(
            """
            SELECT id, nombre, stock FROM dbo.productos
            WHERE stock < stock_minimo ORDER BY stock ASC
            """
        )
        for p in stock:
            alertas.append(
                Alerta(
                    id=f"alerta-stock-{p['id']}",
                    tipo=TipoAlerta.ADVERTENCIA,
                    titulo=f"Stock bajo: {p['nombre']}",
                    descripcion=f"Quedan {int(p['stock'])} unidades",
                    metrica_id="stock_bajo",
                    severidad=SeveridadAlerta.ALTA if p["stock"] < 5 else SeveridadAlerta.MEDIA,
                    fecha_deteccion=datetime.now(timezone.utc).replace(tzinfo=None),
                    accion_recomendada="Realizar pedido al proveedor",
                )
            )

        if severidad:
            alertas = [a for a in alertas if a.severidad == severidad]
        if tipo:
            alertas = [a for a in alertas if a.tipo == tipo]
        return alertas

    async def obtener_alerta_por_id(self, alerta_id: str) -> Optional[Alerta]:
        try:
            id_num = int(str(alerta_id).replace("alerta_", "").split("-")[0])
        except ValueError:
            return None
        filas = await self._todos(
            """
            SELECT id, alert_type, severity, description, metadata,
                   is_resolved, created_at
            FROM dbo.security_alerts WHERE id = :id
            """,
            {"id": id_num},
        )
        return self._entidad(filas[0]) if filas else None

    async def crear_alerta(
        self,
        tipo: TipoAlerta,
        titulo: str,
        descripcion: str,
        metrica_id: str,
        severidad: SeveridadAlerta,
        accion_recomendada: Optional[str] = None,
    ) -> Alerta:
        import json

        metadata = json.dumps(
            {
                "tipo": tipo.value,
                "metrica_id": metrica_id,
                "accion_recomendada": accion_recomendada,
            }
        )
        async with async_session() as session:
            result = await session.execute(
                sa.text(
                    """
                    SET NOCOUNT ON;
                    DECLARE @Inserted TABLE (id BIGINT);
                    INSERT INTO dbo.security_alerts
                        (alert_type, severity, description, metadata, is_resolved)
                    OUTPUT INSERTED.id INTO @Inserted
                    VALUES (:alert_type, :severity, :description, :metadata, 0);
                    SELECT id FROM @Inserted;
                    """
                ),
                {
                    "alert_type": titulo[:100],
                    "severity": severidad.value,
                    "description": descripcion[:500],
                    "metadata": metadata,
                },
            )
            nuevo_id = result.scalar_one()
            await session.commit()

        return Alerta(
            id=f"alerta_{nuevo_id}",
            tipo=tipo,
            titulo=titulo,
            descripcion=descripcion,
            metrica_id=metrica_id,
            severidad=severidad,
            fecha_deteccion=datetime.now(timezone.utc).replace(tzinfo=None),
            accion_recomendada=accion_recomendada,
        )

    async def resolver_alerta(self, alerta_id: str) -> Alerta:
        alerta = await self.obtener_alerta_por_id(alerta_id)
        if not alerta:
            raise ValueError(f"Alerta con ID {alerta_id} no encontrada")
        id_num = int(alerta.id.replace("alerta_", ""))
        async with async_session() as session:
            await session.execute(
                sa.text(
                    "UPDATE dbo.security_alerts SET is_resolved = 1 WHERE id = :id"
                ),
                {"id": id_num},
            )
            await session.commit()
        alerta.resuelta = True
        return alerta

    async def obtener_estadisticas(self) -> EstadisticasAlertas:
        filas = await self._todos(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN is_resolved = 0 THEN 1 ELSE 0 END) AS activas,
                SUM(CASE WHEN is_resolved = 1 THEN 1 ELSE 0 END) AS resueltas,
                severity
            FROM dbo.security_alerts
            GROUP BY severity
            """
        )
        total = sum(int(f.get("total") or 0) for f in filas)
        activas = sum(int(f.get("activas") or 0) for f in filas)
        resueltas = sum(int(f.get("resueltas") or 0) for f in filas)
        por_severidad = {
            s.value: sum(int(f.get("total") or 0) for f in filas if f.get("severity") == s.value)
            for s in SeveridadAlerta
        }
        return EstadisticasAlertas(
            total=total,
            activas=activas,
            resueltas=resueltas,
            por_severidad=por_severidad,
            por_tipo={t.value: 0 for t in TipoAlerta},
            ultima_actualizacion=datetime.now(timezone.utc).replace(tzinfo=None),
        )

    async def suscribir_notificaciones(self, callback):
        """No hay bus de eventos: las alertas se consultan en SQL Server."""
        return None
