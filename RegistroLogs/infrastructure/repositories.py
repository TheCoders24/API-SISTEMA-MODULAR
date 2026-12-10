<<<<<<< HEAD
from ..infrastructure.db_postgres import BadAttemptModel, BlockedIPModel, async_session
from ..infrastructure.db_mongo import db
from datetime import datetime, timedelta
=======
"""Repositorios de seguridad. Todo se persiste en SQL Server."""

from datetime import datetime, timedelta, timezone
from typing import Optional

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from .db_sqlserver import BadAttemptModel, BlockedIPModel, async_session
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

ATTEMPT_WINDOW = timedelta(minutes=30)
ATTEMPT_THRESHOLD = 10
BLOCK_DURATION = timedelta(hours=1)

<<<<<<< HEAD
# PostgreSQL
class BadAttemptRepository:
    async def increment(self, ip: str, route: str):
        async with async_session() as session:
            attempt = await session.get(BadAttemptModel, {"ip": ip, "route": route})
            now = datetime.utcnow()
            if attempt:
                if attempt.window_expires_at < now:
                    attempt.attempts = 1
                    attempt.window_expires_at = now + ATTEMPT_WINDOW
                else:
                    attempt.attempts += 1
                attempt.last_attempt = now
            else:
                attempt = BadAttemptModel(
                    ip=ip,
                    route=route,
                    attempts=1,
                    window_expires_at=now + ATTEMPT_WINDOW,
                    last_attempt=now
                )
                session.add(attempt)
=======

def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class BadAttemptRepository:
    async def increment(self, ip: str, route: str) -> None:
        """UPSERT atómico: evita perder incrementos bajo concurrencia."""
        ahora = _utcnow()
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
                                                     THEN DATEADD(MINUTE, 30, s.now)
                                                     ELSE t.window_expires_at END,
                            last_attempt = s.now
                    WHEN NOT MATCHED THEN
                        INSERT (ip, route, attempts, window_expires_at, last_attempt)
                        VALUES (s.ip, s.route, 1, DATEADD(MINUTE, 30, s.now), s.now);
                    """
                ),
                {"ip": ip, "route": route, "now": ahora},
            )
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            await session.commit()

    async def get_attempts(self, ip: str, route: str) -> int:
        async with async_session() as session:
            attempt = await session.get(BadAttemptModel, {"ip": ip, "route": route})
            return attempt.attempts if attempt else 0

<<<<<<< HEAD
class BlockedIPRepository:
    async def block(self, ip: str):
        async with async_session() as session:
            now = datetime.utcnow()
            blocked = BlockedIPModel(
                ip=ip,
                blocked_until=now + BLOCK_DURATION,
                reason="Superó límite de intentos"
            )
            session.add(blocked)
=======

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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            await session.commit()

    async def is_blocked(self, ip: str) -> bool:
        async with async_session() as session:
<<<<<<< HEAD
            blocked = await session.get(BlockedIPModel, {"ip": ip})
            if blocked and blocked.blocked_until > datetime.utcnow():
                return True
            return False

# MongoDB
class LogRepository:
    async def save_suspicious(self, ip: str, route: str, payload: str, method: str = "POST"):
        snippet = payload[:200]
        pattern = "SQL Injection / XSS"  # ejemplo básico
        log_entry = {
            "ip": ip,
            "route": route,
            "method": method,
            "pattern": pattern,
            "payload_snippet": snippet,
            "created_at": datetime.utcnow()
        }
        await db.suspicious_logs.insert_one(log_entry)
=======
            blocked = await session.get(BlockedIPModel, ip)
            return bool(blocked and blocked.blocked_until and blocked.blocked_until > _utcnow())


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
            return [dict(row._mapping) for row in result.mappings()]
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
