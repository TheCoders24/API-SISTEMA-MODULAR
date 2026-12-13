"""Repositorios de seguridad. Todo se persiste en SQL Server."""

from datetime import datetime, timedelta, timezone
from typing import Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from .db_sqlserver import BadAttemptModel, BlockedIPModel, async_session


def _attempt_window() -> timedelta:
    return timedelta(minutes=max(1, int(settings.SECURITY_WINDOW_MINUTES)))


def _block_duration() -> timedelta:
    return timedelta(minutes=max(1, int(settings.SECURITY_BLOCK_DURATION_MINUTES)))


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class BadAttemptRepository:
    async def increment(self, ip: str, route: str) -> None:
        """UPSERT atomico: evita perder incrementos bajo concurrencia."""
        ahora = _utcnow()
        window_minutes = max(1, int(settings.SECURITY_WINDOW_MINUTES))
        async with async_session() as session:
            await session.execute(
                sa.text(
                    """
                    MERGE dbo.bad_attempts WITH (HOLDLOCK) AS t
                    USING (SELECT :ip AS ip, :route AS route, :now AS now) AS s
                        ON t.ip = s.ip AND t.route = s.route
                    WHEN MATCHED THEN
                        UPDATE SET
                            attempts = CASE WHEN t.window_expires_at < s.now THEN 1
                                            ELSE t.attempts + 1 END,
                            window_expires_at = CASE WHEN t.window_expires_at < s.now
                                                     THEN DATEADD(MINUTE, :window_minutes, s.now)
                                                     ELSE t.window_expires_at END,
                            last_attempt = s.now
                    WHEN NOT MATCHED THEN
                        INSERT (ip, route, attempts, window_expires_at, last_attempt)
                        VALUES (s.ip, s.route, 1, DATEADD(MINUTE, :window_minutes, s.now), s.now);
                    """
                ),
                {"ip": ip, "route": route, "now": ahora, "window_minutes": window_minutes},
            )
            await session.commit()

    async def get_attempts(self, ip: str, route: str) -> int:
        async with async_session() as session:
            attempt = await session.get(BadAttemptModel, {"ip": ip, "route": route})
            return attempt.attempts if attempt else 0

    async def list_attempts(self, limit: int = 200):
        async with async_session() as session:
            res = await session.execute(
                sa.text(
                    """
                    SELECT TOP (:limit) ip, route, attempts, window_expires_at, last_attempt
                    FROM dbo.bad_attempts
                    ORDER BY last_attempt DESC
                    """
                ),
                {"limit": limit},
            )
            return [dict(r._mapping) for r in res.mappings()]

    async def clear(self, ip: str | None = None) -> int:
        async with async_session() as session:
            if ip:
                res = await session.execute(sa.text("DELETE FROM dbo.bad_attempts WHERE ip = :ip"), {"ip": ip})
            else:
                res = await session.execute(sa.text("DELETE FROM dbo.bad_attempts"))
            await session.commit()
            return int(res.rowcount or 0)


class BlockedIPRepository:
    async def block(self, ip: str) -> None:
        async with async_session() as session:
            existing = await session.get(BlockedIPModel, ip)
            if existing:
                existing.blocked_until = _utcnow() + BLOCK_DURATION
                existing.reason = "Superó límite de intentos"
            else:
                session.add(
                    BlockedIPModel(
                        ip=ip,
                        blocked_until=_utcnow() + _block_duration(),
                        reason="Superó límite de intentos",
                    )
                )
            await session.commit()

    async def is_blocked(self, ip: str) -> bool:
        async with async_session() as session:
            blocked = await session.get(BlockedIPModel, ip)
            return bool(blocked and blocked.blocked_until and blocked.blocked_until > _utcnow())

    async def list_blocked(self, limit: int = 200):
        async with async_session() as session:
            res = await session.execute(
                sa.text(
                    """
                    SELECT TOP (:limit) ip, reason, blocked_until
                    FROM dbo.blocked_ips
                    ORDER BY blocked_until DESC
                    """
                ),
                {"limit": limit},
            )
            return [dict(r._mapping) for r in res.mappings()]

    async def unblock(self, ip: str) -> int:
        async with async_session() as session:
            res = await session.execute(
                sa.text("DELETE FROM dbo.blocked_ips WHERE ip = :ip"),
                {"ip": ip},
            )
            await session.commit()
            return int(res.rowcount or 0)


class LogRepository:
    """Antes usaba MongoDB; ahora inserta en dbo.suspicious_logs."""

    async def save_suspicious(
        self,
        ip: str,
        route: str,
        payload: str,
        method: str = "POST",
        pattern: str = "SQL Injection / XSS",
    ) -> None:
        async with async_session() as session:
            await session.execute(
                sa.text(
                    """
                    INSERT INTO dbo.suspicious_logs
                        (ip, route, method, pattern, payload_snippet, created_at)
                    VALUES
                        (:ip, :route, :method, :pattern, :snippet, :created_at)
                    """
                ),
                {
                    "ip": ip,
                    "route": route[:500],
                    "method": method,
                    "pattern": pattern,
                    "snippet": payload[:2000],
                    "created_at": _utcnow(),
                },
            )
            await session.commit()

    async def get_recent(self, ip: Optional[str] = None, limit: int = 100):
        async with async_session() as session:
            sql = """
                SELECT TOP (:limit) id, ip, route, method, pattern,
                       payload_snippet, created_at
                FROM dbo.suspicious_logs
            """
            params = {"limit": limit}
            if ip:
                sql += " WHERE ip = :ip"
                params["ip"] = ip
            sql += " ORDER BY created_at DESC"
            result = await session.execute(sa.text(sql), params)
            return [dict(row) for row in result.mappings()]
