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
                await conn.execute(
                    "DELETE FROM dbo.rate_limits WHERE period_end < :now",
                    {"now": current_time},
                )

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
