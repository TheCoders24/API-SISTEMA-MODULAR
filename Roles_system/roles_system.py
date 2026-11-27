"""Autorización basada en roles (datos en SQL Server)."""

from typing import List

import sqlalchemy as sa
from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..database.session import get_db
from ..Login.auth import get_current_active_user


async def get_user_roles(user_id: str, db: AsyncSession) -> List[str]:
    """Devuelve los nombres de rol asignados a un usuario."""
    result = await db.execute(
        sa.text(
            """
            SELECT r.nombre
            FROM dbo.usuarios_roles ur
            INNER JOIN dbo.roles r ON r.id = ur.rol_id
            WHERE ur.usuario_id = :user_id
            """
        ),
        {"user_id": user_id},
    )
    return [fila[0] for fila in result.fetchall()]


def require_roles(*roles_permitidos: str):
    """Dependency de FastAPI que exige al menos uno de los roles indicados."""

    async def dependency(
        current_user: dict = Depends(get_current_active_user),
        db: AsyncSession = Depends(get_db),
    ) -> dict:
        roles = await get_user_roles(str(current_user.get("sub", "")), db)
        if not any(rol in roles for rol in roles_permitidos) and "admin" not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permisos insuficientes",
            )
        return current_user

    return dependency
