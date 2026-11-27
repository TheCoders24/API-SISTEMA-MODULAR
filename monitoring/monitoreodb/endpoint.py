import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from sqlalchemy import text

from ...database.session import async_session
from .manager import manager

logger = logging.getLogger(__name__)
router = APIRouter()


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.websocket("/ws/connections")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "refresh":
                await manager.update_stats()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
    except Exception as e:
        logger.error("Error en WebSocket de monitorización: %s", e)
        await manager.disconnect(websocket)


@router.get("/connection-stats")
async def get_connection_stats():
    stats = await manager.update_stats()
    if stats:
        return stats
    raise HTTPException(status_code=500, detail="Error al obtener estadísticas")


@router.get("/connection-details")
async def get_connection_details():
    try:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    SELECT
                        s.session_id AS pid,
                        s.login_name AS usename,
                        s.program_name AS application_name,
                        c.client_net_address AS client_addr,
                        s.status AS state,
                        r.start_time AS query_start,
                        sqltext.text AS query
                    FROM sys.dm_exec_sessions s
                    LEFT JOIN sys.dm_exec_requests r ON r.session_id = s.session_id
                    LEFT JOIN sys.dm_exec_connections c ON c.session_id = s.session_id
                    OUTER APPLY sys.dm_exec_sql_text(r.sql_handle) AS sqltext
                    WHERE s.database_id = DB_ID()
                    ORDER BY s.session_id
                """)
            )
            connections = [dict(row) for row in result.mappings().all()]

            return {
                "connections": connections,
                "count": len(connections),
                "timestamp": time.time(),
            }
    except Exception as e:
        logger.error("Error obteniendo detalles de conexiones: %s", e)
        raise HTTPException(status_code=500, detail=f"Error al obtener detalles: {str(e)}")


@router.get("/connection-analytics")
async def get_connection_analytics(hours: int = 24):
    try:
        trends = manager.get_connection_trends(hours)
        if not trends:
            raise HTTPException(status_code=404, detail="No hay datos suficientes para analytics")
        return trends
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error generando analytics: %s", e)
        raise HTTPException(status_code=500, detail=f"Error al generar analytics: {str(e)}")


@router.get("/connection-graph")
async def get_connection_graph(hours: int = 24):
    try:
        graph_data = manager.generate_connection_graph(hours)
        if not graph_data:
            raise HTTPException(status_code=404, detail="No hay datos suficientes para generar gráfico")
        return {"graph": graph_data}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error generando gráfico: %s", e)
        raise HTTPException(status_code=500, detail=f"Error al generar gráfico: {str(e)}")


@router.get("/db-performance")
async def get_db_performance():
    try:
        async with async_session() as session:
            result = await session.execute(
                text("""
                    SELECT TOP (10)
                        SCHEMA_NAME(t.schema_id) AS schemaname,
                        OBJECT_NAME(ps.object_id) AS relname,
                        CAST(0 AS BIGINT) AS seq_scan,
                        SUM(ps.row_count) AS seq_tup_read,
                        ISNULL(SUM(ius.user_seeks + ius.user_scans), 0) AS idx_scan,
                        ISNULL(SUM(ius.user_lookups), 0) AS idx_tup_fetch,
                        CAST(0 AS BIGINT) AS n_tup_ins,
                        CAST(0 AS BIGINT) AS n_tup_upd,
                        CAST(0 AS BIGINT) AS n_tup_del
                    FROM sys.dm_db_partition_stats ps
                    INNER JOIN sys.tables t ON t.object_id = ps.object_id
                    LEFT JOIN sys.dm_db_index_usage_stats ius
                        ON ius.object_id = ps.object_id
                       AND ius.index_id = ps.index_id
                       AND ius.database_id = DB_ID()
                    WHERE ps.index_id IN (0, 1)
                    GROUP BY t.schema_id, ps.object_id
                    ORDER BY idx_scan DESC, seq_tup_read DESC
                """)
            )
            table_stats = [dict(row) for row in result.mappings().all()]

            result = await session.execute(
                text("""
                    SELECT TOP (10)
                        SCHEMA_NAME(t.schema_id) AS schemaname,
                        OBJECT_NAME(i.object_id) AS relname,
                        i.name AS indexrelname,
                        ius.user_seeks + ius.user_scans AS idx_scan,
                        ius.user_lookups AS idx_tup_read,
                        ius.user_scans AS idx_tup_fetch
                    FROM sys.dm_db_index_usage_stats ius
                    INNER JOIN sys.indexes i
                        ON i.object_id = ius.object_id AND i.index_id = ius.index_id
                    INNER JOIN sys.tables t ON t.object_id = ius.object_id
                    WHERE ius.database_id = DB_ID()
                    ORDER BY idx_scan DESC
                """)
            )
            index_stats = [dict(row) for row in result.mappings().all()]

            return {
                "table_stats": table_stats,
                "index_stats": index_stats,
                "timestamp": time.time(),
            }
    except Exception as e:
        logger.error("Error obteniendo métricas de rendimiento: %s", e)
        raise HTTPException(
            status_code=500, detail=f"Error al obtener métricas de rendimiento: {str(e)}"
        )


@router.get("/active-users")
async def get_active_users():
    """Lista de usuarios activos en el sistema."""
    try:
        async with async_session() as session:
            await manager.update_user_sessions(session)
        return manager.get_active_users()
    except Exception as e:
        logger.error("Error obteniendo usuarios activos: %s", e)
        raise HTTPException(status_code=500, detail=f"Error al obtener usuarios activos: {str(e)}")


@router.get("/user-activity-stats")
async def get_user_activity_stats(hours: int = 24):
    """Estadísticas de actividad de usuarios."""
    try:
        async with async_session() as session:
            await manager.update_user_sessions(session)

        stats = manager.get_user_activity_stats(hours)
        return {
            **stats,
            "timestamp": utc_now().isoformat(),
        }
    except Exception as e:
        logger.error("Error obteniendo estadísticas de usuario: %s", e)
        raise HTTPException(
            status_code=500, detail=f"Error al obtener estadísticas de usuario: {str(e)}"
        )
