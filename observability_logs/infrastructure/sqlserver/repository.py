"""Repositorio asynchronous de logs y alertas sobre SQL Server.

Tablas: dbo.observability_logs, dbo.security_alerts.
Todas las consultas usan SQLAlchemy 2.x ``sa.text()`` con parámetros ``:nombre``.
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import sqlalchemy as sa

from ...domain.entities import LogEntry
from .connection import async_session, sqlserver_connection

_SEPARATOR = "|~|"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _scalar(value: Any) -> Any:
    """Convierte Enums (str, Enum) en su valor primitivo."""
    return getattr(value, "value", value)


def _naive(value: Optional[datetime]) -> Optional[datetime]:
    """SQL Server datetime2 no acepta offsets: normaliza a UTC naive."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _json_dump(value: Any) -> str:
    try:
        return json.dumps(value or {}, ensure_ascii=False, default=str)
    except Exception:
        return "{}"


def _json_load(value: Any) -> Dict[str, Any]:
    if value is None or value == "":
        return {}
    if isinstance(value, dict):
        return value
    try:
        loaded = json.loads(value)
        return loaded if isinstance(loaded, dict) else {"value": loaded}
    except Exception:
        return {}


def _split_agg(value: Any) -> List[str]:
    if not value:
        return []
    return [part for part in str(value).split(_SEPARATOR) if part]


def _truncate(value: Any, length: int) -> Optional[str]:
    if value is None:
        return None
    return str(_scalar(value))[:length]


_INSERT_LOG_SQL = sa.text(
    """
    INSERT INTO dbo.observability_logs
        (trace_id, level, category, action, message,
         user_id, role, ip, endpoint, metadata, timestamp,
         status_code, duration_ms, method, path)
    OUTPUT INSERTED.id
    VALUES
        (:trace_id, :level, :category, :action, :message,
         :user_id, :role, :ip, :endpoint, :metadata, :timestamp,
         :status_code, :duration_ms, :method, :path)
    """
)

_SELECT_COLUMNS = (
    "id, trace_id, level, category, action, message, "
    "user_id, role, ip, endpoint, metadata, timestamp, "
    "status_code, duration_ms, method, path"
)


class SQLServerLogRepository:
    """Repositorio concreto de observabilidad sobre SQL Server."""

    # ------------------------------------------------------------------
    # Infraestructura
    # ------------------------------------------------------------------
    async def is_connected(self) -> bool:
        return await sqlserver_connection.verify_connection()

    def _log_params(self, log: LogEntry) -> Dict[str, Any]:
        meta = log.metadata or {}
        if not isinstance(meta, dict):
            meta = {}
        return {
            "trace_id": _truncate(log.trace_id, 64),
            "level": _truncate(log.level, 20),
            "category": _truncate(log.category, 50),
            "action": _truncate(log.action, 100),
            "message": str(_scalar(log.message)),
            "user_id": _truncate(log.user_id, 100),
            "role": _truncate(log.role, 50),
            "ip": _truncate(log.ip, 45),
            "endpoint": _truncate(log.endpoint, 500),
            "metadata": _json_dump(log.metadata),
            "timestamp": _naive(log.timestamp) or datetime.now(timezone.utc).replace(tzinfo=None),
            "status_code": meta.get("status_code"),
            "duration_ms": meta.get("duration_ms"),
            "method": _truncate(meta.get("method"), 20),
            "path": _truncate(meta.get("path"), 500),
        }

    @staticmethod
    def _row_to_entity(row: Any) -> LogEntry:
        data = dict(row)
        return LogEntry(
            id=int(data["id"]) if data.get("id") is not None else None,
            trace_id=data.get("trace_id"),
            level=data.get("level"),
            category=data.get("category"),
            action=data.get("action"),
            message=data.get("message"),
            user_id=data.get("user_id"),
            role=data.get("role"),
            ip=data.get("ip"),
            endpoint=data.get("endpoint"),
            metadata=_json_load(data.get("metadata")),
            timestamp=data.get("timestamp"),
        )

    @staticmethod
    def _build_where(filters: Optional[Dict[str, Any]] = None) -> (str, Dict[str, Any]):
        """Construye un WHERE seguro (parámetros, nunca concatenación de valores)."""
        filters = filters or {}
        clauses: List[str] = []
        params: Dict[str, Any] = {}

        for key in ("trace_id", "user_id", "role", "category", "level", "action", "ip"):
            value = filters.get(key)
            if value is not None and value != "":
                clauses.append(f"{key} = :{key}")
                params[key] = _scalar(value)

        if filters.get("message"):
            clauses.append("message LIKE N'%' + :message + N'%'")
            params["message"] = str(filters["message"])

        if filters.get("endpoint"):
            clauses.append("endpoint LIKE N'%' + :endpoint + N'%'")
            params["endpoint"] = str(filters["endpoint"])

        for key, operator in (("from_date", ">="), ("to_date", "<="), ("since", ">=")):
            value = _naive(filters.get(key))
            if value is not None:
                clauses.append(f"timestamp {operator} :{key}")
                params[key] = value

        ts_filter = filters.get("timestamp")
        if isinstance(ts_filter, dict):
            if ts_filter.get("$gte") is not None:
                clauses.append("timestamp >= :ts_gte")
                params["ts_gte"] = _naive(ts_filter["$gte"])
            if ts_filter.get("$lte") is not None:
                clauses.append("timestamp <= :ts_lte")
                params["ts_lte"] = _naive(ts_filter["$lte"])

        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        return where, params

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------
    async def save(self, log: LogEntry) -> LogEntry:
        async with async_session() as session:
            result = await session.execute(_INSERT_LOG_SQL, self._log_params(log))
            row = result.first()
            await session.commit()
        if row is not None:
            log.id = int(row[0])
        return log

    async def save_many(self, logs: List[LogEntry]) -> List[LogEntry]:
        if not logs:
            return []
        async with async_session() as session:
            for log in logs:
                result = await session.execute(_INSERT_LOG_SQL, self._log_params(log))
                row = result.first()
                if row is not None:
                    log.id = int(row[0])
            await session.commit()
        return logs

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    async def find_by_trace_id(self, trace_id: str) -> List[LogEntry]:
        sql = sa.text(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM dbo.observability_logs
            WHERE trace_id = :trace_id
            ORDER BY timestamp ASC, id ASC
            """
        )
        async with async_session() as session:
            result = await session.execute(sql, {"trace_id": trace_id})
            rows = result.mappings().all()
        return [self._row_to_entity(row) for row in rows]

    async def find_by_user(
        self, user_id: str, since: Optional[datetime] = None
    ) -> List[LogEntry]:
        sql = f"""
            SELECT {_SELECT_COLUMNS}
            FROM dbo.observability_logs
            WHERE user_id = :user_id
        """
        params: Dict[str, Any] = {"user_id": user_id}
        if since is not None:
            sql += " AND timestamp >= :since"
            params["since"] = _naive(since)
        sql += " ORDER BY timestamp DESC, id DESC"
        async with async_session() as session:
            result = await session.execute(sa.text(sql), params)
            rows = result.mappings().all()
        return [self._row_to_entity(row) for row in rows]

    async def find_by_ip(
        self, ip: str, since: Optional[datetime] = None
    ) -> List[LogEntry]:
        sql = f"""
            SELECT {_SELECT_COLUMNS}
            FROM dbo.observability_logs
            WHERE ip = :ip
        """
        params: Dict[str, Any] = {"ip": ip}
        if since is not None:
            sql += " AND timestamp >= :since"
            params["since"] = _naive(since)
        sql += " ORDER BY timestamp DESC, id DESC"
        async with async_session() as session:
            result = await session.execute(sa.text(sql), params)
            rows = result.mappings().all()
        return [self._row_to_entity(row) for row in rows]

    async def get_since(self, since: datetime) -> List[LogEntry]:
        sql = sa.text(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM dbo.observability_logs
            WHERE timestamp >= :since
            ORDER BY timestamp DESC, id DESC
            """
        )
        async with async_session() as session:
            result = await session.execute(sql, {"since": _naive(since)})
            rows = result.mappings().all()
        return [self._row_to_entity(row) for row in rows]

    async def search(
        self,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[LogEntry]:
        where, params = self._build_where(filters)
        params["limit"] = max(1, min(int(limit), 100000))
        params["offset"] = max(0, int(offset))

        if params["offset"]:
            sql = f"""
                SELECT {_SELECT_COLUMNS}
                FROM dbo.observability_logs
                {where}
                ORDER BY timestamp DESC, id DESC
                OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
            """
        else:
            sql = f"""
                SELECT TOP (:limit) {_SELECT_COLUMNS}
                FROM dbo.observability_logs
                {where}
                ORDER BY timestamp DESC, id DESC
            """

        async with async_session() as session:
            result = await session.execute(sa.text(sql), params)
            rows = result.mappings().all()
        return [self._row_to_entity(row) for row in rows]

    async def count(self, filters: Optional[Dict[str, Any]] = None) -> int:
        where, params = self._build_where(filters)
        sql = sa.text(
            f"SELECT COUNT(*) AS total FROM dbo.observability_logs {where}"
        )
        async with async_session() as session:
            result = await session.execute(sql, params)
            value = result.scalar()
        return int(value or 0)

    # ------------------------------------------------------------------
    # Agregaciones
    # ------------------------------------------------------------------
    async def count_by_category(self, since: datetime) -> Dict[str, int]:
        sql = sa.text(
            """
            SELECT category, COUNT(*) AS total
            FROM dbo.observability_logs
            WHERE timestamp >= :since
            GROUP BY category
            ORDER BY total DESC
            """
        )
        async with async_session() as session:
            result = await session.execute(sql, {"since": _naive(since)})
            rows = result.mappings().all()
        return {row["category"]: int(row["total"]) for row in rows}

    async def get_stats(self, days: int = 7) -> Dict[str, Any]:
        since = _naive(datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days))
        params = {"since": since}

        async with async_session() as session:
            totals_result = await session.execute(
                sa.text(
                    """
                    SELECT COUNT(*) AS total,
                           ISNULL(SUM(CASE WHEN level IN (N'error', N'critical')
                                           THEN 1 ELSE 0 END), 0) AS errors
                    FROM dbo.observability_logs
                    WHERE timestamp >= :since
                    """
                ),
                params,
            )
            totals = dict(totals_result.mappings().one())

            by_level_result = await session.execute(
                sa.text(
                    """
                    SELECT level, COUNT(*) AS total
                    FROM dbo.observability_logs
                    WHERE timestamp >= :since
                    GROUP BY level
                    ORDER BY total DESC
                    """
                ),
                params,
            )
            by_level = {
                row["level"]: int(row["total"])
                for row in by_level_result.mappings().all()
            }

            by_category_result = await session.execute(
                sa.text(
                    """
                    SELECT category, COUNT(*) AS total
                    FROM dbo.observability_logs
                    WHERE timestamp >= :since
                    GROUP BY category
                    ORDER BY total DESC
                    """
                ),
                params,
            )
            by_category = {
                row["category"]: int(row["total"])
                for row in by_category_result.mappings().all()
            }

            by_action_result = await session.execute(
                sa.text(
                    """
                    SELECT action, COUNT(*) AS total
                    FROM dbo.observability_logs
                    WHERE timestamp >= :since
                    GROUP BY action
                    ORDER BY total DESC
                    """
                ),
                params,
            )
            by_action = {
                row["action"]: int(row["total"])
                for row in by_action_result.mappings().all()
            }

            top_users_result = await session.execute(
                sa.text(
                    """
                    SELECT TOP (10) user_id AS _id, COUNT(*) AS count
                    FROM dbo.observability_logs
                    WHERE timestamp >= :since AND user_id IS NOT NULL
                    GROUP BY user_id
                    ORDER BY count DESC
                    """
                ),
                params,
            )
            top_users = [
                {"_id": row["_id"], "count": int(row["count"])}
                for row in top_users_result.mappings().all()
            ]

            top_ips_result = await session.execute(
                sa.text(
                    """
                    SELECT TOP (10) ip AS _id, COUNT(*) AS count
                    FROM dbo.observability_logs
                    WHERE timestamp >= :since AND ip IS NOT NULL
                    GROUP BY ip
                    ORDER BY count DESC
                    """
                ),
                params,
            )
            top_ips = [
                {"_id": row["_id"], "count": int(row["count"])}
                for row in top_ips_result.mappings().all()
            ]

        return {
            "period_days": days,
            "total": int(totals.get("total") or 0),
            "errors": int(totals.get("errors") or 0),
            "by_level": by_level,
            "by_category": by_category,
            "by_action": by_action,
            "top_users": top_users,
            "top_ips": top_ips,
        }

    async def get_user_timeline(
        self, user_id: str, days: int = 7
    ) -> List[Dict[str, Any]]:
        since = _naive(datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days))
        sql = sa.text(
            f"""
            SELECT CONVERT(varchar(10), timestamp, 23) AS fecha,
                   DATEPART(HOUR, timestamp) AS hora,
                   COUNT(*) AS total,
                   STRING_AGG(action, N'{_SEPARATOR}') AS actions,
                   STRING_AGG(ISNULL(ip, N''), N'{_SEPARATOR}') AS ips
            FROM dbo.observability_logs
            WHERE user_id = :user_id AND timestamp >= :since
            GROUP BY CONVERT(varchar(10), timestamp, 23), DATEPART(HOUR, timestamp)
            ORDER BY fecha DESC, hora DESC
            """
        )
        async with async_session() as session:
            result = await session.execute(sql, {"user_id": user_id, "since": since})
            rows = result.mappings().all()

        return [
            {
                "_id": {"date": row["fecha"], "hour": int(row["hora"])},
                "count": int(row["total"]),
                "actions": _split_agg(row["actions"]),
                "ips": list(dict.fromkeys(_split_agg(row["ips"]))),
            }
            for row in rows
        ]

    async def detect_brute_force_ongoing(
        self, threshold: int = 10
    ) -> List[Dict[str, Any]]:
        since = _naive(datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5))
        sql = sa.text(
            f"""
            SELECT TOP (50) ip AS _id,
                   COUNT(*) AS attempts,
                   STRING_AGG(DISTINCT user_id, N'{_SEPARATOR}') AS users,
                   MAX(timestamp) AS last_attempt
            FROM dbo.observability_logs
            WHERE category = N'security'
              AND action LIKE N'%FAILED%'
              AND ip IS NOT NULL
              AND timestamp >= :since
            GROUP BY ip
            HAVING COUNT(*) >= :threshold
            ORDER BY attempts DESC
            """
        )
        async with async_session() as session:
            result = await session.execute(
                sql, {"since": since, "threshold": int(threshold)}
            )
            rows = result.mappings().all()

        return [
            {
                "_id": row["_id"],
                "attempts": int(row["attempts"]),
                "users_targeted": _split_agg(row["users"]),
                "last_attempt": row["last_attempt"],
            }
            for row in rows
        ]

    async def get_security_dashboard(self) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        since_hour = _naive(now - timedelta(hours=1))
        since_day = _naive(now - timedelta(days=1))

        async with async_session() as session:
            last_hour_result = await session.execute(
                sa.text(
                    """
                    SELECT COUNT(*) AS count
                    FROM dbo.observability_logs
                    WHERE category = N'security' AND timestamp >= :since_hour
                    """
                ),
                {"since_hour": since_hour},
            )
            last_hour_count = int(last_hour_result.scalar() or 0)

            by_ip_result = await session.execute(
                sa.text(
                    """
                    SELECT TOP (10) ip AS _id, COUNT(*) AS count
                    FROM dbo.observability_logs
                    WHERE category = N'security'
                      AND ip IS NOT NULL
                      AND timestamp >= :since_day
                    GROUP BY ip
                    ORDER BY count DESC
                    """
                ),
                {"since_day": since_day},
            )
            by_ip = [
                {"_id": row["_id"], "count": int(row["count"])}
                for row in by_ip_result.mappings().all()
            ]

            by_action_result = await session.execute(
                sa.text(
                    """
                    SELECT action AS _id, COUNT(*) AS count
                    FROM dbo.observability_logs
                    WHERE category = N'security' AND timestamp >= :since_day
                    GROUP BY action
                    ORDER BY count DESC
                    """
                ),
                {"since_day": since_day},
            )
            by_action = [
                {"_id": row["_id"], "count": int(row["count"])}
                for row in by_action_result.mappings().all()
            ]

            timeline_result = await session.execute(
                sa.text(
                    """
                    SELECT DATEPART(HOUR, timestamp) AS hour, COUNT(*) AS count
                    FROM dbo.observability_logs
                    WHERE category = N'security' AND timestamp >= :since_day
                    GROUP BY DATEPART(HOUR, timestamp)
                    ORDER BY hour ASC
                    """
                ),
                {"since_day": since_day},
            )
            timeline = [
                {"_id": {"hour": int(row["hour"])}, "count": int(row["count"])}
                for row in timeline_result.mappings().all()
            ]

        return {
            "last_hour": [{"count": last_hour_count}],
            "by_ip": by_ip,
            "by_action": by_action,
            "timeline": timeline,
        }

    # ------------------------------------------------------------------
    # Alertas
    # ------------------------------------------------------------------
    async def save_alert(self, alert: Any) -> Any:
        if isinstance(alert, dict):
            source = alert
        else:
            metadata = getattr(alert, "metadata", None) or {}
            source = {
                "alert_type": getattr(alert, "alert_type", None),
                "severity": getattr(alert, "severity", None),
                "description": getattr(alert, "description", None)
                or (metadata.get("description") if isinstance(metadata, dict) else None),
                "metadata": metadata,
                "is_resolved": getattr(alert, "is_resolved", False),
                "created_at": getattr(alert, "created_at", None),
            }

        params = {
            "alert_type": _truncate(source.get("alert_type"), 100),
            "severity": _truncate(source.get("severity"), 20),
            "description": _truncate(source.get("description"), 500),
            "metadata": _json_dump(source.get("metadata")),
            "is_resolved": 1 if source.get("is_resolved") else 0,
            "created_at": _naive(source.get("created_at")) or datetime.now(timezone.utc).replace(tzinfo=None),
        }
        sql = sa.text(
            """
            INSERT INTO dbo.security_alerts
                (alert_type, severity, description, metadata, is_resolved, created_at)
            OUTPUT INSERTED.id
            VALUES
                (:alert_type, :severity, :description, :metadata, :is_resolved, :created_at)
            """
        )
        async with async_session() as session:
            result = await session.execute(sql, params)
            row = result.first()
            await session.commit()

        alert_id = int(row[0]) if row is not None else None
        if isinstance(alert, dict):
            stored = dict(alert)
            stored["id"] = alert_id
            return stored
        if alert_id is not None:
            try:
                alert.id = alert_id
            except Exception:
                pass
        return alert

    async def query_auditoria(self, limit: int = 100) -> List[Dict[str, Any]]:
        async with async_session() as session:
            resultado = await session.execute(
                sa.text(
                    """
                    SELECT TOP (:limit) id, tabla_afectada, accion, id_registro,
                           usuario_nombre, fecha, detalles
                    FROM dbo.auditoria
                    ORDER BY fecha DESC, id DESC
                    """
                ),
                {"limit": limit},
            )
            return [dict(fila) for fila in resultado.mappings().all()]

    async def get_alerts(
        self,
        severity: Optional[str] = None,
        resolved: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT TOP (:limit) id, alert_type, severity, description,
                   metadata, is_resolved, created_at
            FROM dbo.security_alerts
            WHERE is_resolved = :resolved
        """
        params: Dict[str, Any] = {
            "limit": max(1, min(int(limit), 1000)),
            "resolved": 1 if resolved else 0,
        }
        if severity:
            sql += " AND severity = :severity"
            params["severity"] = severity
        sql += " ORDER BY created_at DESC, id DESC"

        async with async_session() as session:
            result = await session.execute(sa.text(sql), params)
            rows = result.mappings().all()

        alerts: List[Dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            data["metadata"] = _json_load(data.get("metadata"))
            data["is_resolved"] = bool(data.get("is_resolved"))
            alerts.append(data)
        return alerts

    # ------------------------------------------------------------------
    # Mantenimiento
    # ------------------------------------------------------------------
    async def cleanup_old_logs(self, retention_days: int) -> int:
        """Ejecuta dbo.usp_cleanup_old_logs y devuelve los registros borrados."""
        sql = sa.text(
            """
            SET NOCOUNT ON;
            DECLARE @deleted_count INT = 0;
            EXEC dbo.usp_cleanup_old_logs
                @retention_days = :retention_days,
                @deleted_count = @deleted_count OUTPUT;
            SELECT @deleted_count AS deleted_count;
            """
        )
        async with async_session() as session:
            result = await session.execute(sql, {"retention_days": int(retention_days)})
            deleted = result.scalar()
            await session.commit()
        return int(deleted or 0)
