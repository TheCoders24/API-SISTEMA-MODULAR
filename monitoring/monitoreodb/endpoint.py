<<<<<<< HEAD
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from sqlalchemy import text
import time
from datetime import datetime
from ...database.session import async_session
from .manager import manager

router = APIRouter()

=======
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


>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
@router.websocket("/ws/connections")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "refresh":
                await manager.update_stats()
    except WebSocketDisconnect:
<<<<<<< HEAD
        manager.disconnect(websocket)
    except Exception as e:
        print(f"Error en WebSocket: {e}")
        manager.disconnect(websocket)
=======
        await manager.disconnect(websocket)
    except Exception as e:
        logger.error("Error en WebSocket de monitorización: %s", e)
        await manager.disconnect(websocket)

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

@router.get("/connection-stats")
async def get_connection_stats():
    stats = await manager.update_stats()
    if stats:
        return stats
<<<<<<< HEAD
    else:
        raise HTTPException(status_code=500, detail="Error al obtener estadísticas")
=======
    raise HTTPException(status_code=500, detail="Error al obtener estadísticas")

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

@router.get("/connection-details")
async def get_connection_details():
    try:
        async with async_session() as session:
            result = await session.execute(
                text("""
<<<<<<< HEAD
                SELECT 
                    pid, 
                    usename, 
                    application_name, 
                    client_addr,
                    state,
                    query_start,
                    query 
                FROM pg_stat_activity 
                WHERE datname = 'sistemainventario'
                """)
            )
            connections = result.mappings().all()
            
            return {
                "connections": connections,
                "count": len(connections),
                "timestamp": time.time()
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener detalles: {str(e)}")
=======
                    SELECT
                        us.session_id AS pid,
                        ISNULL(u.email, us.username) AS usename,
                        us.user_agent AS application_name,
                        us.ip_address AS client_addr,
                        CASE WHEN us.is_active = 1 THEN N'active' ELSE N'idle' END AS state,
                        us.login_time AS query_start,
                        NULL AS query
                    FROM dbo.user_sessions us
                    LEFT JOIN dbo.usuarios u ON u.id = TRY_CONVERT(INT, us.user_id)
                    ORDER BY us.session_id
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
        raise HTTPException(status_code=500, detail="Error al obtener detalles")

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

@router.get("/connection-analytics")
async def get_connection_analytics(hours: int = 24):
    try:
        trends = manager.get_connection_trends(hours)
        if not trends:
            raise HTTPException(status_code=404, detail="No hay datos suficientes para analytics")
<<<<<<< HEAD
        
        return trends
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al generar analytics: {str(e)}")
=======
        return trends
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error generando analytics: %s", e)
        raise HTTPException(status_code=500, detail="Error al generar analytics")

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

@router.get("/connection-graph")
async def get_connection_graph(hours: int = 24):
    try:
        graph_data = manager.generate_connection_graph(hours)
        if not graph_data:
            raise HTTPException(status_code=404, detail="No hay datos suficientes para generar gráfico")
<<<<<<< HEAD
        
        return {"graph": graph_data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al generar gráfico: {str(e)}")
=======
        return {"graph": graph_data}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error generando gráfico: %s", e)
        raise HTTPException(status_code=500, detail="Error al generar gráfico")

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

@router.get("/db-performance")
async def get_db_performance():
    try:
        async with async_session() as session:
            result = await session.execute(
                text("""
<<<<<<< HEAD
                SELECT 
                    schemaname,
                    relname,
                    seq_scan,
                    seq_tup_read,
                    idx_scan,
                    idx_tup_fetch,
                    n_tup_ins,
                    n_tup_upd,
                    n_tup_del
                FROM pg_stat_user_tables
                ORDER BY seq_scan DESC
                LIMIT 10
                """)
            )
            table_stats = result.mappings().all()
            
            result = await session.execute(
                text("""
                SELECT 
                    schemaname,
                    relname,
                    indexrelname,
                    idx_scan,
                    idx_tup_read,
                    idx_tup_fetch
                FROM pg_stat_user_indexes
                ORDER BY idx_scan DESC
                LIMIT 10
                """)
            )
            index_stats = result.mappings().all()
            
            return {
                "table_stats": table_stats,
                "index_stats": index_stats,
                "timestamp": time.time()
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener métricas de rendimiento: {str(e)}")

# NUEVOS ENDPOINTS PARA USUARIOS CONECTADOS
@router.get("/active-users")
async def get_active_users():
    """Obtener lista de usuarios activos en el sistema"""
    try:
        # Forzar actualización de las sesiones de usuario
        async with async_session() as session:
            await manager.update_user_sessions(session)
        
        users_data = manager.get_active_users()
        return users_data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener usuarios activos: {str(e)}")

@router.get("/user-activity-stats")
async def get_user_activity_stats(hours: int = 24):
    """Obtener estadísticas de actividad de usuarios"""
    try:
        # Forzar actualización primero
        async with async_session() as session:
            await manager.update_user_sessions(session)
        
        stats = manager.get_user_activity_stats(hours)
        return {
            **stats,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener estadísticas de usuario: {str(e)}")
=======
                    SELECT TOP (10)
                        SCHEMA_NAME(t.schema_id) AS schemaname,
                        OBJECT_NAME(ps.object_id) AS relname,
                        CAST(0 AS BIGINT) AS seq_scan,
                        SUM(ps.row_count) AS seq_tup_read,
                        CAST(0 AS BIGINT) AS idx_scan,
                        CAST(0 AS BIGINT) AS idx_tup_fetch,
                        CAST(0 AS BIGINT) AS n_tup_ins,
                        CAST(0 AS BIGINT) AS n_tup_upd,
                        CAST(0 AS BIGINT) AS n_tup_del
                    FROM sys.dm_db_partition_stats ps
                    INNER JOIN sys.tables t ON t.object_id = ps.object_id
                    WHERE ps.index_id IN (0, 1)
                    GROUP BY t.schema_id, ps.object_id
                    ORDER BY seq_tup_read DESC
                """)
            )
            table_stats = [dict(row) for row in result.mappings().all()]

            result = await session.execute(
                text("""
                    SELECT TOP (10)
                        SCHEMA_NAME(t.schema_id) AS schemaname,
                        OBJECT_NAME(i.object_id) AS relname,
                        i.name AS indexrelname,
                        CAST(0 AS BIGINT) AS idx_scan,
                        CAST(0 AS BIGINT) AS idx_tup_read,
                        CAST(0 AS BIGINT) AS idx_tup_fetch
                    FROM sys.indexes i
                    INNER JOIN sys.tables t ON t.object_id = i.object_id
                    WHERE i.name IS NOT NULL
                    ORDER BY OBJECT_NAME(i.object_id), i.name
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
            status_code=500, detail="Error al obtener métricas de rendimiento"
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
        raise HTTPException(status_code=500, detail="Error al obtener usuarios activos")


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
            status_code=500, detail="Error al obtener estadísticas de usuario"
        )
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
