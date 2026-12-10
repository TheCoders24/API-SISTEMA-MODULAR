<<<<<<< HEAD
from datetime import datetime, timedelta
from typing import Dict, Optional
import asyncio
import logging
from ....core.config import settings
from ..database.postgres_manager import postgres_manager

logger = logging.getLogger(__name__)

class RateLimiter:
    async def is_rate_limited(self, identifier: str, limit: int, period: int = 60) -> bool:
        """Check if rate limit is exceeded using PostgreSQL"""
        current_time = datetime.now()
        period_start = current_time - timedelta(seconds=period)
        
        try:
            async with postgres_manager.get_connection() as conn:
                # Clean old entries
                await conn.execute(
                    "DELETE FROM rate_limits WHERE period_end < $1",
                    current_time
                )
                
                # Count events in current period
                count = await conn.fetchval('''
                    SELECT SUM(count) FROM rate_limits 
                    WHERE identifier = $1 AND event_type = $2 
                    AND period_start >= $3
                ''', identifier, 'request', period_start)
                
                count = count or 0
                
                if count >= limit:
                    return True
                
                # Insert new rate limit entry
                await conn.execute('''
                    INSERT INTO rate_limits 
                    (identifier, event_type, period_start, period_end)
                    VALUES ($1, $2, $3, $4)
                ''', identifier, 'request', period_start, current_time)
                
                return False
                
        except Exception as e:
            logger.error(f"Rate limiting error: {e}")
            return False

rate_limiter = RateLimiter()
=======
import logging
from datetime import datetime, timedelta, timezone

from ..database.sqlserver_manager import sqlserver_manager

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RateLimiter:
    async def is_rate_limited(self, identifier: str, limit: int, period: int = 60) -> bool:
        """Comprueba el límite de eventos usando ``dbo.rate_limits``."""
        current_time = utc_now()
        period_start = current_time - timedelta(seconds=period)
        period_end = current_time + timedelta(seconds=period)

        try:
            async with sqlserver_manager.get_connection() as conn:
                # La limpieza de filas vencidas la hace el job de mantenimiento.
                count = await conn.fetchval(
                    """
                    SELECT ISNULL(SUM([count]), 0)
                    FROM dbo.rate_limits
                    WHERE identifier = :identifier
                      AND event_type = :event_type
                      AND created_at >= :period_start
                    """,
                    {
                        "identifier": identifier,
                        "event_type": "request",
                        "period_start": period_start,
                    },
                )

                count = count or 0
                if count >= limit:
                    return True

                await conn.execute(
                    """
                    INSERT INTO dbo.rate_limits
                        (identifier, event_type, [count], period_start, period_end, created_at)
                    VALUES
                        (:identifier, :event_type, 1, :period_start, :period_end, :created_at)
                    """,
                    {
                        "identifier": identifier,
                        "event_type": "request",
                        "period_start": period_start,
                        "period_end": period_end,
                        "created_at": current_time,
                    },
                )

                return False

        except Exception as e:
            logger.error("Error en rate limiting: %s", e)
            return False


rate_limiter = RateLimiter()
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
