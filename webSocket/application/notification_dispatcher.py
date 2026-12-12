"""Dispatcher de notificaciones en tiempo real.

Escucha eventos del sistema (ventas, stock bajo, auditoría, etc.) y los
publica automáticamente por WebSocket a los canales correspondientes.

Canales:
- ``ventas``: Nuevas ventas, stock bajo.
- ``auditoria``: Cambios en productos, usuarios, etc.
- ``alertas``: Alertas de seguridad y stock bajo.
- ``dashboard``: Resumen de métricas en tiempo real.
- ``usuario_{user_id}``: Notificaciones específicas de un usuario.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select

from ...core.config import settings
from ...core.metrics import DISPATCHER_DISABLED, DISPATCHER_POLLING, DISPATCHER_POLLING_DURATION
from ...database.session import async_session
from ...database.models import Venta as VentaModel, Producto as ProductoModel, Auditoria as AuditoriaModel
from ..infrastructure.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class NotificationDispatcher:
    """Dispatcher de notificaciones en tiempo real.

    Optimizado para evitar polling costoso cuando no hay clientes y para
    reducir consultas por ciclo.
    """

    def __init__(self, intervalo: float = 5.0):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._intervalo = intervalo
        self._last_venta_id: Optional[int] = None
        self._ultima_auditoria_id: Optional[int] = None
        self._alertas_stock: set[int] = set()

    async def start(self):
        """Inicia el dispatcher de notificaciones."""
        if self._running:
            return
        self._running = True
        DISPATCHER_DISABLED.labels(dispatcher="notification_dispatcher").set(
            0 if settings.DISPATCHER_POLLING_ENABLED else 1
        )
        if not settings.DISPATCHER_POLLING_ENABLED:
            logger.info("Notification dispatcher en modo event-driven (polling deshabilitado)")
            return
        await self._init_offsets()
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info("Notification dispatcher iniciado (polling legacy habilitado)")

    async def stop(self):
        """Detiene el dispatcher."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _init_offsets(self) -> None:
        """Inicializa offsets para no reenviar eventos históricos al reiniciar."""
        try:
            async with async_session() as session:
                venta_id = (
                    await session.execute(select(VentaModel.id).order_by(VentaModel.id.desc()).limit(1))
                ).scalar_one_or_none()
                auditoria_id = (
                    await session.execute(select(AuditoriaModel.id).order_by(AuditoriaModel.id.desc()).limit(1))
                ).scalar_one_or_none()
                self._last_venta_id = int(venta_id) if venta_id is not None else 0
                self._ultima_auditoria_id = int(auditoria_id) if auditoria_id is not None else 0
        except Exception as e:
            logger.warning("No se pudieron inicializar offsets del dispatcher: %s", e)
            self._last_venta_id = self._last_venta_id or 0
            self._ultima_auditoria_id = self._ultima_auditoria_id or 0

    async def _monitor_loop(self):
        """Bucle principal de monitoreo de eventos (fallback legacy)."""
        while self._running:
            t0 = time.perf_counter()
            try:
                if not settings.DISPATCHER_POLLING_ENABLED:
                    await asyncio.sleep(self._intervalo)
                    continue
                stats = ws_manager.get_connection_stats()
                if stats.get("total_connections", 0) > 0:
                    DISPATCHER_POLLING.labels(dispatcher="notification_dispatcher").inc()
                    await self._check_events()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error("Error en monitor de notificaciones: %s", e)
            finally:
                DISPATCHER_POLLING_DURATION.labels(dispatcher="notification_dispatcher").observe(
                    time.perf_counter() - t0
                )
            await asyncio.sleep(float(getattr(settings, "DISPATCHER_POLLING_INTERVAL", self._intervalo)))

    async def _check_events(self) -> None:
        """Ejecuta los checks con una sola sesión por ciclo."""
        async with async_session() as session:
            await self._check_new_sales(session)
            await self._check_low_stock(session)
            await self._check_new_audits(session)

    async def _check_new_sales(self, session) -> None:
        """Detecta nuevas ventas y envía notificación."""
        last_id = self._last_venta_id or 0
        result = await session.execute(
            select(VentaModel)
            .where(VentaModel.id > last_id)
            .order_by(VentaModel.id.asc())
            .limit(20)
        )
        ventas = result.scalars().all()
        for venta in ventas:
            self._last_venta_id = venta.id
            mensaje = {
                "type": "nueva_venta",
                "venta_id": venta.id,
                "total": float(venta.total),
                "fecha": venta.fecha.isoformat() if venta.fecha else None,
                "usuario_id": venta.usuario_id,
                "timestamp": utc_now().isoformat(),
            }
            await ws_manager.broadcast("ventas", mensaje)
            await ws_manager.broadcast("dashboard", mensaje)

    async def _check_low_stock(self, session) -> None:
        """Detecta productos con stock bajo y re-alerta solo tras recuperación."""
        resultado = await session.execute(
            select(ProductoModel.id, ProductoModel.nombre, ProductoModel.stock, ProductoModel.stock_minimo)
            .where(ProductoModel.activo == True)  # noqa: E712
            .where(ProductoModel.stock < ProductoModel.stock_minimo)
        )
        bajos = resultado.all()
        bajos_ids = {int(p.id) for p in bajos}

        # Limpiar alertas de productos que ya se recuperaron
        self._alertas_stock.intersection_update(bajos_ids)

        for p in bajos:
            pid = int(p.id)
            if pid in self._alertas_stock:
                continue
            self._alertas_stock.add(pid)
            mensaje = {
                "type": "stock_bajo",
                "producto_id": pid,
                "nombre": p.nombre,
                "stock": int(p.stock),
                "stock_minimo": int(p.stock_minimo),
                "timestamp": utc_now().isoformat(),
            }
            await ws_manager.broadcast("inventario", mensaje)
            await ws_manager.broadcast("alertas", mensaje)

    async def _check_new_audits(self, session) -> None:
        """Detecta nuevas auditorías y envía notificación."""
        last_id = self._ultima_auditoria_id or 0
        resultado = await session.execute(
            select(AuditoriaModel)
            .where(AuditoriaModel.id > last_id)
            .order_by(AuditoriaModel.id.asc())
            .limit(20)
        )
        auditorias = resultado.scalars().all()
        for auditoria in auditorias:
            self._ultima_auditoria_id = auditoria.id
            mensaje = {
                "type": "auditoria",
                "tabla": auditoria.tabla_afectada,
                "accion": auditoria.accion,
                "id_registro": auditoria.id_registro,
                "usuario_nombre": auditoria.usuario_nombre,
                "fecha": auditoria.fecha.isoformat() if auditoria.fecha else None,
                "detalles": auditoria.detalles,
                "timestamp": utc_now().isoformat(),
            }
            await ws_manager.broadcast("auditoria", mensaje)


# Instancia global
notification_dispatcher = NotificationDispatcher()


async def get_notification_dispatcher() -> NotificationDispatcher:
    """Dependency para obtener el dispatcher de notificaciones."""
    return notification_dispatcher
