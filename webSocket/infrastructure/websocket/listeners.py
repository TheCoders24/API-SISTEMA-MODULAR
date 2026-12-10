<<<<<<< HEAD
from ..database.postgres_connection import get_db_connection
class PostgreSQLListener:
    async def start(self):
        conn = await get_db_connection()
        await conn.add_listener("data_changes", self._handle_event)
=======
"""Listener de mensajes sobre SQL Server.

SQL Server no ofrece ``LISTEN/NOTIFY``; los mensajes pendientes se consultan
en ``dbo.message_queue``. Se mantiene la interfaz ``start()`` por compatibilidad.
"""

import logging
from typing import List, Dict, Any

from ..database.sqlserver_manager import sqlserver_manager

logger = logging.getLogger(__name__)


class MessageQueueListener:
    """Consultor de mensajes pendientes (sin suscripción push)."""

    def __init__(self):
        self._running = False

    async def start(self) -> None:
        self._running = True
        logger.info("MessageQueueListener iniciado (sondeo de dbo.message_queue)")

    async def stop(self) -> None:
        self._running = False
        logger.info("MessageQueueListener detenido")

    async def poll_pending(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Devuelve hasta ``limit`` mensajes pendientes ordenados por prioridad."""
        if not self._running:
            await self.start()

        async with sqlserver_manager.get_connection() as conn:
            return await conn.fetch(
                """
                SELECT
                    message_id, channel, user_id, message_type, payload,
                    priority, status, created_at, scheduled_for
                FROM dbo.message_queue
                WHERE status = 'pending'
                  AND (expires_at IS NULL OR expires_at > SYSDATETIME())
                  AND (scheduled_for IS NULL OR scheduled_for <= SYSDATETIME())
                ORDER BY priority DESC, created_at ASC
                OFFSET 0 ROWS FETCH NEXT :limit ROWS ONLY
                """,
                {"limit": limit},
            )


message_queue_listener = MessageQueueListener()
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
