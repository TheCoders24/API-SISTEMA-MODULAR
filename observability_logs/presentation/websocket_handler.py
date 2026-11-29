from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Optional
import asyncio

import sqlalchemy as sa
from jose import JWTError, jwt

from ...Login.auth import ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, get_secret_key
from ...database.session import async_session
from datetime import datetime, timezone
# from infrastructure.websocket import WebSocketPublisher, SubscriptionType
from ..infrastructure.websocket import WebSocketPublisher, SubscriptionType
from ..infrastructure.sqlserver.repository import SQLServerLogRepository


router = APIRouter(prefix="/ws", tags=["websocket"])
publisher = WebSocketPublisher()
_repository = SQLServerLogRepository()


async def _autorizar_admin(websocket: WebSocket, token: Optional[str]) -> bool:
    """Exige JWT válido, no revocado y con rol admin para WS de observabilidad."""
    if not token:
        await websocket.close(code=1008, reason="Token requerido")
        return False
    try:
        payload = jwt.decode(
            token,
            get_secret_key(),
            algorithms=[ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
        )
    except JWTError:
        await websocket.close(code=1008, reason="Token inválido")
        return False

    if payload.get("type") == "refresh" or "admin" not in (payload.get("roles") or []):
        await websocket.close(code=4403, reason="Se requiere rol admin")
        return False

    async with async_session() as session:
        revocado = await session.execute(
            sa.text("SELECT 1 FROM dbo.token_revocations WHERE jti = :jti"),
            {"jti": payload.get("jti")},
        )
        if revocado.first():
            await websocket.close(code=1008, reason="Token revocado")
            return False
    return True


@router.websocket("/logs")
async def logs_websocket(
    websocket: WebSocket,
    type: str = Query("all"),
    filter: Optional[str] = Query(None),
    token: Optional[str] = Query(None),
):
    """WebSocket para logs en tiempo real (solo admin)."""
    if not await _autorizar_admin(websocket, token):
        return

    # Validar tipo de suscripción
    try:
        sub_type = SubscriptionType(type.lower())
    except ValueError:
        await websocket.close(code=1008, reason=f"Invalid subscription type: {type}")
        return
    
    try:
        await publisher.connect(websocket, sub_type, filter)
        
        while True:
            # Mantener conexión viva
            await websocket.receive_text()
            
    except WebSocketDisconnect:
        await publisher.disconnect(websocket)


@router.websocket("/dashboard")
async def dashboard_websocket(websocket: WebSocket, token: Optional[str] = Query(None)):
    """Dashboard en tiempo real con estadísticas reales de SQL Server (solo admin)."""
    if not await _autorizar_admin(websocket, token):
        return
    await websocket.accept()

    try:
        while True:
            try:
                stats = await _repository.get_stats(1)
                total = stats.get("total", 0)
                payload = {
                    "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                    "period_days": stats.get("period_days"),
                    "total": total,
                    "errors": stats.get("errors", 0),
                    "error_rate": round(stats.get("errors", 0) / total * 100, 2) if total else 0,
                    "by_level": stats.get("by_level", {}),
                    "by_category": stats.get("by_category", {}),
                    "top_ips": [item["_id"] for item in stats.get("top_ips", [])],
                }
            except Exception as exc:
                payload = {
                    "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                    "error": str(exc),
                }

            await websocket.send_json(payload)
            await asyncio.sleep(5)

    except WebSocketDisconnect:
        pass