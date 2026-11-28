from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Optional
import asyncio
from datetime import datetime, timezone
# from infrastructure.websocket import WebSocketPublisher, SubscriptionType
from ..infrastructure.websocket import WebSocketPublisher, SubscriptionType
from ..infrastructure.sqlserver.repository import SQLServerLogRepository


router = APIRouter(prefix="/ws", tags=["websocket"])
publisher = WebSocketPublisher()
_repository = SQLServerLogRepository()


@router.websocket("/logs")
async def logs_websocket(
    websocket: WebSocket,
    type: str = Query("all"),
    filter: Optional[str] = Query(None)
):
    """WebSocket para logs en tiempo real"""
    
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
async def dashboard_websocket(websocket: WebSocket):
    """Dashboard en tiempo real con estadísticas reales de SQL Server."""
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