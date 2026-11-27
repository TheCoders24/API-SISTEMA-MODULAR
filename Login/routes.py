# login/routes.py

import logging
from datetime import datetime, timedelta
from typing import Annotated

import sqlalchemy as sa
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..api_keys.application.service import APIKeyService
from ..api_keys.infrastructure.repository import SQLServerAPIKeyRepository
from ..api_keys.presentation.schemas import APIKeyCreate
from ..database.session import get_db
from ..core.config import settings
from .auth import (
    authenticate_user,
    create_access_token,
    get_current_active_user,
    get_current_user,
    get_password_hash,
    get_token_expiration_minutes,
)
from .schemas import (
    Token,
    TokenWithUser,
    UsuarioCreate,
    UsuarioLogin,
    UsuarioResponse,
    UsuarioUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


# ==============================================================
# FUNCIONES AUXILIARES
# ==============================================================

async def get_user_by_email(db: AsyncSession, email: str):
    result = await db.execute(
        sa.text("""
            SELECT id, nombre, email, password, is_active
            FROM usuarios
            WHERE email = :email
        """),
        {"email": email.lower().strip()}
    )
    return result.mappings().first()


# ==============================================================
# REGISTRO DE USUARIO
# ==============================================================

@router.post(
    "/register",
    response_model=TokenWithUser,
    status_code=status.HTTP_201_CREATED
)
async def register_user(
    user_data: UsuarioCreate,
    db: AsyncSession = Depends(get_db)
):
    try:
        # 1️⃣ Verificar existencia
        existing_user = await get_user_by_email(db, user_data.email)
        if existing_user:
            raise HTTPException(
                status_code=400,
                detail="El email ya está registrado"
            )

        # 2️⃣ Hash de contraseña
        hashed_password = get_password_hash(
            user_data.password.get_secret_value()
        )

        # 3️⃣ Crear usuario (SQL Server: OUTPUT ... INTO para convivir con triggers)
        result = await db.execute(
            sa.text("""
                SET NOCOUNT ON;

                DECLARE @Inserted TABLE (
                    id        INT,
                    nombre    NVARCHAR(100),
                    email     NVARCHAR(150),
                    is_active BIT
                );

                INSERT INTO usuarios (nombre, email, password, is_active)
                OUTPUT INSERTED.id, INSERTED.nombre, INSERTED.email, INSERTED.is_active
                INTO @Inserted
                VALUES (:nombre, :email, :password, 1);

                SELECT id, nombre, email, is_active FROM @Inserted;
            """),
            {
                "nombre": user_data.nombre.strip(),
                "email": user_data.email.lower().strip(),
                "password": hashed_password
            }
        )
        new_user = result.mappings().first()
        if not new_user:
            raise HTTPException(
                status_code=500,
                detail="No se pudo crear el usuario"
            )

        # Rol por defecto: vendedor (sembrado en 03_seed.sql).
        await db.execute(
            sa.text(
                """
                INSERT INTO dbo.usuarios_roles (usuario_id, rol_id)
                SELECT :user_id, id FROM dbo.roles WHERE nombre = N'vendedor'
                """
            ),
            {"user_id": new_user["id"]},
        )
        await db.commit()

        # 4️⃣ Crear API Key (SQL Server; la clave en bruto se devuelve una sola vez)
        key_request = APIKeyCreate(user_id=str(new_user["id"]))
        api_key_service = APIKeyService(SQLServerAPIKeyRepository())
        api_key_response = await api_key_service.create_key(
            user_id=key_request.user_id,
            permissions=key_request.permissions,
            expires_in_days=key_request.expires_in_days,
            name=key_request.name,
            description=key_request.description,
        )

        # 5️⃣ Crear JWT
        access_token = create_access_token(
            data={
                "sub": str(new_user["id"]),
                "email": new_user["email"],
                "nombre": new_user["nombre"],
                "is_active": True
            },
            expires_delta=timedelta(
                minutes=get_token_expiration_minutes()
            )
        )

        # 6️⃣ Respuesta final
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": new_user["id"],
                "nombre": new_user["nombre"],
                "email": new_user["email"],
                "activo": bool(new_user["is_active"]),
                "api_key": api_key_response["raw_key"]
            }
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Error al registrar usuario")
        raise HTTPException(
            status_code=500,
            detail="Error interno al registrar usuario"
        )


# ==============================================================
# LOGIN
# ==============================================================

async def _verificar_rate_limit(db: AsyncSession, ip: str) -> None:
    """Máximo 10 intentos de login por IP en 1 minuto (dbo.rate_limits)."""
    ahora = datetime.utcnow()
    fila = await db.execute(
        sa.text(
            """
            SELECT TOP (1) id, count, period_end
            FROM dbo.rate_limits
            WHERE identifier = :ip AND event_type = N'login'
            ORDER BY id DESC
            """
        ),
        {"ip": ip},
    )
    registro = fila.mappings().first()

    if registro and registro["period_end"] > ahora:
        if registro["count"] >= 10:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demasiados intentos de login. Intenta de nuevo en un minuto.",
            )
        await db.execute(
            sa.text("UPDATE dbo.rate_limits SET count = count + 1 WHERE id = :id"),
            {"id": registro["id"]},
        )
    else:
        await db.execute(
            sa.text(
                """
                INSERT INTO dbo.rate_limits
                    (identifier, event_type, count, period_start, period_end)
                VALUES (:ip, N'login', 1, :inicio, :fin)
                """
            ),
            {
                "ip": ip,
                "inicio": ahora,
                "fin": ahora + timedelta(minutes=1),
            },
        )
    await db.commit()


@router.post("/login", response_model=Token)
async def login_for_access_token(
    request: Request,
    response: Response,
    form_data: UsuarioLogin = Body(...),
    db: AsyncSession = Depends(get_db)
):
    ip = request.client.host if request.client else "unknown"
    await _verificar_rate_limit(db, ip)

    user = await authenticate_user(
        db,
        form_data.email,
        form_data.password.get_secret_value()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuario inactivo"
        )

    access_token = create_access_token(
        data={
            "sub": str(user["id"]),
            "email": user["email"],
            "nombre": user["nombre"],
            "is_active": user["is_active"]
        },
        expires_delta=timedelta(
            minutes=get_token_expiration_minutes()
        )
    )

    # Cookie segura (opcional)
    response.set_cookie(
        key="session_token",
        value=access_token,
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="strict",
        max_age=get_token_expiration_minutes() * 60
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# ==============================================================
# USUARIO ACTUAL
# ==============================================================

@router.get("/users", response_model=UsuarioResponse)
async def read_current_user(
    current_user: dict = Depends(get_current_active_user)
):
    return {
        "id": current_user["id"],
        "nombre": current_user["nombre"],
        "email": current_user["email"],
        "activo": current_user["activo"]
    }


# ==============================================================
# ACTUALIZAR USUARIO
# ==============================================================

@router.patch("/me", response_model=UsuarioResponse)
async def update_current_user(
    user_data: UsuarioUpdate,
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    update_data = user_data.model_dump(exclude_unset=True)

    # Whitelist: solo columnas permitidas para evitar SQL dinámico inseguro.
    allowed_fields = {"nombre", "password"}
    update_data = {
        key: value
        for key, value in update_data.items()
        if key in allowed_fields
    }

    if "password" in update_data:
        update_data["password"] = get_password_hash(
            update_data["password"].get_secret_value()
        )

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No se proporcionaron datos para actualizar"
        )

    set_clause = ", ".join(
        f"{key} = :{key}" for key in update_data.keys()
    )

    result = await db.execute(
        sa.text(f"""
            SET NOCOUNT ON;

            DECLARE @Updated TABLE (
                id        INT,
                nombre    NVARCHAR(100),
                email     NVARCHAR(150),
                is_active BIT
            );

            UPDATE usuarios
            SET {set_clause}
            OUTPUT INSERTED.id, INSERTED.nombre, INSERTED.email, INSERTED.is_active
            INTO @Updated
            WHERE id = :user_id;

            SELECT id, nombre, email, is_active FROM @Updated;
        """),
        {"user_id": current_user["id"], **update_data}
    )
    updated_user = result.mappings().first()
    await db.commit()

    if not updated_user:
        raise HTTPException(
            status_code=404,
            detail="Usuario no encontrado"
        )

    return {
        "id": updated_user["id"],
        "nombre": updated_user["nombre"],
        "email": updated_user["email"],
        "activo": updated_user["is_active"]
    }


# ==============================================================
# ALIAS USUARIO ACTUAL
# ==============================================================

@router.get("/current_user", response_model=UsuarioResponse)
async def read_current_user_alias(
    current_user: Annotated[dict, Depends(get_current_active_user)]
):
    return {
        "id": current_user["id"],
        "nombre": current_user["nombre"],
        "email": current_user["email"],
        "activo": current_user["activo"]
    }


# ==============================================================
# REFRESH / LOGOUT (revocación por jti en SQL Server)
# ==============================================================

@router.post("/refresh", response_model=Token)
async def refresh_access_token(
    current_user: Annotated[dict, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """Rota el token: emite uno nuevo y revoca el anterior."""
    nuevo = create_access_token(
        data={
            "sub": current_user["sub"],
            "email": current_user["email"],
            "nombre": current_user["nombre"],
            "is_active": current_user["is_active"],
        },
        expires_delta=timedelta(minutes=get_token_expiration_minutes()),
    )
    jti = current_user.get("jti")
    if jti:
        await db.execute(
            sa.text(
                """
                INSERT INTO dbo.token_revocations (jti, motivo)
                VALUES (:jti, :motivo)
                """
            ),
            {"jti": jti, "motivo": "refresh"},
        )
        await db.commit()
    return {"access_token": nuevo, "token_type": "bearer"}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    current_user: Annotated[dict, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """Revoca el token actual para que deje de ser válido."""
    jti = current_user.get("jti")
    if jti:
        await db.execute(
            sa.text(
                """
                INSERT INTO dbo.token_revocations (jti, motivo)
                VALUES (:jti, :motivo)
                """
            ),
            {"jti": jti, "motivo": "logout"},
        )
        await db.commit()
    return None
