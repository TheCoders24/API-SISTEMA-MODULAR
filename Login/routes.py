# login/routes.py

<<<<<<< HEAD
from fastapi import APIRouter, Depends, HTTPException, status, Body, Response
from sqlalchemy.ext.asyncio import AsyncSession
import sqlalchemy as sa
from datetime import timedelta
from typing import Annotated
import logging

from ..database.session import get_db

from ..Api_keys_Session.domain.entities.repositories.api_keys_repository_impl import (
    MongoAPIKeyRepository
)
from ..Api_keys_Session.application.service.api_keys_service import (
    CreateAPIKeyUseCase
)
from ..Api_keys_Session.presentation.schemas.api_keys_schemas import (
    APIKeyCreate
)

from .auth import (
    get_current_active_user,
    create_access_token,
    authenticate_user,
    get_password_hash,
    get_token_expiration_minutes,
)

from .schemas import (
    UsuarioResponseWithAPIKey,
    UsuarioCreate,
    UsuarioResponse,
    UsuarioUpdate,
    Token,
    UsuarioLogin,
=======
import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated, Optional

import sqlalchemy as sa
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..api_keys.application.service import APIKeyService
from ..api_keys.infrastructure.repository import SQLServerAPIKeyRepository
from ..api_keys.presentation.schemas import APIKeyCreate
from ..database.session import get_db
from ..core.config import settings
from ..Roles_system.roles_system import get_user_roles
from .auth import (
    authenticate_user,
    consume_refresh_token,
    create_access_token,
    create_refresh_token,
    get_current_active_user,
    get_current_user,
    get_password_hash,
    get_token_expiration_minutes,
    revoke_access_token,
    revoke_all_refresh_tokens,
    revoke_refresh_token,
    store_refresh_token,
)
from .schemas import (
    RefreshTokenRequest,
    Token,
    TokenWithUser,
    UsuarioCreate,
    UsuarioLogin,
    UsuarioResponse,
    UsuarioUpdate,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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
<<<<<<< HEAD
    response_model=Token,
=======
    response_model=TokenWithUser,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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

<<<<<<< HEAD
        # 3️⃣ Crear usuario
        result = await db.execute(
            sa.text("""
                INSERT INTO usuarios (nombre, email, password, is_active)
                VALUES (:nombre, :email, :password, TRUE)
                RETURNING id, nombre, email, is_active
=======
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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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

<<<<<<< HEAD
        await db.commit()

        # 4️⃣ Crear API Key
        api_key_repository = MongoAPIKeyRepository()
        use_case = CreateAPIKeyUseCase(api_key_repository)
        api_key_response = await use_case.execute(
            user_id=str(new_user["id"])
        )

        # 5️⃣ Crear JWT
=======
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
        roles = await get_user_roles(str(new_user["id"]), db)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        access_token = create_access_token(
            data={
                "sub": str(new_user["id"]),
                "email": new_user["email"],
                "nombre": new_user["nombre"],
<<<<<<< HEAD
                "is_active": True
=======
                "is_active": True,
                "roles": roles,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            },
            expires_delta=timedelta(
                minutes=get_token_expiration_minutes()
            )
        )

<<<<<<< HEAD
=======
        refresh = create_refresh_token({"sub": str(new_user["id"])})
        await store_refresh_token(db, new_user["id"], refresh)

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        # 6️⃣ Respuesta final
        return {
            "access_token": access_token,
            "token_type": "bearer",
<<<<<<< HEAD
=======
            "refresh_token": refresh,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            "user": {
                "id": new_user["id"],
                "nombre": new_user["nombre"],
                "email": new_user["email"],
<<<<<<< HEAD
=======
                "activo": bool(new_user["is_active"]),
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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

<<<<<<< HEAD
@router.post("/login", response_model=Token)
async def login_for_access_token(
=======
async def _verificar_rate_limit(db: AsyncSession, ip: str, email: str) -> None:
    """Máximo 10 intentos por IP+cuenta en 1 minuto, de forma atómica."""
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    identifier = f"{ip}:{email.lower().strip()}"
    resultado = await db.execute(
        sa.text(
            """
            SET NOCOUNT ON;

            MERGE dbo.rate_limits WITH (HOLDLOCK) AS t
            USING (SELECT :identifier AS identifier, :now AS now) AS s
                ON t.identifier = s.identifier AND t.event_type = N'login'
            WHEN MATCHED THEN
                UPDATE SET
                    count = CASE WHEN t.period_end >= s.now THEN t.count + 1 ELSE 1 END,
                    period_start = CASE WHEN t.period_end >= s.now THEN t.period_start ELSE s.now END,
                    period_end = CASE WHEN t.period_end >= s.now THEN t.period_end
                                      ELSE DATEADD(MINUTE, 1, s.now) END
            WHEN NOT MATCHED THEN
                INSERT (identifier, event_type, count, period_start, period_end)
                VALUES (s.identifier, N'login', 1, s.now, DATEADD(MINUTE, 1, s.now));

            SELECT count FROM dbo.rate_limits
            WHERE identifier = :identifier AND event_type = N'login';
            """
        ),
        {"identifier": identifier, "now": ahora},
    )
    intentos = int(resultado.scalar_one())
    await db.commit()

    if intentos > 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos de login. Intenta de nuevo en un minuto.",
        )


@router.post("/login", response_model=Token)
async def login_for_access_token(
    request: Request,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    response: Response,
    form_data: UsuarioLogin = Body(...),
    db: AsyncSession = Depends(get_db)
):
<<<<<<< HEAD
=======
    ip = request.client.host if request.client else "unknown"
    await _verificar_rate_limit(db, ip, form_data.email)

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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

<<<<<<< HEAD
=======
    roles = await get_user_roles(str(user["id"]), db)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    access_token = create_access_token(
        data={
            "sub": str(user["id"]),
            "email": user["email"],
            "nombre": user["nombre"],
<<<<<<< HEAD
            "is_active": user["is_active"]
=======
            "is_active": user["is_active"],
            "roles": roles,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        },
        expires_delta=timedelta(
            minutes=get_token_expiration_minutes()
        )
    )

<<<<<<< HEAD
    # Cookie segura (opcional)
    response.set_cookie(
        key="session_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="strict",
        max_age=get_token_expiration_minutes() * 60
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
=======
    # El JWT se entrega solo en el body: no se establece cookie session_token.

    refresh = create_refresh_token({"sub": str(user["id"])})
    await store_refresh_token(db, user["id"], refresh)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "refresh_token": refresh,
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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

<<<<<<< HEAD
=======
    # Whitelist: solo columnas permitidas para evitar SQL dinámico inseguro.
    allowed_fields = {"nombre", "password"}
    update_data = {
        key: value
        for key, value in update_data.items()
        if key in allowed_fields
    }

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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
<<<<<<< HEAD
            UPDATE usuarios
            SET {set_clause}
            WHERE id = :user_id
            RETURNING id, nombre, email, is_active
=======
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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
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
<<<<<<< HEAD
=======


# ==============================================================
# REFRESH / LOGOUT (revocación por jti en SQL Server)
# ==============================================================

@router.post("/refresh", response_model=Token)
async def refresh_access_token(
    datos: RefreshTokenRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """Rota el refresh token y emite un nuevo par access/refresh."""
    user_id = await consume_refresh_token(db, datos.refresh_token)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido o expirado",
        )

    result = await db.execute(
        sa.text(
            """
            SELECT id, nombre, email, is_active
            FROM dbo.usuarios WHERE id = :id
            """
        ),
        {"id": user_id},
    )
    usuario_db = result.mappings().first()
    if not usuario_db or not usuario_db["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inactivo",
        )

    roles = await get_user_roles(str(usuario_db["id"]), db)
    access = create_access_token(
        data={
            "sub": str(usuario_db["id"]),
            "email": usuario_db["email"],
            "nombre": usuario_db["nombre"],
            "is_active": bool(usuario_db["is_active"]),
            "roles": roles,
        },
        expires_delta=timedelta(minutes=get_token_expiration_minutes()),
    )
    refresh = create_refresh_token({"sub": str(usuario_db["id"])})
    await store_refresh_token(db, usuario_db["id"], refresh)

    return {
        "access_token": access,
        "token_type": "bearer",
        "refresh_token": refresh,
    }


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    current_user: Annotated[dict, Depends(get_current_user)],
    refresh: Optional[RefreshTokenRequest] = Body(None),
    db: AsyncSession = Depends(get_db),
):
    """Revoca el access token actual y, si se envía, su refresh token."""
    jti = current_user.get("jti")
    if jti:
        await revoke_access_token(db, jti)
    if refresh:
        await revoke_refresh_token(db, refresh.refresh_token)
    return None


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    current_user: Annotated[dict, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """Revoca todos los refresh tokens del usuario y el access actual."""
    jti = current_user.get("jti")
    if jti:
        await revoke_access_token(db, jti)
    await revoke_all_refresh_tokens(db, int(current_user["sub"]))
    return None
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
