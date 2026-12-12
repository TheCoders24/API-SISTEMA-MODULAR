import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..infrastructure.database.sqlserver_manager import sqlserver_manager
from ..infrastructure.websocket.manager import WebSocketManager, ws_manager

logger = logging.getLogger(__name__)

_PRIORITY_VALUES = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _priority_value(priority: Any) -> int:
    if isinstance(priority, str):
        return _PRIORITY_VALUES.get(priority.lower(), 1)
    try:
        return int(priority)
    except (TypeError, ValueError):
        return 1


class NotificationService:
    def __init__(self, websocket_manager: WebSocketManager):
        self.ws_manager = websocket_manager

    async def broadcast(self, message: Dict[str, Any], channel: str = "broadcast") -> int:
        """Encola y publica un broadcast al canal indicado."""
        return await self.ws_manager.broadcast(channel, message)

    async def send_to_user(self, user_id: str, message: Dict[str, Any]) -> None:
        """Persiste el mensaje en SQL Server y lo envía al canal del usuario."""
        message_id = f"msg_{utc_now().timestamp()}_{user_id}"
        message_with_id = {
            **message,
            "message_id": message_id,
            "delivery_status": "sent",
            "timestamp": utc_now().isoformat(),
        }

        try:
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.message_queue
                        (message_id, channel, user_id, message_type, payload,
                         priority, status, created_at, scheduled_for)
                    VALUES
                        (:message_id, :channel, :user_id, :message_type, :payload,
                         :priority, :status, SYSDATETIME(), SYSDATETIME())
                    """,
                    {
                        "message_id": message_id,
                        "channel": f"user_{user_id}",
                        "user_id": user_id,
                        "message_type": message.get("type", "notification"),
                        "payload": json.dumps(message, ensure_ascii=False, default=str),
                        "priority": _priority_value(message.get("priority", 0)),
                        "status": "pending",
                    },
                )

            await self.ws_manager.send_to_user(user_id, message_with_id)
            logger.info("Mensaje enviado al usuario %s: %s", user_id, message_id)

        except Exception as e:
            logger.error("Error enviando a usuario %s: %s", user_id, e)
            try:
                async with sqlserver_manager.get_connection() as conn:
                    await conn.execute(
                        """
                        UPDATE dbo.message_queue
                        SET status = 'failed', retry_count = retry_count + 1
                        WHERE message_id = :message_id
                        """,
                        {"message_id": message_id},
                    )
            except Exception as db_error:
                logger.error("Error actualizando el estado del mensaje: %s", db_error)
            raise

    async def send_to_admins(self, message: Dict[str, Any]) -> None:
        """Persiste y envía un mensaje al canal de administradores."""
        message_id = f"admin_msg_{utc_now().timestamp()}"
        message_with_id = {**message, "message_id": message_id, "timestamp": utc_now().isoformat()}

        try:
            async with sqlserver_manager.get_connection() as conn:
                await conn.execute(
                    """
                    INSERT INTO dbo.message_queue
                        (message_id, channel, message_type, payload, priority,
                         status, created_at, scheduled_for)
                    VALUES
                        (:message_id, :channel, :message_type, :payload, :priority,
                         :status, SYSDATETIME(), SYSDATETIME())
                    """,
                    {
                        "message_id": message_id,
                        "channel": "admin_dashboard",
                        "message_type": message.get("type", "admin_notification"),
                        "payload": json.dumps(message, ensure_ascii=False, default=str),
                        "priority": _priority_value(message.get("priority", 0)),
                        "status": "pending",
                    },
                )

            await self.ws_manager.broadcast("admin_dashboard", message_with_id)
            logger.info("Mensaje enviado a los administradores")

        except Exception as e:
            logger.error("Error enviando a administradores: %s", e)
            raise

    async def send_system_alert(self, alert_data) -> None:
        """Persiste una alerta y la distribuye según su prioridad."""
        message = {
            "type": "system_alert",
            "data": alert_data.model_dump(),
            "timestamp": utc_now().isoformat(),
        }
        alert_id = f"alert_{utc_now().timestamp()}"

        async with sqlserver_manager.get_connection() as conn:
            await conn.execute(
                """
                INSERT INTO dbo.message_queue
                    (message_id, channel, message_type, payload, priority, status,
                     expires_at, created_at, scheduled_for)
                VALUES
                    (:message_id, :channel, :message_type, :payload, :priority,
                     :status, :expires_at, SYSDATETIME(), SYSDATETIME())
                """,
                {
                    "message_id": alert_id,
                    "channel": "system_alerts",
                    "message_type": "system_alert",
                    "payload": json.dumps(alert_data.model_dump(), ensure_ascii=False, default=str),
                    "priority": _priority_value(alert_data.priority),
                    "status": "pending",
                    "expires_at": alert_data.expires_at,
                },
            )

        if alert_data.priority in ("high", "critical"):
            await self.send_to_admins(message)

        if alert_data.data and "affected_users" in alert_data.data:
            for user_id in alert_data.data["affected_users"]:
                await self.send_to_user(user_id, message)

    async def get_user_messages(
        self, user_id: str, limit: int = 50, offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Recupera el historial de mensajes de un usuario desde SQL Server."""
        try:
            async with sqlserver_manager.get_connection() as conn:
                return await conn.fetch(
                    """
                    SELECT message_id, message_type, payload, status, created_at, delivered_at
                    FROM dbo.message_queue
                    WHERE user_id = :user_id
                    ORDER BY created_at DESC
                    OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
                    """,
                    {"user_id": user_id, "offset": offset, "limit": limit},
                )
        except Exception as e:
            logger.error("Error recuperando mensajes del usuario: %s", e)
            return []

    async def cleanup_old_sessions(self) -> int:
        """Desactiva las sesiones expiradas y devuelve el número de filas."""
        try:
            async with sqlserver_manager.get_connection() as conn:
                affected = await conn.execute(
                    """
                    UPDATE dbo.user_sessions
                    SET is_active = 0
                    WHERE expires_at < SYSDATETIME() AND is_active = 1
                    """
                )
            logger.info("Se desactivaron %s sesiones expiradas", affected)
            return affected
        except Exception as e:
            logger.error("Error limpiando sesiones expiradas: %s", e)
            return 0


# Factory para inyección de dependencias
def get_notification_service() -> NotificationService:
    return NotificationService(ws_manager)
