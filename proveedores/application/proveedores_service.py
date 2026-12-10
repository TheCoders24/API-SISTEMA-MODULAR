<<<<<<< HEAD
from ..infrastructure.proveedores_repository import ProveedoresRepository
from ..domain.schemas import ProveedorCreate, ProveedorUpdate
from typing import Optional, List
from fastapi import HTTPException

class ProveedoresService:
    def __init__(self, proveedores_repository: ProveedoresRepository):
        self.proveedores_repository = proveedores_repository

    async def obtener_proveedores(self, skip: int = 0, limit: int = 100):
        return await self.proveedores_repository.listar_proveedores(skip=skip, limit=limit)

    async def obtener_proveedor_por_id(self, proveedor_id: int):
        return await self.proveedores_repository.obtener_por_id(proveedor_id)

    async def crear_proveedor(self, proveedor_data):
        return await self.proveedores_repository.crear(proveedor_data)

    async def actualizar_proveedor(self, proveedor_id: int, proveedor_data):
        return await self.proveedores_repository.actualizar(proveedor_id, proveedor_data)

    async def eliminar_proveedor(self, proveedor_id: int):
        return await self.proveedores_repository.eliminar(proveedor_id)

    async def verificar_proveedor_existente(self, nombre: str):
        return await self.proveedores_repository.existe_proveedor(nombre)

    async def buscar_proveedores_por_nombre(self, nombre: str):
        return await self.proveedores_repository.buscar_por_nombre(nombre)
=======
"""Servicios de aplicación del módulo proveedores (Clean Architecture).

TAREA 4: ``actualizar_proveedor`` NUNCA devuelve ``None``. Si la entidad no
existe lanza ``EntityNotFoundError`` y el handler global responde 404 RFC 7807.
"""

from __future__ import annotations

import logging
from typing import List, Optional

try:  # importado como subpaquete del proyecto
    from ...shared.domain.exceptions import EntityNotFoundError
except ImportError:  # importado como paquete de primer nivel
    from shared.domain.exceptions import EntityNotFoundError

from ..domain.models import Proveedores
from ..domain.schemas import ProveedorCreate, ProveedorUpdate
from ..infrastructure.proveedores_repository import ProveedoresRepository

logger: logging.Logger = logging.getLogger(__name__)


class ProveedoresService:
    """Casos de uso de proveedores; sin FastAPI ni SQLAlchemy en la firma."""

    def __init__(self, proveedores_repository: ProveedoresRepository) -> None:
        self.proveedores_repository = proveedores_repository

    async def obtener_proveedores(
        self, skip: int = 0, limit: int = 100
    ) -> List[Proveedores]:
        """Lista proveedores con paginación."""
        return await self.proveedores_repository.listar_proveedores(skip=skip, limit=limit)

    async def obtener_proveedor_por_id(
        self, proveedor_id: int
    ) -> Proveedores:
        """Devuelve un proveedor o lanza 404 de dominio."""
        proveedor: Optional[Proveedores] = (
            await self.proveedores_repository.obtener_por_id(proveedor_id)
        )
        if proveedor is None:
            raise EntityNotFoundError("Proveedor", proveedor_id)
        return proveedor

    async def crear_proveedor(
        self, proveedor_data: ProveedorCreate
    ) -> Proveedores:
        """Crea un proveedor nuevo."""
        return await self.proveedores_repository.crear(proveedor_data)

    async def actualizar_proveedor(
        self, proveedor_id: int, proveedor_data: ProveedorUpdate
    ) -> Proveedores:
        """Actualización parcial (PATCH) de un proveedor.

        ``exclude_unset=True`` es ESENCIAL: en PATCH solo se envían los campos
        que el cliente incluyó explícitamente. Con ``model_dump()`` normal,
        los campos ausentes se envían como ``None`` y BORRARÍAN datos reales.
        """
        proveedor: Optional[Proveedores] = (
            await self.proveedores_repository.obtener_por_id(proveedor_id)
        )
        if proveedor is None:
            raise EntityNotFoundError("Proveedor", proveedor_id)

        cambios: dict = proveedor_data.model_dump(exclude_unset=True)
        if cambios:
            for campo, valor in cambios.items():
                setattr(proveedor, campo, valor)

        return await self.proveedores_repository.guardar(proveedor)

    async def eliminar_proveedor(self, proveedor_id: int) -> bool:
        """Elimina un proveedor; lanza 404 si no existe."""
        proveedor: Optional[Proveedores] = (
            await self.proveedores_repository.obtener_por_id(proveedor_id)
        )
        if proveedor is None:
            raise EntityNotFoundError("Proveedor", proveedor_id)
        await self.proveedores_repository.eliminar(proveedor)
        return True

    async def verificar_proveedor_existente(self, nombre: str) -> bool:
        """Comprueba unicidad de nombre."""
        return await self.proveedores_repository.existe_proveedor(nombre)

    async def buscar_proveedores_por_nombre(
        self, nombre: str
    ) -> List[Proveedores]:
        """Búsqueda por nombre (ILIKE)."""
        return await self.proveedores_repository.buscar_por_nombre(nombre)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
