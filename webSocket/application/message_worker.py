"""Worker que drena dbo.message_queue y publica en los canales WebSocket."""

import asyncio
import json
import logging

import sqlalchemy as sa

from ...database.session import async_session
from ..infrastructure.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


async def _publicar_lote() -> int:
    async with async_session() as session:
        resultado = await session.execute(
            sa.text(
                """
                SELECT TOP (100) id, message_id, channel, payload
                FROM dbo.message_queue
                WHERE status = N'pending' AND scheduled_for <= SYSUTCDATETIME()
                ORDER BY priority DESC, created_at ASC
                """
            )
        )
        filas = resultado.mappings().all()
        if not filas:
            return 0

        publicados = []
        for fila in filas:
            try:
                payload = json.loads(fila["payload"])
            except ValueError:
                payload = {"raw": fila["payload"]}
            await ws_manager.broadcast(fila["channel"], payload)
            publicados.append(fila["id"])

        if publicados:
            await session.execute(
                sa.text(
                    "UPDATE dbo.message_queue SET status = N'delivered', "
                    "delivered_at = SYSUTCDATETIME() "
                    "WHERE id IN :ids"
                ).bindparams(sa.bindparam("ids", expanding=True)),
                {"ids": publicados},
            )
            await session.commit()
        return len(publicados)


async def message_worker(intervalo: float = 1.0) -> None:
    while True:
        try:
            publicados = await _publicar_lote()
            if publicados:
                logger.debug("Mensajes WebSocket publicados: %s", publicados)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error drenando message_queue")
        await asyncio.sleep(intervalo)
