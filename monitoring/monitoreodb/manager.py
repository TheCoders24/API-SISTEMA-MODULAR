import asyncio
import base64
import io
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import matplotlib.pyplot as plt
import pandas as pd
from fastapi import WebSocket
from sqlalchemy import text

from ...database.session import async_session

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.connection_stats = {
            "total_connections": 0,
            "active_connections": 0,
            "idle_connections": 0,
            "connection_pool_size": 0,
            "timestamp": time.time(),
        }
        self.connection_history = []
        self.user_sessions = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        await self.send_stats(websocket)

    async def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def send_stats(self, websocket: WebSocket):
        await websocket.send_json({
            "type": "connection_stats",
            "data": self.connection_stats,
        })

    async def broadcast(self, message: dict):
        disconnected_connections = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.debug("Error enviando estadísticas: %s", e)
                disconnected_connections.append(connection)

        for connection in disconnected_connections:
            await self.disconnect(connection)

    async def update_stats(self):
        try:
            async with async_session() as session:
                result = await session.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM sys.dm_exec_sessions
                        WHERE is_user_process = 1 AND database_id = DB_ID()
                    """)
                )
                total_connections = result.scalar() or 0

                result = await session.execute(
                    text("""
                        SELECT COUNT(*)
                        FROM sys.dm_exec_sessions s
                        LEFT JOIN sys.dm_exec_requests r ON r.session_id = s.session_id
                        WHERE s.is_user_process = 1
                          AND s.database_id = DB_ID()
                          AND r.session_id IS NULL
                    """)
                )
                idle_connections = result.scalar() or 0

                result = await session.execute(text("SELECT @@MAX_CONNECTIONS"))
                max_connections = result.scalar() or 0

                await self.update_user_sessions(session)

            self.connection_stats = {
                "total_connections": total_connections,
                "active_connections": total_connections - idle_connections,
                "idle_connections": idle_connections,
                "connection_pool_size": int(max_connections),
                "timestamp": time.time(),
            }

            self.connection_history.append({
                **self.connection_stats,
                "timestamp": utc_now().isoformat(),
            })

            if len(self.connection_history) > 1000:
                self.connection_history = self.connection_history[-1000:]

            await self.broadcast({
                "type": "connection_stats",
                "data": self.connection_stats,
            })

            return self.connection_stats
        except Exception as e:
            logger.error("Error obteniendo estadísticas: %s", e)
            return None

    async def update_user_sessions(self, session):
        """Actualiza la lista de usuarios conectados desde SQL Server."""
        try:
            result = await session.execute(
                text("""
                    SELECT CASE
                        WHEN OBJECT_ID(N'dbo.user_sessions', N'U') IS NULL THEN 0
                        ELSE 1
                    END
                """)
            )
            if not result.scalar():
                self.user_sessions = []
                return

            result = await session.execute(
                text("""
                    SELECT
                        us.session_id AS id,
                        us.user_id,
                        us.username AS nombre,
                        us.email,
                        us.login_time,
                        us.last_activity,
                        us.ip_address,
                        us.user_agent,
                        us.is_active,
                        DATEDIFF(SECOND, us.last_activity, SYSDATETIME())
                            AS inactive_seconds,
                        CONVERT(
                            VARCHAR(8),
                            DATEADD(
                                SECOND,
                                DATEDIFF(SECOND, us.login_time, SYSDATETIME()),
                                0
                            ),
                            108
                        ) AS session_duration
                    FROM dbo.user_sessions us
                    WHERE us.is_active = 1
                    ORDER BY us.last_activity DESC
                """)
            )

            self.user_sessions = []
            for row in result.mappings():
                session_data = dict(row)
                for field in ("login_time", "last_activity"):
                    if session_data.get(field):
                        session_data[field] = session_data[field].isoformat()
                self.user_sessions.append(session_data)

        except Exception as e:
            logger.error("Error actualizando sesiones de usuario: %s", e)
            self.user_sessions = []

    def get_connection_trends(self, hours=24):
        cutoff = utc_now() - timedelta(hours=hours)

        recent_data = [
            data for data in self.connection_history
            if datetime.fromisoformat(data["timestamp"]) >= cutoff
        ]

        if not recent_data:
            return None

        df = pd.DataFrame(recent_data)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df.set_index("timestamp", inplace=True)

        hourly = df.resample("1h").mean(numeric_only=True)

        return {
            "current": self.connection_stats,
            "hourly_avg": hourly.to_dict(),
            "peak_connections": {
                "max_active": df["active_connections"].max(),
                "max_total": df["total_connections"].max(),
                "time_of_peak": df["total_connections"].idxmax().isoformat(),
            },
        }

    def generate_connection_graph(self, hours=24):
        trends = self.get_connection_trends(hours)
        if not trends:
            return None

        df = pd.DataFrame(trends["hourly_avg"])

        plt.figure(figsize=(10, 6))
        plt.plot(df.index, df["active_connections"], label="Conexiones Activas", marker="o")
        plt.plot(df.index, df["total_connections"], label="Conexiones Totales", marker="s")
        plt.xlabel("Hora")
        plt.ylabel("Número de Conexiones")
        plt.title(f"Tendencias de Conexiones en las últimas {hours} horas")
        plt.legend()
        plt.xticks(rotation=45)
        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format="png")
        buf.seek(0)

        img_str = base64.b64encode(buf.read()).decode("utf-8")
        plt.close()

        return f"data:image/png;base64,{img_str}"

    def get_active_users(self):
        return {
            "active_users": self.user_sessions,
            "total_active": len(self.user_sessions),
            "timestamp": utc_now().isoformat(),
        }

    def get_user_activity_stats(self, hours: int = 24):
        """Estadísticas de actividad de usuarios."""
        try:
            if not self.user_sessions:
                return {
                    "unique_users": 0,
                    "total_sessions": 0,
                    "average_session_duration": "00:00:00",
                    "most_recent_activity": None,
                    "time_period_hours": hours,
                }

            unique_users = len({
                user["user_id"] for user in self.user_sessions if user.get("user_id")
            })
            total_sessions = len(self.user_sessions)

            now = utc_now()
            total_duration = 0
            for user in self.user_sessions:
                if user.get("login_time"):
                    login_time = datetime.fromisoformat(
                        str(user["login_time"]).replace("Z", "")
                    )
                    if login_time.tzinfo is not None:
                        login_time = login_time.replace(tzinfo=None)
                    total_duration += (now - login_time).total_seconds()

            avg_duration_seconds = total_duration / total_sessions if total_sessions else 0
            h = int(avg_duration_seconds // 3600)
            m = int((avg_duration_seconds % 3600) // 60)
            s = int(avg_duration_seconds % 60)
            avg_duration = f"{h:02d}:{m:02d}:{s:02d}"

            most_recent = max(
                (user["last_activity"] for user in self.user_sessions
                 if user.get("last_activity")),
                default=None,
            )

            return {
                "unique_users": unique_users,
                "total_sessions": total_sessions,
                "average_session_duration": avg_duration,
                "most_recent_activity": most_recent,
                "time_period_hours": hours,
            }

        except Exception as e:
            logger.error("Error calculando estadísticas de usuario: %s", e)
            return {
                "unique_users": 0,
                "total_sessions": 0,
                "average_session_duration": "00:00:00",
                "most_recent_activity": None,
                "time_period_hours": hours,
            }


manager = ConnectionManager()


async def stats_background_task():
    while True:
        await manager.update_stats()
        await asyncio.sleep(3)
