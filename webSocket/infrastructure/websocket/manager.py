"""Gestor de conexiones WebSocket mejorado.

Soporta múltiples canales, reconexión automática, heartbeat y publicación
de mensajes en tiempo real. Todo en memoria para máxima velocidad.
"""

import asyncio
import json
import logging
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Union

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from ....core.config import settings
from ....core.metrics import ws_connections_set, ws_event, ws_message_sent
from ..database.sqlserver_manager import sqlserver_manager

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    """Fecha UTC naive."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class WebSocketConnection:
    """Representa una conexión WebSocket individual con sus metadatos."""

    def __init__(self, websocket: WebSocket, channel: str, metadata: dict):
        self.websocket = websocket
        self.channel = channel
        self.metadata = metadata or {}
        self.user_id = metadata.get("user_id")
        self.connected_at = utc_now()
        self.last_activity = utc_now()
        self.message_count = 0
        self.is_alive = True

    def touch(self):
        """Actualiza la última actividad."""
        self.last_activity = utc_now()
        self.message_count += 1

    def to_dict(self) -> dict:
        return {
            "channel": self.channel,
            "user_id": self.user_id,
            "connected_at": self.connected_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "message_count": self.message_count,
            "is_alive": self.is_alive,
        }


class WebSocketManager:
    """Gestor de conexiones WebSocket.

    Características:
    - Múltiples canales independientes.
    - Rastreo de metadatos por conexión.
    - Heartbeat automático para detectar conexiones muertas.
    - Broadcast eficiente a canales.
    - Registro de métricas en SQL Server.
    - Limpieza automática de conexiones muertas.
    """

    def __init__(self):
        self.active_connections: Dict[str, List[WebSocketConnection]] = defaultdict(list)
        self.connection_metadata: Dict[WebSocket, WebSocketConnection] = {}
        self.channel_subscriptions: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._heartbeat_interval = float(getattr(settings, "WS_HEARTBEAT_INTERVAL", 30))
        self._heartbeat_timeout = float(getattr(settings, "WS_TIMEOUT", 60))
        self._max_connections = int(getattr(settings, "WS_MAX_CONNECTIONS", 1000))
        self._background_tasks: Set[asyncio.Task] = set()
        self.event_history: deque = deque(maxlen=200)

    # ------------------------------------------------------------------
    # Inicialización y ciclo de vida
    # ------------------------------------------------------------------

    async def start_heartbeat(self):
        """Inicia la tarea de heartbeat para detectar conexiones muertas."""
        if self._heartbeat_task is None or self._heartbeat_task.done():
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

    async def stop_heartbeat(self):
        """Detiene la tarea de heartbeat."""
        if self._heartbeat_task and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass

    async def _heartbeat_loop(self):
        """Bucle de heartbeat que detecta conexiones muertas."""
        while True:
            await asyncio.sleep(self._heartbeat_interval)
            await self._send_heartbeat_pings()
            await self._check_dead_connections()

    async def _send_heartbeat_pings(self):
        """Envía ping a todas las conexiones activas.

        No actualiza ``last_activity`` aquí: la actividad solo se refresca
        cuando el cliente responde (pong/mensajes), evitando ocultar clientes
        muertos.
        """
        stale: list[WebSocketConnection] = []
        for conns in list(self.active_connections.values()):
            for conn in list(conns):
                if not conn.is_alive:
                    stale.append(conn)
                    continue
                try:
                    await conn.websocket.send_json(
                        {
                            "type": "ping",
                            "timestamp": utc_now().isoformat(),
                        }
                    )
                except Exception as e:
                    logger.debug("Heartbeat fallido para %s: %s", conn.user_id, e)
                    stale.append(conn)
        for conn in stale:
            await self.disconnect(conn.websocket, conn.channel)

    def touch(self, websocket: WebSocket) -> None:
        """Actualiza la última actividad de una conexión (heartbeat/pong)."""
        connection = self.connection_metadata.get(websocket)
        if connection is not None:
            connection.last_activity = utc_now()

    async def _check_dead_connections(self):
        """Detecta y desconecta conexiones que no han respondido al heartbeat."""
        ahora = utc_now()
        dead_connections = []
        timeout = max(self._heartbeat_timeout, self._heartbeat_interval * 2)

        for connection in list(self.connection_metadata.values()):
            idle = (ahora - connection.last_activity).total_seconds()
            if idle > timeout:
                dead_connections.append(connection)

        for connection in dead_connections:
            logger.warning(
                "Conexión muerta detectada: %s (canal=%s)",
                connection.user_id,
                connection.channel,
            )
            await self.disconnect(connection.websocket, connection.channel)

    def _schedule_bg(self, coro) -> None:
        """Ejecuta una corrutina en background sin bloquear el hot path."""
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)

        def _done(t: asyncio.Task) -> None:
            self._background_tasks.discard(t)
            try:
                t.result()
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.debug("Tarea background WS falló: %s", e)

        task.add_done_callback(_done)

    async def _persist_connection_event(
        self,
        *,
        connection_id: str,
        user_id: Optional[str],
        channel: str,
        event_type: str,
        success: bool,
        duration_ms: Optional[int],
    ) -> None:
        try:
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.connection_metrics
                        (connection_id, user_id, channel, event_type, success,
                         duration_ms, timestamp)
                    VALUES
                        (:connection_id, :user_id, :channel, :event_type,
                         :success, :duration_ms, SYSDATETIME())
                    """,
                    {
                        "connection_id": connection_id,
                        "user_id": user_id,
                        "channel": channel,
                        "event_type": event_type,
                        "success": success,
                        "duration_ms": duration_ms,
                    },
                )
        except Exception as e:
            logger.debug("No se pudo persistir métrica de conexión: %s", e)

    async def _persist_broadcast(self, *, message_id: str, channel: str, message: dict) -> None:
        try:
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.message_queue
                        (message_id, channel, message_type, payload, priority,
                         status, created_at, scheduled_for, delivered_at)
                    VALUES
                        (:message_id, :channel, :message_type, :payload,
                         :priority, :status, SYSDATETIME(), SYSDATETIME(),
                         SYSDATETIME())
                    """,
                    {
                        "message_id": message_id,
                        "channel": channel,
                        "message_type": message.get("type", "unknown"),
                        "payload": json.dumps(message, ensure_ascii=False, default=str),
                        "priority": 0,
                        "status": "delivered",
                    },
                )
        except Exception as e:
            logger.debug("No se pudo persistir mensaje broadcast: %s", e)

    # ------------------------------------------------------------------
    # Conexión y desconexión
    # ------------------------------------------------------------------

    async def connect(
        self,
        websocket: WebSocket,
        channel: str,
        metadata: Optional[Union[dict, str]] = None,
    ):
        """Acepta una conexión WebSocket y la registra en un canal."""
        if websocket.application_state != WebSocketState.CONNECTED:
            await websocket.accept()

        if len(self.connection_metadata) >= self._max_connections:
            logger.warning("Límite de conexiones WS alcanzado (%s)", self._max_connections)
            try:
                await websocket.close(code=1013, reason="Capacidad máxima alcanzada")
            except Exception:
                pass
            return None

        meta = self._normalize_metadata(metadata)

        connection = WebSocketConnection(websocket, channel, meta)
        self.active_connections[channel].append(connection)
        self.channel_subscriptions[channel].add(websocket)
        self.connection_metadata[websocket] = connection

        self._schedule_bg(
            self._persist_connection_event(
                connection_id=str(id(websocket)),
                user_id=connection.user_id,
                channel=channel,
                event_type="connect",
                success=True,
                duration_ms=None,
            )
        )

        ws_connections_set(len(self.connection_metadata))
        ws_event("connect")
        logger.info("Cliente conectado al canal: %s (usuario=%s)", channel, connection.user_id)
        return connection

    async def disconnect(
        self,
        websocket: WebSocket,
        channel: Optional[str] = None,
    ):
        """Desconecta un WebSocket de un canal."""
        connection = self.connection_metadata.get(websocket)
        if not connection:
            return

        channel = channel or connection.channel

        if channel in self.active_connections:
            if connection in self.active_connections[channel]:
                self.active_connections[channel].remove(connection)

        if channel in self.channel_subscriptions:
            self.channel_subscriptions[channel].discard(websocket)

        if not self.active_connections.get(channel):
            self.active_connections.pop(channel, None)
            self.channel_subscriptions.pop(channel, None)

        self.connection_metadata.pop(websocket, None)

        self._schedule_bg(
            self._persist_connection_event(
                connection_id=str(id(websocket)),
                user_id=connection.user_id,
                channel=channel,
                event_type="disconnect",
                success=True,
                duration_ms=int(
                    (utc_now() - connection.connected_at).total_seconds() * 1000
                ),
            )
        )

        ws_connections_set(len(self.connection_metadata))
        ws_event("disconnect")
        logger.info("Cliente desconectado del canal: %s", channel)

    # ------------------------------------------------------------------
    # Envío de mensajes
    # ------------------------------------------------------------------

    async def broadcast(
        self,
        channel: str,
        message: dict,
    ):
        """Envía un mensaje a todos los suscriptores de un canal."""
        if channel not in self.channel_subscriptions:
            return 0

        message_id = f"msg_{utc_now().timestamp()}_{channel}"
        message_with_id = {
            **message,
            "message_id": message_id,
            "timestamp": utc_now().isoformat(),
        }

        targets = list(self.channel_subscriptions.get(channel, set()))
        if not targets:
            return 0

        async def _send_one(ws: WebSocket) -> tuple[WebSocket, bool]:
            try:
                await ws.send_json(message_with_id)
                conn = self.connection_metadata.get(ws)
                if conn:
                    conn.touch()
                return ws, True
            except Exception as e:
                logger.debug("Error enviando mensaje a %s: %s", channel, e)
                return ws, False

        results = await asyncio.gather(*(_send_one(ws) for ws in targets))
        disconnected = [ws for ws, ok in results if not ok]
        for _, ok in results:
            ws_message_sent(channel, ok)

        self._schedule_bg(
            self._persist_broadcast(
                message_id=message_id,
                channel=channel,
                message=message,
            )
        )

        for ws in disconnected:
            await self.disconnect(ws, channel)

        sent = sum(1 for _, ok in results if ok)
        if sent:
            ws_event("broadcast")
        event_record = {
            "id": message_id,
            "channel": channel,
            "type": message.get("type", "message"),
            "data": message.get("data", message),
            "sent": sent,
            "timestamp": utc_now().isoformat(),
        }
        try:
            self.event_history.appendleft(event_record)
        except Exception:
            pass
        # Persistencia best-effort (dev)
        try:
            async def _persist_ws_event():
                try:
                    async with sqlserver_manager.get_connection() as conn:
                        await conn.execute(
                            """
                            IF OBJECT_ID('dbo.ws_events', 'U') IS NOT NULL
                            INSERT INTO dbo.ws_events (event_id, channel, event_type, payload, sent_count, created_at)
                            VALUES (:event_id, :channel, :event_type, :payload, :sent_count, SYSDATETIME())
                            """,
                            {
                                "event_id": message_id,
                                "channel": channel,
                                "event_type": str(message.get("type", "message")),
                                "payload": json.dumps(event_record.get("data", {}), ensure_ascii=False, default=str),
                                "sent_count": int(sent),
                            },
                        )
                except Exception:
                    pass
            self._schedule_bg(_persist_ws_event())
        except Exception:
            pass
        return sent

    async def send_to_user(self, user_id: str, message: dict):
        """Envía un mensaje a un usuario específico en todos sus canales."""
        sent = 0
        for connection in list(self.connection_metadata.values()):
            if connection.user_id == user_id:
                try:
                    await connection.websocket.send_json(message_with_id := {
                        **message,
                        "message_id": f"msg_{utc_now().timestamp()}",
                        "timestamp": utc_now().isoformat(),
                    })
                    connection.touch()
                    sent += 1
                except Exception as e:
                    logger.error("Error enviando a usuario %s: %s", user_id, e)
                    await self.disconnect(connection.websocket, connection.channel)
        return sent

    async def subscribe(self, websocket: WebSocket, channel: str):
        """Suscribe una conexión a un canal adicional."""
        connection = self.connection_metadata.get(websocket)
        if connection is None:
            return
        if channel not in self.active_connections:
            self.active_connections[channel] = []
        if connection not in self.active_connections[channel]:
            self.active_connections[channel].append(connection)
        self.channel_subscriptions[channel].add(websocket)

    async def unsubscribe(self, websocket: WebSocket, channel: str):
        """Cancela la suscripción de una conexión a un canal."""
        connection = self.connection_metadata.get(websocket)
        if channel in self.channel_subscriptions:
            self.channel_subscriptions[channel].discard(websocket)
        if channel in self.active_connections:
            if connection is not None and connection in self.active_connections[channel]:
                self.active_connections[channel].remove(connection)
            else:
                self.active_connections[channel] = [
                    c for c in self.active_connections[channel] if c.websocket is not websocket
                ]
            if not self.active_connections[channel]:
                self.active_connections.pop(channel, None)
                self.channel_subscriptions.pop(channel, None)

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_metadata(metadata: Optional[Union[dict, str]]) -> dict:
        if isinstance(metadata, dict):
            return dict(metadata)
        if isinstance(metadata, str):
            return {"user_id": metadata}
        if metadata is None:
            return {}
        return {"user_id": str(metadata)}

    def get_connection_stats(self) -> dict:
        """Estadísticas de las conexiones en memoria."""
        total_connections = sum(len(conns) for conns in self.active_connections.values())
        channels_info = {}
        for channel, connections in self.active_connections.items():
            user_ids = set()
            for conn in connections:
                if conn.user_id:
                    user_ids.add(conn.user_id)
            channels_info[channel] = {
                "connections": len(connections),
                "unique_users": len(user_ids),
            }

        return {
            "total_connections": total_connections,
            "total_channels": len(self.active_connections),
            "channels": channels_info,
        }

    def get_connection_info(self, websocket: WebSocket) -> Optional[dict]:
        """Obtiene información de una conexión específica."""
        connection = self.connection_metadata.get(websocket)
        if not connection:
            return None
        return connection.to_dict()


# Instancia global
ws_manager = WebSocketManager()


async def get_websocket_manager() -> WebSocketManager:
    """Dependency para obtener el WebSocketManager."""
    return ws_manager
