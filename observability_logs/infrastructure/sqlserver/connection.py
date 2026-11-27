"""Conexión singleton a SQL Server para el módulo de observabilidad.

La sesión asíncrona es la misma que usa el resto de la aplicación
(``database/session.py``); aquí sólo se expone un punto de acceso único y una
verificación rápida mediante ``SELECT 1``.
"""

from typing import Optional

import sqlalchemy as sa

try:  # observability_logs importado como subpaquete del proyecto
    from ....database.session import async_session, engine
except Exception:  # observability_logs importado como paquete de primer nivel
    from database.session import async_session, engine


async def _noop() -> None:
    return None


class _AwaitableNone:
    """Resultado invisible que admite ``await conn.close()``."""

    def __await__(self):
        return _noop().__await__()


class _ConnectionState:
    """Bool liviano que también puede esperarse (``await conn.is_connected()``)."""

    __slots__ = ("_connection", "_cached")

    def __init__(self, connection: "SQLServerConnection", cached: bool):
        self._connection = connection
        self._cached = bool(cached)

    def __bool__(self) -> bool:
        return self._cached

    def __await__(self):
        return self._connection.verify_connection().__await__()

    def __repr__(self) -> str:
        return repr(self._cached)


class SQLServerConnection:
    """Singleton liviano: no crea un engine propio, reutiliza ``database.session``."""

    _instance: Optional["SQLServerConnection"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._config = None
        self._last_check: Optional[bool] = None

    def initialize(self, config=None) -> "SQLServerConnection":
        """Mantiene la configuración (el engine ya vive en database.session)."""
        self._config = config
        return self

    @property
    def engine(self):
        return engine

    @property
    def session_factory(self):
        return async_session

    # ------------------------------------------------------------------
    # Verificación real (SELECT 1) con la sesión asíncrona compartida
    # ------------------------------------------------------------------
    async def verify_connection(self) -> bool:
        try:
            async with async_session() as session:
                result = await session.execute(sa.text("SELECT 1"))
                ok = result.scalar() == 1
            self._last_check = ok
            return ok
        except Exception:
            self._last_check = False
            return False

    async def is_connected_async(self) -> bool:
        """Alias explícito para quien prefiera esperar la comprobación."""
        return await self.verify_connection()

    def is_connected(self) -> _ConnectionState:
        """Estado rápido y no bloqueante (admite uso con o sin ``await``).

        ``if conn.is_connected():`` usa el último resultado conocido (o la
        existencia del engine). ``await conn.is_connected()`` ejecuta un
        ``SELECT 1`` real. Para comprobar explícitamente usar
        ``await conn.verify_connection()``.
        """
        cached = self._last_check if self._last_check is not None else (engine is not None)
        return _ConnectionState(self, cached)

    def close(self) -> _AwaitableNone:
        """No dispone el engine compartido (main.py ya cierra ``engine``)."""
        self._last_check = False
        return _AwaitableNone()

    async def aclose(self):
        self.close()


# Singleton
sqlserver_connection = SQLServerConnection()
