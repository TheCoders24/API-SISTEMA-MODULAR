"""Autorización basada en roles y scopes de API Key (datos en SQL Server)."""

import hashlib
import json
from datetime import datetime, timezone
from typing import List

import sqlalchemy as sa
from fastapi import Depends, Header, HTTPException, status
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


def require_scopes(*scopes: str):
    """Exige una API Key con al menos uno de los scopes indicados."""

    async def dependency(
        x_api_key: str = Header(..., alias="X-API-KEY"),
        db: AsyncSession = Depends(get_db),
    ) -> str:
        hashed = hashlib.sha256(x_api_key.encode()).hexdigest()
        result = await db.execute(
            sa.text(
                """
                SELECT TOP (1) id, user_id, permissions, is_active, expires_at
                FROM dbo.api_keys
                WHERE hashed_key = :hash
                """
            ),
            {"hash": hashed},
        )
        fila = result.mappings().first()
        if not fila or not fila["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="API Key inválida",
            )
        if fila["expires_at"] and fila["expires_at"] < datetime.now(timezone.utc).replace(tzinfo=None):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="API Key expirada",
            )
        try:
            permisos = json.loads(fila["permissions"] or "[]")
        except ValueError:
            permisos = []
        if not any(scope in permisos for scope in scopes) and "admin" not in permisos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="API Key sin permisos suficientes",
            )

        await db.execute(
            sa.text(
                "UPDATE dbo.api_keys SET last_used = SYSDATETIME() WHERE id = :id"
            ),
            {"id": fila["id"]},
        )
        await db.execute(
            sa.text(
                """
                INSERT INTO dbo.api_key_usage (key_id, user_id, endpoint, status_code)
                VALUES (:key_id, :user_id, N'scope_check', 200)
                """
            ),
            {"key_id": fila["id"], "user_id": fila["user_id"]},
        )
        await db.commit()
        return x_api_key

    return dependency
