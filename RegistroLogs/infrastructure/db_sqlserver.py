"""Acceso a la base SQL Server compartida para RegistroLogs.

Los modelos ahora viven en ``database.models``; este módulo conserva los
nombres históricos que importa ``repositories.py``.
"""

from ...database.base import Base
from ...database.models import BadAttemptModel, BlockedIPModel
from ...database.session import async_session, engine

__all__ = ["Base", "BadAttemptModel", "BlockedIPModel", "async_session", "engine"]


async def init_db():
    """Crea las tablas de seguridad si no existen (idempotente)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
