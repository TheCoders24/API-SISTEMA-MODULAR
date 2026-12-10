"""Endpoints HTTP del módulo unificado de API Keys."""

import logging
from typing import Dict, List

from fastapi import APIRouter, Depends, Header, HTTPException, Path, status

from ...Roles_system.roles_system import require_roles, require_scopes
from ...Login.auth import get_current_active_user
from ..application.service import APIKeyService
from ..domain.repository import APIKeyRepository
from ..infrastructure.repository import SQLServerAPIKeyRepository
from .schemas import APIKeyCreate, APIKeyInfo, APIKeyResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


def get_api_key_repository() -> APIKeyRepository:
    """Inyecta el repositorio de SQL Server (sin efectos secundarios)."""
    return SQLServerAPIKeyRepository()


def get_api_key_service(
    repository: APIKeyRepository = Depends(get_api_key_repository),
) -> APIKeyService:
    """Inyecta el servicio de aplicación."""
    return APIKeyService(repository)


@router.post(
    "/",
    response_model=APIKeyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una nueva API Key",
    description="Devuelve la clave en bruto una única vez. Solo se almacena su hash SHA-256.",
)
async def create_api_key(
    data: APIKeyCreate,
    current_user: dict = Depends(get_current_active_user),
    api_key: str = Depends(require_scopes("manage:api_keys")),
    service: APIKeyService = Depends(get_api_key_service),
):
    try:
        user_id = data.user_id
        if "admin" not in (current_user.get("roles") or []):
            user_id = str(current_user["sub"])

        return await service.create_key(
            user_id=user_id,
            permissions=data.permissions,
            expires_in_days=data.expires_in_days,
            name=data.name,
            description=data.description,
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error al crear API Key para user_id=%s", data.user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo crear la API Key",
        )


@router.get(
    "/validate",
    response_model=APIKeyInfo,
    summary="Validar una API Key",
    description="Verifica la clave enviada en el header X-API-KEY (sin autenticación JWT).",
)
async def validate_api_key(
    x_api_key: str = Header(..., alias="X-API-KEY"),
    service: APIKeyService = Depends(get_api_key_service),
):
    try:
        key_info = await service.validate_key(x_api_key)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error al validar API Key")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo validar la API Key",
        )

    if not key_info:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API Key inválida o expirada",
        )
    return key_info


@router.get(
    "/user/{user_id}",
    response_model=List[APIKeyInfo],
    summary="Listar las API Keys de un usuario",
)
async def get_user_keys(
    user_id: str = Path(..., description="ID del usuario propietario de las claves"),
    current_user: dict = Depends(get_current_active_user),
    service: APIKeyService = Depends(get_api_key_service),
):
    try:
        return await service.get_user_keys(user_id)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error al listar API Keys del user_id=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudieron listar las API Keys",
        )


@router.post(
    "/cleanup",
    summary="Eliminar API Keys expiradas",
    description="Ejecuta explícitamente el procedimiento de limpieza en SQL Server.",
)
async def force_cleanup(
    current_user: dict = Depends(get_current_active_user),
    api_key: str = Depends(require_scopes("manage:api_keys")),
    service: APIKeyService = Depends(get_api_key_service),
) -> Dict[str, int]:
    try:
        deleted = await service.force_cleanup()
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error en la limpieza de API Keys expiradas")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo completar la limpieza",
        )
    return {"deleted_count": deleted}


@router.get("/stats", summary="Estadísticas de API Keys")
async def get_stats(
    current_user: dict = Depends(require_roles("vendedor", "admin")),
    service: APIKeyService = Depends(get_api_key_service),
) -> Dict[str, int]:
    try:
        return await service.get_stats()
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error al obtener estadísticas de API Keys")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudieron obtener las estadísticas",
        )


# Alias de compatibilidad para el router historical del proyecto.
api_key_router = router
