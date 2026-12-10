<<<<<<< HEAD
from collections import defaultdict
from fastapi import WebSocket
from typing import Dict, List, Set
import asyncio
import logging
from datetime import datetime
import json
from ..database.postgres_manager import postgres_manager

logger = logging.getLogger(__name__)

=======
import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Union

from fastapi import WebSocket

from ..database.sqlserver_manager import sqlserver_manager

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    """Fecha UTC naive, equivalente al antiguo ``datetime.now(timezone.utc).replace(tzinfo=None)``."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
class WebSocketManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = defaultdict(list)
        self.connection_metadata: Dict[WebSocket, dict] = {}
        self.channel_subscriptions: Dict[str, Set[WebSocket]] = defaultdict(set)
<<<<<<< HEAD
    
    async def connect(self, websocket: WebSocket, channel: str, metadata: dict = None):
        """Add connection to channel with metadata and log to PostgreSQL"""
        self.active_connections[channel].append(websocket)
        self.channel_subscriptions[channel].add(websocket)
        
        connection_data = {
            'channel': channel,
            'connected_at': datetime.now(),
            'last_activity': datetime.now(),
            **(metadata or {})
        }
        self.connection_metadata[websocket] = connection_data
        
        # Log connection to PostgreSQL
        try:
            async with postgres_manager.get_connection() as conn:
                await conn.execute('''
                    INSERT INTO connection_metrics 
                    (connection_id, user_id, channel, event_type, success)
                    VALUES ($1, $2, $3, $4, $5)
                ''', str(id(websocket)), metadata.get('user_id') if metadata else None, 
                   channel, 'connect', True)
        except Exception as e:
            logger.error(f"Error logging connection: {e}")
        
        logger.info(f"Client connected to channel: {channel}")
    
    async def disconnect(self, websocket: WebSocket, channel: str = None):
        """Remove connection from channel and log to PostgreSQL"""
        if not channel:
            metadata = self.connection_metadata.get(websocket, {})
            channel = metadata.get('channel')
        
        if channel and channel in self.active_connections:
            if websocket in self.active_connections[channel]:
                self.active_connections[channel].remove(websocket)
            
            if websocket in self.channel_subscriptions[channel]:
                self.channel_subscriptions[channel].remove(websocket)
            
            # Clean empty channels
            if not self.active_connections[channel]:
                del self.active_connections[channel]
                del self.channel_subscriptions[channel]
        
        # Log disconnection to PostgreSQL
        metadata = self.connection_metadata.get(websocket, {})
        try:
            async with postgres_manager.get_connection() as conn:
                duration = (datetime.now() - metadata.get('connected_at', datetime.now())).total_seconds() * 1000
                await conn.execute('''
                    INSERT INTO connection_metrics 
                    (connection_id, user_id, channel, event_type, success, duration_ms)
                    VALUES ($1, $2, $3, $4, $5, $6)
                ''', str(id(websocket)), metadata.get('user_id'), channel, 'disconnect', True, int(duration))
        except Exception as e:
            logger.error(f"Error logging disconnection: {e}")
        
        if websocket in self.connection_metadata:
            del self.connection_metadata[websocket]
    
    async def broadcast(self, channel: str, message: dict):
        """Send message to all connections in a channel with delivery tracking"""
        if channel not in self.channel_subscriptions:
            return
        
        message_id = f"msg_{datetime.now().timestamp()}_{channel}"
        message_with_id = {
            **message,
            "message_id": message_id,
            "timestamp": datetime.now().isoformat()
        }
        
        disconnected = []
        successful_deliveries = 0
        
        for ws in list(self.channel_subscriptions[channel]):
            try:
                await ws.send_json(message_with_id)
                self.connection_metadata[ws]['last_activity'] = datetime.now()
                successful_deliveries += 1
            except Exception as e:
                logger.error(f"Error sending message: {e}")
                disconnected.append(ws)
        
        # Log message delivery to PostgreSQL
        try:
            async with postgres_manager.get_connection() as conn:
                await conn.execute('''
                    INSERT INTO message_queue 
                    (message_id, channel, message_type, payload, status, delivered_at)
                    VALUES ($1, $2, $3, $4, $5, $6)
                ''', message_id, channel, message.get('type', 'unknown'), 
                   json.dumps(message), 'delivered', datetime.now())
        except Exception as e:
            logger.error(f"Error logging message: {e}")
        
        # Clean up disconnected clients
        for ws in disconnected:
            await self.disconnect(ws, channel)
    
    async def send_to_user(self, user_id: str, message: dict):
        """Send message to specific user across all their connections"""
        user_channel = f"user_{user_id}"
        await self.broadcast(user_channel, message)
    
    async def subscribe(self, websocket: WebSocket, channel: str):
        """Subscribe connection to additional channel"""
        self.channel_subscriptions[channel].add(websocket)
    
    async def unsubscribe(self, websocket: WebSocket, channel: str):
        """Unsubscribe connection from channel"""
        if channel in self.channel_subscriptions:
            self.channel_subscriptions[channel].discard(websocket)
    
    def get_connection_stats(self) -> dict:
        """Get connection statistics"""
        return {
            'total_connections': sum(len(conns) for conns in self.active_connections.values()),
            'total_channels': len(self.active_connections),
            'channels': {chan: len(conns) for chan, conns in self.active_connections.items()}
        }

# Global instance
ws_manager = WebSocketManager()
=======

    @staticmethod
    def _normalize_metadata(metadata: Optional[Union[dict, str]]) -> dict:
        """Acepta un dict, un ``user_id`` como string o ``None``."""
        if isinstance(metadata, dict):
            return dict(metadata)
        if isinstance(metadata, str):
            return {"user_id": metadata}
        if metadata is None:
            return {}
        return {"user_id": str(metadata)}

    async def connect(
        self, websocket: WebSocket, channel: str, metadata: Optional[Union[dict, str]] = None
    ):
        """Añade la conexión a un canal y registra el evento en SQL Server."""
        self.active_connections[channel].append(websocket)
        self.channel_subscriptions[channel].add(websocket)

        meta = self._normalize_metadata(metadata)
        connection_data = {
            "channel": channel,
            "connected_at": utc_now(),
            "last_activity": utc_now(),
            **meta,
        }
        self.connection_metadata[websocket] = connection_data

        try:
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.connection_metrics
                        (connection_id, user_id, channel, event_type, success, timestamp)
                    VALUES
                        (:connection_id, :user_id, :channel, :event_type, :success, SYSDATETIME())
                    """,
                    {
                        "connection_id": str(id(websocket)),
                        "user_id": meta.get("user_id"),
                        "channel": channel,
                        "event_type": "connect",
                        "success": True,
                    },
                )
        except Exception as e:
            logger.error("Error registrando conexión: %s", e)

        logger.info("Cliente conectado al canal: %s", channel)

    async def disconnect(self, websocket: WebSocket, channel: Optional[str] = None):
        """Elimina la conexión del canal y registra el evento en SQL Server."""
        metadata = self.connection_metadata.get(websocket, {})
        if not channel:
            channel = metadata.get("channel")

        if channel and channel in self.active_connections:
            if websocket in self.active_connections[channel]:
                self.active_connections[channel].remove(websocket)

            if websocket in self.channel_subscriptions.get(channel, set()):
                self.channel_subscriptions[channel].discard(websocket)

            if not self.active_connections[channel]:
                self.active_connections.pop(channel, None)
                self.channel_subscriptions.pop(channel, None)

        try:
            connected_at = metadata.get("connected_at", utc_now())
            duration = (utc_now() - connected_at).total_seconds() * 1000
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.connection_metrics
                        (connection_id, user_id, channel, event_type, success,
                         duration_ms, timestamp)
                    VALUES
                        (:connection_id, :user_id, :channel, :event_type, :success,
                         :duration_ms, SYSDATETIME())
                    """,
                    {
                        "connection_id": str(id(websocket)),
                        "user_id": metadata.get("user_id"),
                        "channel": channel,
                        "event_type": "disconnect",
                        "success": True,
                        "duration_ms": int(duration),
                    },
                )
        except Exception as e:
            logger.error("Error registrando desconexión: %s", e)

        self.connection_metadata.pop(websocket, None)

    async def broadcast(self, channel: str, message: dict):
        """Envía un mensaje a todos los suscriptores y registra la entrega."""
        if channel not in self.channel_subscriptions:
            return

        message_id = f"msg_{utc_now().timestamp()}_{channel}"
        message_with_id = {
            **message,
            "message_id": message_id,
            "timestamp": utc_now().isoformat(),
        }

        disconnected = []

        for ws in list(self.channel_subscriptions[channel]):
            try:
                await ws.send_json(message_with_id)
                if ws in self.connection_metadata:
                    self.connection_metadata[ws]["last_activity"] = utc_now()
            except Exception as e:
                logger.error("Error enviando mensaje: %s", e)
                disconnected.append(ws)

        try:
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.message_queue
                        (message_id, channel, message_type, payload, priority, status,
                         created_at, scheduled_for, delivered_at)
                    VALUES
                        (:message_id, :channel, :message_type, :payload, :priority,
                         :status, SYSDATETIME(), SYSDATETIME(), SYSDATETIME())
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
            logger.error("Error registrando mensaje: %s", e)

        for ws in disconnected:
            await self.disconnect(ws, channel)

    async def send_to_user(self, user_id: str, message: dict):
        """Envía un mensaje a un usuario a través de su canal."""
        await self.broadcast(f"user_{user_id}", message)

    async def subscribe(self, websocket: WebSocket, channel: str):
        """Suscribe la conexión a un canal adicional."""
        self.channel_subscriptions[channel].add(websocket)

    async def unsubscribe(self, websocket: WebSocket, channel: str):
        """Cancela la suscripción de la conexión a un canal."""
        if channel in self.channel_subscriptions:
            self.channel_subscriptions[channel].discard(websocket)

    def get_connection_stats(self) -> dict:
        """Estadísticas de las conexiones en memoria."""
        return {
            "total_connections": sum(len(conns) for conns in self.active_connections.values()),
            "total_channels": len(self.active_connections),
            "channels": {chan: len(conns) for chan, conns in self.active_connections.items()},
        }


# Instancia global
ws_manager = WebSocketManager()
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
