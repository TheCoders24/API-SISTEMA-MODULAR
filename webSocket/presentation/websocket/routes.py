"""Endpoints WebSocket para tiempo real.

Incluye:
- Conexión WebSocket autenticada con token por subprotocolo o query param.
- Canales de notificaciones en tiempo real.
- Estadísticas de conexión.
- Envío de mensajes a usuarios específicos.
"""

from typing import Dict, Any, List, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    Query,
    BackgroundTasks,
)
from starlette.websockets import WebSocketState

import asyncio
import json
import logging
import platform
import time
import uuid
from datetime import datetime, timezone

from ....Roles_system.roles_system import require_roles
from ...infrastructure.websocket.manager import ws_manager
from ...infrastructure.security.websocket_auth import websocket_auth
from ...application.notification_service import NotificationService, get_notification_service

from .schemas import (
    BroadcastRequest,
    UserRole,
    NotificationSchema,
    SystemHealthStatus,
)
from .error_messages import ErrorMessageManager, ErrorType
from fastapi.responses import StreamingResponse, JSONResponse

logger = logging.getLogger(__name__)

websocket_router = APIRouter()
websocket = websocket_router
# Router principal expuesto para que main.py pueda montarlo con include_router.
router = websocket_router


_WS_PROCESS_START = time.monotonic()
_WS_PEAK_CONNECTIONS = 0
_WS_TABLES_READY = False


async def _ensure_ws_tables():
    """Crea tablas WS en dev si no existen (best-effort)."""
    global _WS_TABLES_READY
    if _WS_TABLES_READY:
        return
    try:
        from ...infrastructure.database.sqlserver_manager import sqlserver_manager
        async with sqlserver_manager.get_connection() as conn:
            await conn.execute("""
                IF OBJECT_ID('dbo.ws_events', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.ws_events (
                        id BIGINT IDENTITY(1,1) PRIMARY KEY,
                        event_id NVARCHAR(100) NULL,
                        channel NVARCHAR(100) NULL,
                        event_type NVARCHAR(100) NULL,
                        payload NVARCHAR(MAX) NULL,
                        sent_count INT NULL,
                        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME()
                    )
                END
            """)
            await conn.execute("""
                IF OBJECT_ID('dbo.ws_scheduled_messages', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.ws_scheduled_messages (
                        id BIGINT IDENTITY(1,1) PRIMARY KEY,
                        channel NVARCHAR(100) NOT NULL,
                        payload NVARCHAR(MAX) NOT NULL,
                        schedule_time DATETIME2 NOT NULL,
                        status NVARCHAR(30) NOT NULL DEFAULT 'pending',
                        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
                        delivered_at DATETIME2 NULL
                    )
                END
            """)
            await conn.execute("""
                IF OBJECT_ID('dbo.ws_alert_rules', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.ws_alert_rules (
                        id BIGINT IDENTITY(1,1) PRIMARY KEY,
                        name NVARCHAR(200) NOT NULL,
                        rule_type NVARCHAR(100) NOT NULL,
                        threshold INT NULL,
                        channel NVARCHAR(100) NOT NULL DEFAULT 'alertas',
                        enabled BIT NOT NULL DEFAULT 1,
                        config NVARCHAR(MAX) NULL,
                        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME()
                    )
                END
            """)
        _WS_TABLES_READY = True
    except Exception:
        logger.exception("No se pudieron asegurar tablas WS (best-effort)")



def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ========== ENDPOINTS WEBSOCKET ==========

@websocket_router.websocket("/ws/connect/{user_id}/{channel}")
async def websocket_endpoint(
    websocket: WebSocket,
    user_id: str,
    channel: str,
    token: Optional[str] = Query(None),
):
    """Endpoint WebSocket principal.

    Requiere autenticación JWT vía:
    - Query parameter ``?token=...`` (legacy, menos seguro)
    - Subprotocolo ``Sec-WebSocket-Protocol: bearer.<token>`` (recomendado)

    Canales válidos:
    - ``dashboard``: Dashboard general con métricas y alertas.
    - ``ventas``: Notificaciones de nuevas ventas.
    - ``inventario``: Alertas de stock bajo y movimientos.
    * ``admin_*``: Canales reservados a administradores.
    - Cualquier otro canal personalizado.
    """
    await websocket.accept()

    # Autenticar el WebSocket
    authenticated, payload = await websocket_auth.authenticate_websocket(
        websocket, token
    )
    if not authenticated:
        return

    # El usuario de la URL debe corresponder al token
    sub = str((payload or {}).get("sub", ""))
    if user_id != sub and "admin" not in (payload or {}).get("roles", []):
        await websocket.close(code=4403, reason="user_id no coincide con el token")
        return

    # Los canales admin_ están reservados a administradores
    if channel.startswith("admin_") and "admin" not in (payload or {}).get("roles", []):
        await websocket.close(code=4403, reason="Canal reservado a administradores")
        return

    metadata = {
        "user_id": user_id,
        "channel": channel,
        **payload,
    }

    try:
        conn = await ws_manager.connect(websocket, channel, metadata)
        if conn is None:
            return

        # Mensaje de bienvenida
        welcome_message = {
            "type": "connection_established",
            "message": f"Conectado al canal {channel}",
            "user_id": user_id,
            "channel": channel,
            "timestamp": utc_now().isoformat(),
        }
        await websocket.send_json(welcome_message)

        # Bucle de mensajes
        while True:
            try:
                data = await websocket.receive_json()

                if data.get("type") == "ping":
                    ws_manager.touch(websocket)
                    await websocket.send_json(
                        {
                            "type": "pong",
                            "timestamp": utc_now().isoformat(),
                        }
                    )
                elif data.get("type") == "broadcast":
                    if channel.startswith("admin_"):
                        await ws_manager.broadcast(channel, data)
                    else:
                        await websocket.send_json(
                            {
                                "type": "error",
                                "message": "No tienes permiso para broadcast en este canal",
                                "timestamp": utc_now().isoformat(),
                            }
                        )
                elif data.get("type") == "subscribe":
                    # Suscribirse a un canal adicional
                    target_channel = data.get("channel")
                    if target_channel:
                        await ws_manager.subscribe(websocket, target_channel)
                        await websocket.send_json(
                            {
                                "type": "subscribed",
                                "channel": target_channel,
                                "timestamp": utc_now().isoformat(),
                            }
                        )
                elif data.get("type") == "unsubscribe":
                    target_channel = data.get("channel")
                    if target_channel:
                        await ws_manager.unsubscribe(websocket, target_channel)
                        await websocket.send_json(
                            {
                                "type": "unsubscribed",
                                "channel": target_channel,
                                "timestamp": utc_now().isoformat(),
                            }
                        )
                else:
                    # Eco del mensaje para confirmar recepción
                    await websocket.send_json(
                        {
                            "type": "echo",
                            "original": data,
                            "timestamp": utc_now().isoformat(),
                        }
                    )

            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.exception("Error procesando mensaje WebSocket")
                try:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "message": "Error interno",
                            "timestamp": utc_now().isoformat(),
                        }
                    )
                except Exception:
                    pass

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.exception("Error en conexión WebSocket")
        try:
            await websocket.send_json(
                {
                    "type": "error",
                    "message": "Error interno",
                    "timestamp": utc_now().isoformat(),
                }
            )
        except Exception as send_error:
            logger.debug("No se pudo enviar el error al cliente: %s", send_error)
    finally:
        await ws_manager.disconnect(websocket, channel)


# ========== ENDPOINTS HTTP DE WEBSOCKET ==========

@websocket_router.get("/websocket/stats")
async def get_connection_stats():
    """Obtener estadísticas de conexiones WebSocket."""
    try:
        stats = ws_manager.get_connection_stats()
        return {
            "status": "success",
            "data": stats,
            "timestamp": utc_now().isoformat(),
        }
    except Exception as e:
        logger.exception("Error obteniendo estadísticas WebSocket")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR, "Error interno"
        )
        raise HTTPException(status_code=500, detail=error_msg)


@websocket_router.post("/websocket/admin/broadcast")
async def admin_broadcast(
    broadcast_data: BroadcastRequest,
    notification_service: NotificationService = Depends(get_notification_service),
    admin: dict = Depends(require_roles("admin")),
):
    """Envía un mensaje broadcast a todos los usuarios conectados."""
    try:
        sent_count = 0
        broadcast_message = {
            "type": "admin_broadcast",
            "data": broadcast_data.message,
            "timestamp": utc_now().isoformat(),
            "broadcast_id": str(uuid.uuid4()),
        }

        # Broadcast a canales específicos
        target_channels = broadcast_data.target_channels or []
        if target_channels:
            for channel in target_channels:
                sent = await ws_manager.broadcast(channel, broadcast_message)
                sent_count += sent
        else:
            # Broadcast a todos los canales
            for channel in list(ws_manager.active_connections.keys()):
                sent = await ws_manager.broadcast(channel, broadcast_message)
                sent_count += sent

        # También notificar por notificaciones del sistema si hay servicio
        try:
            await notification_service.broadcast(
                broadcast_data.message, channel="admin_broadcast"
            )
        except Exception:
            pass

        return {
            "status": "success",
            "message": f"Broadcast enviado a {sent_count} conexiones",
            "broadcast_id": broadcast_message["broadcast_id"],
            "recipient_count": sent_count,
            "timestamp": utc_now().isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error en broadcast WebSocket")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR, "Error interno"
        )
        raise HTTPException(status_code=500, detail=error_msg)


@websocket_router.post("/websocket/send-to-user/{user_id}")
async def send_to_user(
    user_id: str,
    message: Dict[str, Any],
    notification_service: NotificationService = Depends(get_notification_service),
    admin: dict = Depends(require_roles("admin")),
):
    """Enviar un mensaje a un usuario específico en todos sus canales."""
    try:
        sent = await ws_manager.send_to_user(user_id, message)
        return {
            "status": "success",
            "message": f"Mensaje enviado a {sent} conexión(es)",
            "user_id": user_id,
            "timestamp": utc_now().isoformat(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error enviando mensaje a usuario")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR,
            "Error interno",
        )
        raise HTTPException(status_code=500, detail=error_msg)


@websocket_router.delete("/websocket/disconnect-user/{user_id}")
async def disconnect_user(
    user_id: str,
    current_user: dict = Depends(require_roles("admin")),
    db=None,
):
    """Desconectar a un usuario específico de todos sus canales WebSocket."""
    disconnected = False

    for websocket_con, meta in list(ws_manager.connection_metadata.items()):
        if meta.user_id == user_id:
            try:
                await websocket_con.close(
                    code=1000, reason="Desconectado por administrador"
                )
            except Exception as e:
                logger.debug("Error cerrando WebSocket de usuario: %s", e)
            await ws_manager.disconnect(websocket_con, meta.channel)
            disconnected = True

        if disconnected:
            return {
                "message": f"Usuario {user_id} desconectado",
                "timestamp": utc_now().isoformat(),
            }

    error_msg = ErrorMessageManager.get_error_message(
        ErrorType.USER_NOT_FOUND,
        f"Usuario {user_id} no encontrado o no conectado",
    )
    raise HTTPException(status_code=404, detail=error_msg)


@websocket_router.get("/websocket/channels")
async def list_active_channels():
    """Listar todos los canales activos con sus conexiones."""
    try:
        channels = []
        for channel_name, connections in ws_manager.active_connections.items():
            user_ids = set()
            for conn in connections:
                if conn.user_id:
                    user_ids.add(conn.user_id)

            channels.append({
                "channel": channel_name,
                "connections": len(connections),
                "users_connected": len(user_ids),
                "user_ids": list(user_ids),
            })

        return {
            "channels": channels,
            "total_channels": len(channels),
            "total_connections": sum(len(conns) for conns in ws_manager.active_connections.values()),
        }
    except Exception as e:
        logger.exception("Error obteniendo canales WebSocket")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR, "Error interno"
        )
        raise HTTPException(status_code=500, detail=error_msg)


@websocket_router.delete("/websocket/channels/{channel_name}")
async def close_channel(
    channel_name: str,
    current_user: dict = Depends(require_roles("admin")),
):
    """Forzar cierre de un canal WebSocket (solo administradores)."""
    try:
        if channel_name not in ws_manager.active_connections:
            raise HTTPException(status_code=404, detail="Canal no encontrado")

        disconnected_count = 0
        connections = list(ws_manager.active_connections[channel_name])

        for connection in connections:
            try:
                await connection.websocket.close(
                    code=1000, reason="Canal cerrado por administrador"
                )
                disconnected_count += 1
            except Exception as e:
                logger.debug("Error cerrando WebSocket del canal: %s", e)
            await ws_manager.disconnect(connection.websocket, channel_name)

        return {
            "message": f"Canal {channel_name} cerrado",
            "disconnected_users": disconnected_count,
            "timestamp": utc_now().isoformat(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error cerrando canal WebSocket")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR, "Error interno"
        )
        raise HTTPException(status_code=500, detail=error_msg)


@websocket_router.get("/websocket/connections/live")
async def live_connections():
    """Conexiones WebSocket en tiempo real (SSE)."""
    async def event_generator():
        while True:
            total_connections = sum(
                len(conns) for conns in ws_manager.active_connections.values()
            )
            active_channels = len(ws_manager.active_connections)

            yield f"data: {json.dumps({
                'total_connections': total_connections,
                'active_channels': active_channels,
                'timestamp': utc_now().isoformat(),
            })}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@websocket_router.get("/websocket/users/connected")
async def list_connected_users():
    """Listar todos los usuarios conectados vía WebSocket."""
    try:
        users = []
        for connection, meta in ws_manager.connection_metadata.items():
            if meta.user_id:
                users.append({
                    "user_id": meta.user_id,
                    "channel": meta.channel,
                    "connected_since": meta.connected_at.isoformat(),
                    "connection_duration": (
                        utc_now() - meta.connected_at
                    ).total_seconds(),
                    "message_count": meta.message_count,
                })
        return {
            "connected_users": users,
            "total": len(users),
        }
    except Exception as e:
        logger.exception("Error obteniendo usuarios conectados")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR, "Error interno"
        )
        raise HTTPException(status_code=500, detail=error_msg)


@websocket_router.get("/websocket/users/{user_id}/info")
async def get_user_connection_info(
    user_id: str,
    current_user: dict = Depends(require_roles("admin")),
):
    """Obtener información de conexión de un usuario específico."""
    try:
        user_connections = []
        for connection, meta in ws_manager.connection_metadata.items():
            if meta.user_id == user_id:
                user_connections.append({
                    "channel": meta.channel,
                    "connected_at": meta.connected_at.isoformat(),
                    "last_activity": meta.last_activity.isoformat(),
                    "message_count": meta.message_count,
                    "is_alive": meta.is_alive,
                })

        if not user_connections:
            raise HTTPException(
                status_code=404,
                detail=f"No hay conexiones activas para el usuario {user_id}",
            )

        return {
            "user_id": user_id,
            "connections": user_connections,
            "total_connections": len(user_connections),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error obteniendo información de usuario WebSocket")
        error_msg = ErrorMessageManager.get_error_message(
            ErrorType.INTERNAL_ERROR, "Error interno"
        )
        raise HTTPException(status_code=500, detail=error_msg)

# ========== ENDPOINTS ADICIONALES (compatibilidad panel frontend) ==========


@websocket_router.get("/websocket/system/info")
async def websocket_system_info():
    """Información del sistema WebSocket para el panel de control."""
    try:
        total_connections = sum(len(conns) for conns in ws_manager.active_connections.values())
        max_connections = int(getattr(ws_manager, "_max_connections", 1000))
        uptime_s = max(0.0, time.monotonic() - _WS_PROCESS_START)
        # uptime_percent best-effort: si el proceso está vivo, 100; degradar no medible aquí
        return {
            "server": {"python_version": platform.python_version()},
            "websocket": {
                "max_connections": max_connections,
                "current_connections": total_connections,
            },
            "performance": {
                "avg_response_time_ms": None,
                "error_rate_percent": None,
                "uptime_percent": 100.0,
                "uptime_seconds": round(uptime_s, 2),
            },
        }
    except Exception:
        logger.exception("Error obteniendo system info WebSocket")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.get("/websocket/analytics/usage")
async def websocket_analytics_usage():
    """Analíticas de uso WebSocket (best-effort, en memoria)."""
    global _WS_PEAK_CONNECTIONS
    try:
        now = utc_now()
        most_active = "N/A"
        peak_channel = 0
        total = 0
        for ch, conns in ws_manager.active_connections.items():
            n = len(conns)
            total += n
            if n >= peak_channel:
                peak_channel = n
                most_active = ch
        if total > _WS_PEAK_CONNECTIONS:
            _WS_PEAK_CONNECTIONS = total
        return {
            "period": {"start": now.isoformat(), "end": now.isoformat()},
            "peak_connections": max(_WS_PEAK_CONNECTIONS, total),
            "avg_daily_connections": total,
            "total_messages_sent": sum(
                getattr(meta, "message_count", 0)
                for meta in ws_manager.connection_metadata.values()
            ),
            "most_active_channel": most_active,
        }
    except Exception:
        logger.exception("Error obteniendo analytics WebSocket")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.get("/websocket/health/extended")
async def websocket_health_extended():
    """Health extendido para diagnóstico desde el panel."""
    try:
        total_connections = sum(len(conns) for conns in ws_manager.active_connections.values())
        return {
            "status": "ok",
            "service": "websocket",
            "timestamp": utc_now().isoformat(),
            "connections": total_connections,
            "channels": len(ws_manager.active_connections),
        }
    except Exception:
        logger.exception("Error en health extended WebSocket")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.get("/websocket/backup/export")
async def websocket_backup_export(admin: dict = Depends(require_roles("admin"))):
    """Exporta snapshot de configuración/estado WebSocket."""
    try:
        stats = ws_manager.get_connection_stats()
        payload = {
            "exportado_en": utc_now().isoformat(),
            "stats": stats,
            "channels": list(ws_manager.active_connections.keys()),
        }
        filename = f"websocket-backup-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.json"
        return JSONResponse(
            content=payload,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception:
        logger.exception("Error exportando backup WebSocket")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.post("/websocket/notifications/system")
async def websocket_system_notification(
    payload: Dict[str, Any],
    admin: dict = Depends(require_roles("admin")),
):
    """Envía una notificación del sistema por broadcast."""
    try:
        message = {
            "type": "system_notification",
            "title": payload.get("title", "Notificación del Sistema"),
            "message": payload.get("message", ""),
            "priority": payload.get("priority", "info"),
            "timestamp": utc_now().isoformat(),
            "id": str(uuid.uuid4()),
        }
        sent_count = 0
        for channel in list(ws_manager.active_connections.keys()):
            sent_count += await ws_manager.broadcast(channel, message)
        return {
            "status": "success",
            "recipient_count": sent_count,
            "timestamp": utc_now().isoformat(),
        }
    except Exception:
        logger.exception("Error enviando notificación del sistema")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.post("/websocket/messages/scheduled")
async def websocket_schedule_message(
    payload: Dict[str, Any],
    admin: dict = Depends(require_roles("admin")),
):
    """Programa un mensaje (en memoria + persistencia best-effort en dev)."""
    try:
        await _ensure_ws_tables()
        schedule_time = payload.get("schedule_time")
        target_channel = payload.get("channel", "notifications")
        message = payload.get("message", {})
        if not schedule_time:
            raise HTTPException(status_code=400, detail="schedule_time es requerido")

        try:
            run_at = datetime.fromisoformat(str(schedule_time).replace("Z", "+00:00"))
            if run_at.tzinfo is not None:
                run_at = run_at.astimezone(timezone.utc).replace(tzinfo=None)
        except Exception:
            raise HTTPException(status_code=400, detail="schedule_time inválido")

        delay = (run_at - utc_now()).total_seconds()
        if delay < 0:
            delay = 0

        db_id = None
        try:
            from ...infrastructure.database.sqlserver_manager import sqlserver_manager
            async with sqlserver_manager.get_connection() as conn:
                row = await conn.fetchrow(
                    """
                    IF OBJECT_ID('dbo.ws_scheduled_messages', 'U') IS NOT NULL
                    BEGIN
                        INSERT INTO dbo.ws_scheduled_messages (channel, payload, schedule_time, status)
                        OUTPUT INSERTED.id
                        VALUES (:channel, :payload, :schedule_time, 'pending')
                    END
                    """,
                    {
                        "channel": str(target_channel),
                        "payload": json.dumps(message if isinstance(message, dict) else {"content": str(message)}, ensure_ascii=False, default=str),
                        "schedule_time": run_at,
                    },
                )
                if row:
                    db_id = row.get("id")
        except Exception:
            logger.exception("No se pudo persistir mensaje programado (best-effort)")

        async def _deliver():
            try:
                await asyncio.sleep(delay)
                out = {
                    "type": "scheduled_message",
                    **(message if isinstance(message, dict) else {"content": str(message)}),
                    "scheduled_for": run_at.isoformat(),
                    "delivered_at": utc_now().isoformat(),
                }
                await ws_manager.broadcast(str(target_channel), out)
                if db_id is not None:
                    try:
                        from ...infrastructure.database.sqlserver_manager import sqlserver_manager
                        async with sqlserver_manager.get_connection() as conn:
                            await conn.execute(
                                "UPDATE dbo.ws_scheduled_messages SET status='delivered', delivered_at=SYSDATETIME() WHERE id=:id",
                                {"id": db_id},
                            )
                    except Exception:
                        pass
            except Exception:
                logger.exception("Error entregando mensaje programado")

        asyncio.create_task(_deliver())
        return {
            "status": "success",
            "id": db_id,
            "scheduled_for": run_at.isoformat(),
            "channel": target_channel,
            "timestamp": utc_now().isoformat(),
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error programando mensaje WebSocket")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.get("/websocket/alert-rules")
async def list_alert_rules(admin: dict = Depends(require_roles("admin"))):
    await _ensure_ws_tables()
    try:
        from ...infrastructure.database.sqlserver_manager import sqlserver_manager
        async with sqlserver_manager.get_connection() as conn:
            rows = await conn.fetch("SELECT id, name, rule_type, threshold, channel, enabled, config, created_at FROM dbo.ws_alert_rules ORDER BY id DESC")
        return {"rules": [{**r, "created_at": r.get("created_at").isoformat() if hasattr(r.get("created_at"), "isoformat") else r.get("created_at")} for r in rows]}
    except Exception:
        logger.exception("Error listando reglas WS")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.post("/websocket/alert-rules")
async def create_alert_rule(payload: Dict[str, Any], admin: dict = Depends(require_roles("admin"))):
    await _ensure_ws_tables()
    name = str(payload.get("name", "")).strip()
    rule_type = str(payload.get("rule_type", "stock_bajo")).strip()
    if not name:
        raise HTTPException(status_code=400, detail="name es requerido")
    threshold = payload.get("threshold")
    channel = str(payload.get("channel", "alertas")).strip() or "alertas"
    enabled = bool(payload.get("enabled", True))
    config = payload.get("config")
    try:
        from ...infrastructure.database.sqlserver_manager import sqlserver_manager
        async with sqlserver_manager.get_connection() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO dbo.ws_alert_rules (name, rule_type, threshold, channel, enabled, config)
                OUTPUT INSERTED.id, INSERTED.name, INSERTED.rule_type, INSERTED.threshold, INSERTED.channel, INSERTED.enabled, INSERTED.config, INSERTED.created_at
                VALUES (:name, :rule_type, :threshold, :channel, :enabled, :config)
                """,
                {"name": name, "rule_type": rule_type, "threshold": threshold, "channel": channel, "enabled": 1 if enabled else 0, "config": json.dumps(config, ensure_ascii=False, default=str) if config is not None else None},
            )
        return {"rule": {**row, "created_at": row.get("created_at").isoformat() if hasattr(row.get("created_at"), "isoformat") else row.get("created_at")}}
    except Exception:
        logger.exception("Error creando regla WS")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.delete("/websocket/alert-rules/{rule_id}")
async def delete_alert_rule(rule_id: int, admin: dict = Depends(require_roles("admin"))):
    await _ensure_ws_tables()
    try:
        from ...infrastructure.database.sqlserver_manager import sqlserver_manager
        async with sqlserver_manager.get_connection() as conn:
            await conn.execute("DELETE FROM dbo.ws_alert_rules WHERE id=:id", {"id": rule_id})
        return {"status": "ok"}
    except Exception:
        logger.exception("Error eliminando regla WS")
        raise HTTPException(status_code=500, detail="Error interno")


@websocket_router.get("/websocket/events")
async def websocket_events(limit: int = 50):
    """Historial reciente de eventos WS (DB si disponible, fallback memoria)."""
    try:
        limit = max(1, min(limit, 200))
        await _ensure_ws_tables()
        try:
            from ...infrastructure.database.sqlserver_manager import sqlserver_manager
            async with sqlserver_manager.get_connection() as conn:
                rows = await conn.fetch(
                    """
                    IF OBJECT_ID('dbo.ws_events', 'U') IS NOT NULL
                        SELECT TOP (:limit) event_id, channel, event_type, payload, sent_count, created_at
                        FROM dbo.ws_events ORDER BY id DESC
                    ELSE
                        SELECT TOP 0 NULL AS event_id, NULL AS channel, NULL AS event_type, NULL AS payload, NULL AS sent_count, NULL AS created_at
                    """,
                    {"limit": limit},
                )
            events = []
            for r in rows:
                payload = r.get("payload")
                try:
                    payload = json.loads(payload) if isinstance(payload, str) and payload else payload
                except Exception:
                    pass
                events.append({
                    "id": r.get("event_id"),
                    "channel": r.get("channel"),
                    "type": r.get("event_type"),
                    "data": payload,
                    "sent": r.get("sent_count"),
                    "timestamp": r.get("created_at").isoformat() if hasattr(r.get("created_at"), "isoformat") else r.get("created_at"),
                })
            if events:
                return {"events": events, "total": len(events), "source": "db"}
        except Exception:
            pass
        mem = list(getattr(ws_manager, "event_history", []))[:limit]
        return {"events": mem, "total": len(getattr(ws_manager, "event_history", [])), "source": "memory"}
    except Exception:
        logger.exception("Error obteniendo historial WS")
        raise HTTPException(status_code=500, detail="Error interno")
