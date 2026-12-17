"""Cache compartido en SQL Server con TTL, métricas y degradación segura.

Multi-instancia: usa dbo.cache_entries como almacenamiento compartido.
Si CACHE_ENABLED es false o la tabla no está disponible, opera en modo miss.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Awaitable, Callable

import sqlalchemy as sa

from .config import settings
from .metrics import CACHE_ERRORS, CACHE_LATENCY, observe_cache

logger = logging.getLogger(__name__)


class CacheManager:
    def __init__(self) -> None:
        self._enabled = bool(getattr(settings, "CACHE_ENABLED", False))
        self._name = "sql"

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def connect(self) -> None:
        self._enabled = bool(getattr(settings, "CACHE_ENABLED", False))
        if not self._enabled:
            logger.info("Cache deshabilitado (CACHE_ENABLED=false)")
            return
        # Verificación best-effort de tabla
        try:
            from ..database.session import async_session

            async with async_session() as session:
                await session.execute(sa.text("SELECT TOP 1 cache_key FROM dbo.cache_entries"))
            logger.info("Cache SQL Server habilitado")
        except Exception as e:
            self._enabled = False
            logger.warning("Cache SQL no disponible, modo degradado: %s", e)

    async def close(self) -> None:
        return None

    async def get_json(self, key: str) -> Any | None:
        if not self.enabled:
            return None
        t0 = time.perf_counter()
        try:
            from ..database.session import async_session

            async with async_session() as session:
                row = (
                    await session.execute(
                        sa.text(
                            """
                            SELECT payload
                            FROM dbo.cache_entries
                            WHERE cache_key = :k AND expires_at > SYSUTCDATETIME()
                            """
                        ),
                        {"k": key},
                    )
                ).mappings().first()
            hit = row is not None
            observe_cache(self._name, hit, time.perf_counter() - t0)
            if not hit:
                return None
            return json.loads(row["payload"])
        except Exception as e:
            CACHE_ERRORS.labels(cache=self._name).inc()
            logger.debug("Cache GET error %s: %s", key, e)
            return None

    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> bool:
        if not self.enabled:
            return False
        t0 = time.perf_counter()
        try:
            from ..database.session import async_session

            payload = json.dumps(value, ensure_ascii=False, default=str)
            ttl_sec = max(1, int(ttl or getattr(settings, "CACHE_DEFAULT_TTL", 60)))
            async with async_session() as session:
                await session.execute(
                    sa.text(
                        """
                        MERGE dbo.cache_entries AS target
                        USING (SELECT :k AS cache_key) AS src
                        ON target.cache_key = src.cache_key
                        WHEN MATCHED THEN
                            UPDATE SET payload = :payload,
                                       expires_at = DATEADD(SECOND, :ttl, SYSUTCDATETIME()),
                                       updated_at = SYSUTCDATETIME()
                        WHEN NOT MATCHED THEN
                            INSERT (cache_key, payload, expires_at, created_at, updated_at)
                            VALUES (:k, :payload, DATEADD(SECOND, :ttl, SYSUTCDATETIME()), SYSUTCDATETIME(), SYSUTCDATETIME());
                        """
                    ),
                    {"k": key, "payload": payload, "ttl": ttl_sec},
                )
                await session.commit()
            CACHE_LATENCY.labels(cache=self._name, op="set").observe(time.perf_counter() - t0)
            return True
        except Exception as e:
            CACHE_ERRORS.labels(cache=self._name).inc()
            logger.debug("Cache SET error %s: %s", key, e)
            return False

    async def delete(self, *keys: str) -> int:
        if not self.enabled or not keys:
            return 0
        try:
            from ..database.session import async_session

            async with async_session() as session:
                res = await session.execute(
                    sa.text("DELETE FROM dbo.cache_entries WHERE cache_key IN :keys").bindparams(
                        sa.bindparam("keys", expanding=True)
                    ),
                    {"keys": list(keys)},
                )
                await session.commit()
                return int(res.rowcount or 0)
        except Exception as e:
            CACHE_ERRORS.labels(cache=self._name).inc()
            logger.debug("Cache DEL error: %s", e)
            return 0

    async def invalidate_prefix(self, prefix: str, limit: int = 200) -> int:
        if not self.enabled:
            return 0
        try:
            from ..database.session import async_session

            async with async_session() as session:
                res = await session.execute(
                    sa.text(
                        """
                        DELETE TOP (:limit) FROM dbo.cache_entries
                        WHERE cache_key LIKE :prefix
                        """
                    ),
                    {"prefix": f"{prefix}%", "limit": max(1, int(limit))},
                )
                await session.commit()
                return int(res.rowcount or 0)
        except Exception as e:
            CACHE_ERRORS.labels(cache=self._name).inc()
            logger.debug("Cache invalidate_prefix error %s: %s", prefix, e)
            return 0


cache_manager = CacheManager()


def should_bypass_cache(request: Any = None) -> bool:
    token = getattr(settings, "CACHE_BYPASS_TOKEN", None)
    if not token or request is None:
        return False
    supplied = request.headers.get("X-Cache-Bypass") or request.query_params.get("nocache")
    return bool(supplied and supplied == token)


async def cached_json(key: str, ttl: int, loader: Callable[[], Awaitable[Any]], bypass: bool = False) -> Any:
    if bypass:
        return await loader()
    cached = await cache_manager.get_json(key)
    if cached is not None:
        return cached
    value = await loader()
    await cache_manager.set_json(key, value, ttl)
    return value
