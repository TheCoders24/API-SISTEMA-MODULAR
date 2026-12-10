"""Repositorio de API Keys implementado sobre SQL Server (SQLAlchemy async)."""

import json
import logging
from datetime import datetime
from typing import Dict, List, Optional

import sqlalchemy as sa

from ...database.session import async_session
from ..domain.entities import APIKeyEntity
from ..domain.repository import APIKeyRepository

logger = logging.getLogger(__name__)

_COLUMNS = (
    "id, user_id, hashed_key, permissions, name, description, "
    "is_active, created_at, expires_at, last_used"
)

_INSERT_SQL = sa.text(f"""
    SET NOCOUNT ON;

    DECLARE @Inserted TABLE (
        id          INT,
        user_id     NVARCHAR(100),
        hashed_key  NVARCHAR(128),
        permissions NVARCHAR(MAX),
        name        NVARCHAR(100),
        description NVARCHAR(500),
        is_active   BIT,
        created_at  DATETIME2(0),
        expires_at  DATETIME2(0),
        last_used   DATETIME2(0)
    );

    INSERT INTO dbo.api_keys (
        user_id, hashed_key, permissions, name, description,
        is_active, created_at, expires_at, last_used
    )
    OUTPUT INSERTED.id, INSERTED.user_id, INSERTED.hashed_key,
           INSERTED.permissions, INSERTED.name, INSERTED.description,
           INSERTED.is_active, INSERTED.created_at, INSERTED.expires_at,
           INSERTED.last_used
    INTO @Inserted
    VALUES (
        :user_id, :hashed_key, :permissions, :name, :description,
        :is_active, :created_at, :expires_at, :last_used
    );

    SELECT {_COLUMNS} FROM @Inserted;
""")

_UPDATE_SQL = sa.text(f"""
    SET NOCOUNT ON;

    UPDATE dbo.api_keys
    SET user_id     = :user_id,
        hashed_key  = :hashed_key,
        permissions = :permissions,
        name        = :name,
        description = :description,
        is_active   = :is_active,
        created_at  = :created_at,
        expires_at  = :expires_at,
        last_used   = :last_used
    WHERE id = :id;
""")

_SELECT_BY_HASH_SQL = sa.text(f"""
    SELECT {_COLUMNS} FROM dbo.api_keys WHERE hashed_key = :hashed_key;
""")

_SELECT_BY_USER_SQL = sa.text(f"""
    SELECT {_COLUMNS}
    FROM dbo.api_keys
    WHERE user_id = :user_id
    ORDER BY created_at DESC, id DESC;
""")

_CLEANUP_SQL = sa.text("""
    SET NOCOUNT ON;

    DECLARE @deleted_count INT;
    EXEC dbo.usp_cleanup_expired_api_keys @deleted_count = @deleted_count OUTPUT;
    SELECT @deleted_count AS deleted_count;
""")

_STATS_SQL = sa.text("""
    SELECT
        COUNT(*) AS total_keys,
        SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_keys,
        SUM(CASE WHEN is_active = 0 THEN 1 ELSE 0 END) AS inactive_keys,
        SUM(CASE WHEN expires_at < :now THEN 1 ELSE 0 END) AS expired_keys
    FROM dbo.api_keys;
""")


class SQLServerAPIKeyRepository(APIKeyRepository):
    """Implementación asíncrona del repositorio sobre SQL Server."""

    async def create(self, api_key: APIKeyEntity) -> APIKeyEntity:
        params = self._to_params(api_key)
        async with async_session() as session:
            result = await session.execute(_INSERT_SQL, params)
            row = result.mappings().first()
            await session.commit()

        if row is None:
            raise RuntimeError("No se pudo insertar la API Key en SQL Server")

        saved = self._to_entity(dict(row))
        logger.debug("API Key persistida para user_id=%s", saved.user_id)
        return saved

    async def find_by_hashed_key(self, hashed_key: str) -> Optional[APIKeyEntity]:
        async with async_session() as session:
            result = await session.execute(
                _SELECT_BY_HASH_SQL, {"hashed_key": hashed_key}
            )
            row = result.mappings().first()

        return self._to_entity(dict(row)) if row is not None else None

    async def find_by_user_id(self, user_id: str) -> List[APIKeyEntity]:
        async with async_session() as session:
            result = await session.execute(
                _SELECT_BY_USER_SQL, {"user_id": str(user_id)}
            )
            rows = result.mappings().all()

        return [self._to_entity(dict(row)) for row in rows]

    async def update(self, api_key: APIKeyEntity) -> bool:
        if api_key.id is None:
            return False

        params = self._to_params(api_key)
        params["id"] = api_key.id
        async with async_session() as session:
            result = await session.execute(_UPDATE_SQL, params)
            updated = result.rowcount > 0
            await session.commit()

        logger.debug(
            "Actualización de API Key id=%s: %s", api_key.id, "ok" if updated else "sin cambios"
        )
        return updated

    async def delete_expired(self) -> int:
        async with async_session() as session:
            result = await session.execute(_CLEANUP_SQL)
            row = result.mappings().first()
            await session.commit()

        deleted = int(row["deleted_count"]) if row is not None else 0
        logger.info("Limpieza de API Keys expiradas: %d eliminadas", deleted)
        return deleted

    async def get_stats(self) -> Dict[str, int]:
        async with async_session() as session:
            result = await session.execute(_STATS_SQL, {"now": datetime.now()})
            row = result.mappings().first()

        if row is None:
            return {
                "total_keys": 0,
                "active_keys": 0,
                "inactive_keys": 0,
                "expired_keys": 0,
            }

        return {
            "total_keys": int(row["total_keys"] or 0),
            "active_keys": int(row["active_keys"] or 0),
            "inactive_keys": int(row["inactive_keys"] or 0),
            "expired_keys": int(row["expired_keys"] or 0),
        }

    # ------------------------------------------------------------------
    # MAPEO ENTIDAD <-> FILA SQL
    # ------------------------------------------------------------------
    @staticmethod
    def _to_params(api_key: APIKeyEntity) -> Dict[str, object]:
        return {
            "user_id": str(api_key.user_id),
            "hashed_key": api_key.hashed_key,
            "permissions": json.dumps(
                list(api_key.permissions or ["default"]), ensure_ascii=False
            ),
            "name": api_key.name,
            "description": api_key.description,
            "is_active": int(bool(api_key.is_active)),
            "created_at": api_key.created_at,
            "expires_at": api_key.expires_at,
            "last_used": api_key.last_used,
        }

    @staticmethod
    def _to_entity(row: Dict[str, object]) -> APIKeyEntity:
        raw_permissions = row.get("permissions")
        if isinstance(raw_permissions, str):
            try:
                permissions = json.loads(raw_permissions)
            except (TypeError, ValueError):
                permissions = ["default"]
            if not isinstance(permissions, list):
                permissions = [str(permissions)]
        elif raw_permissions:
            permissions = list(raw_permissions)
        else:
            permissions = ["default"]

        return APIKeyEntity(
            id=int(row["id"]) if row.get("id") is not None else None,
            user_id=str(row["user_id"]),
            hashed_key=str(row["hashed_key"]),
            permissions=permissions,
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            is_active=bool(row["is_active"]),
            last_used=row.get("last_used"),
            name=row.get("name"),
            description=row.get("description"),
        )
