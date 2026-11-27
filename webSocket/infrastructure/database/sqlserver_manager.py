"""Acceso a SQL Server para el módulo WebSocket.

Sustituye al antiguo gestor: usa la sesión asíncrona global de ``database.session``
y expone un wrapper con la interfaz que esperan los llamadores
(``fetchrow`` / ``fetch`` / ``fetchval`` / ``execute``).
"""

import logging
import sqlalchemy as sa
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Dict, List, Mapping, Optional, Sequence, Union

from ....database.session import async_session

logger = logging.getLogger(__name__)

Params = Optional[Union[Mapping[str, Any], Sequence[Any]]]


class SQLServerConnection:
    """Wrapper ligero sobre ``AsyncSession`` compatible con la API anterior."""

    def __init__(self, session):
        self._session = session
        self.last_rowcount = -1

    @staticmethod
    def _prepare(params: Sequence[Any]) -> Dict[str, Any]:
        """Convierte los parámetros a dict para los marcadores ``:nombre``."""
        if not params:
            return {}
        if len(params) == 1:
            first = params[0]
            if isinstance(first, Mapping):
                return dict(first)
            if isinstance(first, (list, tuple)):
                params = tuple(first)
            else:
                return {"p1": first}
        return {f"p{index}": value for index, value in enumerate(params, start=1)}

    async def fetchrow(self, query: str, *params: Any) -> Optional[Dict[str, Any]]:
        """Devuelve la primera fila como dict (o ``None``)."""
        result = await self._session.execute(sa.text(query), self._prepare(params))
        row = result.mappings().first()
        return dict(row) if row is not None else None

    async def fetch(self, query: str, *params: Any) -> List[Dict[str, Any]]:
        """Devuelve todas las filas como lista de dicts."""
        result = await self._session.execute(sa.text(query), self._prepare(params))
        return [dict(row) for row in result.mappings().all()]

    async def fetchval(self, query: str, *params: Any) -> Any:
        """Devuelve el primer valor de la primera columna."""
        result = await self._session.execute(sa.text(query), self._prepare(params))
        return result.scalar()

    async def execute(self, query: str, *params: Any) -> int:
        """Ejecuta una sentencia, hace commit y devuelve las filas afectadas."""
        result = await self._session.execute(sa.text(query), self._prepare(params))
        await self._session.commit()
        self.last_rowcount = result.rowcount
        return result.rowcount


class SQLServerManager:
    """Fábrica de conexiones asíncronas sobre el pool global de la aplicación."""

    @classmethod
    @asynccontextmanager
    async def get_connection(cls) -> AsyncGenerator[SQLServerConnection, None]:
        async with async_session() as session:
            connection = SQLServerConnection(session)
            try:
                yield connection
            except Exception:
                await session.rollback()
                raise

    @classmethod
    async def close_pool(cls) -> None:
        """El engine lo gestiona ``database.session``; no se cierra aquí."""
        logger.debug("SQLServerManager.close_pool() no-op: engine global compartido")


sqlserver_manager = SQLServerManager()
