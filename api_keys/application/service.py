"""Servicio de aplicación para crear, validar y administrar API Keys.

La limpieza de claves vencidas NO se programa por request: solo se ejecuta
de forma explícita mediante ``force_cleanup()`` (endpoint /cleanup o startup).
"""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from ..domain.entities import APIKeyEntity
from ..domain.repository import APIKeyRepository

logger = logging.getLogger(__name__)


class APIKeyService:
    """Casos de uso del módulo de API Keys."""

    def __init__(self, repository: APIKeyRepository):
        self.repository = repository

    # ------------------------------------------------------------------
    # CREACIÓN
    # ------------------------------------------------------------------
    async def create_key(
        self,
        user_id: str,
        permissions: Optional[List[str]] = None,
        expires_in_days: int = 30,
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Genera una clave, guarda solo su hash y devuelve la clave en bruto.

        La clave en bruto se devuelve únicamente en esta respuesta; nunca se
        persiste ni se incluye en los logs.
        """
        raw_key = secrets.token_urlsafe(32)
        hashed_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        now = datetime.now()

        scopes = list(permissions or ["default"])
        permitidos = {"default", "read", "write", "manage:api_keys", "admin"}
        no_validos = [s for s in scopes if s not in permitidos]
        if no_validos:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Scopes no permitidos: {', '.join(no_validos)}",
            )

        entity = APIKeyEntity(
            id=None,
            user_id=str(user_id),
            hashed_key=hashed_key,
            permissions=scopes,
            created_at=now,
            expires_at=now + timedelta(days=expires_in_days),
            is_active=True,
            name=name,
            description=description,
        )

        saved = await self.repository.create(entity)
        logger.info("API Key creada para user_id=%s (id=%s)", saved.user_id, saved.id)

        return {
            "key_id": saved.id,
            "user_id": saved.user_id,
            "raw_key": raw_key,
            "expires_at": saved.expires_at,
            "permissions": saved.permissions,
            "is_active": saved.is_active,
        }

    # ------------------------------------------------------------------
    # VALIDACIÓN
    # ------------------------------------------------------------------
    async def validate_key(self, key: str) -> Optional[Dict[str, Any]]:
        """Valida una clave por su hash y actualiza ``last_used``."""
        hashed_key = hashlib.sha256(key.encode("utf-8")).hexdigest()
        entity = await self.repository.find_by_hashed_key(hashed_key)

        if entity is None or not entity.is_valid():
            logger.warning("Intento de validación con API Key inválida o expirada")
            return None

        entity.last_used = datetime.now()
        await self.repository.update(entity)
        logger.debug("API Key id=%s validada correctamente", entity.id)
        return self._to_info(entity)

    # ------------------------------------------------------------------
    # CONSULTAS Y MANTENIMIENTO
    # ------------------------------------------------------------------
    async def get_user_keys(self, user_id: str) -> List[Dict[str, Any]]:
        """Lista las claves de un usuario sin exponer hashes."""
        entities = await self.repository.find_by_user_id(str(user_id))
        return [self._to_info(entity) for entity in entities]

    async def force_cleanup(self) -> int:
        """Elimina de forma explícita las claves vencidas."""
        return await self.repository.delete_expired()

    async def get_stats(self) -> Dict[str, Any]:
        """Devuelve estadísticas agregadas de las claves."""
        return await self.repository.get_stats()

    @staticmethod
    def _to_info(entity: APIKeyEntity) -> Dict[str, Any]:
        """Serializa una entidad sin incluir el hash de la clave."""
        return {
            "id": entity.id,
            "user_id": entity.user_id,
            "permissions": entity.permissions,
            "created_at": entity.created_at,
            "expires_at": entity.expires_at,
            "is_active": entity.is_active,
            "last_used": entity.last_used,
            "name": entity.name,
            "description": entity.description,
        }
