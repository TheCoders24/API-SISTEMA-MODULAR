"""Repositorios de seguridad. Todo se persiste en SQL Server."""

from datetime import datetime, timedelta, timezone
from typing import Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from .db_sqlserver import BadAttemptModel, BlockedIPModel, async_session

ATTEMPT_WINDOW = timedelta(minutes=30)
ATTEMPT_THRESHOLD = 10
BLOCK_DURATION = timedelta(hours=1)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class BadAttemptRepository:
    async def increment(self, ip: str, route: str) -> None:
        async with async_session() as session:
            attempt = await session.get(BadAttemptModel, {"ip": ip, "route": route})
            now = _utcnow()
            if attempt:
                if attempt.window_expires_at and attempt.window_expires_at < now:
                    attempt.attempts = 1
                    attempt.window_expires_at = now + ATTEMPT_WINDOW
                else:
                    attempt.attempts += 1
                attempt.last_attempt = now
            else:
                session.add(
                    BadAttemptModel(
                        ip=ip,
                        route=route,
                        attempts=1,
                        window_expires_at=now + ATTEMPT_WINDOW,
                        last_attempt=now,
                    )
                )
            await session.commit()

    async def get_attempts(self, ip: str, route: str) -> int:
        async with async_session() as session:
            attempt = await session.get(BadAttemptModel, {"ip": ip, "route": route})
            return attempt.attempts if attempt else 0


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
                        blocked_until=_utcnow() + BLOCK_DURATION,
                        reason="Superó límite de intentos",
                    )
                )
            await session.commit()

    async def is_blocked(self, ip: str) -> bool:
        async with async_session() as session:
            blocked = await session.get(BlockedIPModel, ip)
            return bool(blocked and blocked.blocked_until and blocked.blocked_until > _utcnow())


class LogRepository:
    """Antes usaba MongoDB; ahora inserta en dbo.suspicious_logs."""

    async def save_suspicious(
        self, ip: str, route: str, payload: str, method: str = "POST"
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
                    "pattern": "SQL Injection / XSS",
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
            return [dict(row._mapping) for row in result.mappings()]
