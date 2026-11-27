"""Contrato del repositorio de API Keys (puerto de dominio)."""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from .entities import APIKeyEntity


class APIKeyRepository(ABC):
    """Interfaz abstracta de persistencia para API Keys."""

    @abstractmethod
    async def create(self, api_key: APIKeyEntity) -> APIKeyEntity:
        """Persiste una clave nueva y devuelve la entidad con su id asignado."""

    @abstractmethod
    async def find_by_hashed_key(self, hashed_key: str) -> Optional[APIKeyEntity]:
        """Busca una clave por el hash de la clave en bruto."""

    @abstractmethod
    async def find_by_user_id(self, user_id: str) -> List[APIKeyEntity]:
        """Devuelve todas las claves pertenecientes a un usuario."""

    @abstractmethod
    async def update(self, api_key: APIKeyEntity) -> bool:
        """Actualiza una clave existente; devuelve True si se modificó."""

    @abstractmethod
    async def delete_expired(self) -> int:
        """Elimina las claves vencidas y devuelve la cantidad borrada."""

    @abstractmethod
    async def get_stats(self) -> Dict[str, int]:
        """Devuelve contadores agregados de las claves almacenadas."""
