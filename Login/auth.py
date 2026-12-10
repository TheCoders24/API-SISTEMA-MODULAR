<<<<<<< HEAD
from datetime import datetime, timedelta
=======
from datetime import datetime, timedelta, timezone
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
from typing import Optional, Annotated

import os
import uuid
<<<<<<< HEAD
=======
import hashlib
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
import logging

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from jose import JWTError, jwt
from passlib.context import CryptContext
from dotenv import load_dotenv

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, EmailStr

from ..database.session import get_db

# -------------------------------------------------
# CONFIGURACIÓN GENERAL
# -------------------------------------------------
load_dotenv()
logger = logging.getLogger(__name__)

<<<<<<< HEAD
ENV = os.getenv("ENV", "development").lower()
=======
from ..core.config import settings

ENV = settings.ENVIRONMENT.lower()
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

ALGORITHM = os.getenv("ALGORITHM", "HS256")
JWT_ISSUER = os.getenv("JWT_ISSUER", "inventory-api")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "inventory-client")


# -------------------------------------------------
# SECRETOS (CRÍTICO)
# -------------------------------------------------
def get_secret_key() -> str:
<<<<<<< HEAD
    """
    Obtiene la clave secreta según el entorno.
    En producción, si no existe, el sistema NO arranca.
    """
    if ENV == "development":
        return os.getenv("DEV_SECRET", "dev-secret-only-local")

    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError("❌ SECRET_KEY no configurada en producción")

    return secret
=======
    """Única fuente de verdad: la configuración validada de la aplicación."""
    return settings.SECRET_KEY
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0


# -------------------------------------------------
# EXPIRACIÓN DE TOKENS
# -------------------------------------------------
def get_token_expiration_minutes() -> int:
    """
    DEV  -> tokens largos (comodidad)
    PROD -> tokens cortos (seguridad)
    """
    return 1440 if ENV == "development" else 15


# -------------------------------------------------
# SEGURIDAD
# -------------------------------------------------
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="auth/login"
)


# -------------------------------------------------
# MODELOS DE RESPUESTA
# -------------------------------------------------
class UsuarioResponse(BaseModel):
    id: int
    nombre: str
    email: EmailStr
    activo: bool


# -------------------------------------------------
# UTILIDADES DE CONTRASEÑA
# -------------------------------------------------
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


# -------------------------------------------------
# AUTENTICACIÓN DEL USUARIO
# -------------------------------------------------
async def authenticate_user(
    db: AsyncSession,
    email: str,
    password: str
) -> Optional[dict]:
    try:
        result = await db.execute(
            sa.text("""
                SELECT id, nombre, email, password, is_active
                FROM usuarios
                WHERE email = :email
            """),
            {"email": email.lower().strip()}
        )

        user = result.mappings().first()
        if not user:
            return None

        user_dict = dict(user)

        if not verify_password(password, user_dict["password"]):
            return None

        user_dict.pop("password", None)
        return user_dict

    except Exception as e:
        logger.error("Error en authenticate_user", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error en la autenticación"
        )


# -------------------------------------------------
# CREACIÓN DEL JWT
# -------------------------------------------------
def create_access_token(
    data: dict,
    expires_delta: Optional[timedelta] = None
) -> str:
    to_encode = data.copy()

<<<<<<< HEAD
    now = datetime.utcnow()
=======
    now = datetime.now(timezone.utc).replace(tzinfo=None)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    expire = now + (
        expires_delta or timedelta(minutes=get_token_expiration_minutes())
    )

    to_encode.update({
        "exp": expire,
        "iat": now,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "jti": str(uuid.uuid4()),
        "env": ENV
    })

    return jwt.encode(
        to_encode,
        get_secret_key(),
        algorithm=ALGORITHM
    )


# -------------------------------------------------
# VALIDACIÓN DEL PAYLOAD JWT
# -------------------------------------------------
async def validate_token_payload(payload: dict) -> dict:
    required_fields = {
        "sub",
        "email",
        "nombre",
        "is_active",
        "env",
        "iss",
        "aud",
        "jti"
    }

    if not required_fields.issubset(payload):
        logger.error(f"JWT inválido (estructura): {payload}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido"
        )

    if payload["env"] != ENV:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token no válido para este entorno"
        )

    if payload["iss"] != JWT_ISSUER or payload["aud"] != JWT_AUDIENCE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token emitido por fuente no confiable"
        )

    payload["id"] = payload["sub"]
    payload["activo"] = payload["is_active"]

    return payload


# -------------------------------------------------
# DEPENDENCIAS DE AUTENTICACIÓN
# -------------------------------------------------
async def get_current_user(
<<<<<<< HEAD
    token: Annotated[str, Depends(oauth2_scheme)]
=======
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
) -> dict:
    try:
        payload = jwt.decode(
            token,
            get_secret_key(),
            algorithms=[ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER
        )
<<<<<<< HEAD
        return await validate_token_payload(payload)

    except JWTError as e:
        logger.warning(f"JWT inválido: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
=======

        # El jti permite revocar tokens (logout / refresh) desde SQL Server.
        jti = payload.get("jti")
        if jti:
            revocado = await db.execute(
                sa.text(
                    "SELECT 1 FROM dbo.token_revocations WHERE jti = :jti"
                ),
                {"jti": jti},
            )
            if revocado.first():
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token revocado",
                    headers={"WWW-Authenticate": "Bearer"},
                )

        if payload.get("type") == "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="El token de refresco no es válido como access token",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return await validate_token_payload(payload)

    except JWTError:
        # TAREA 6: un token malformado es ruido esperado (el frontend debe
        # refrescar/re-login), no una alerta. Se logs en DEBUG y la respuesta
        # 401 estructurada la construye el handler global con WWW-Authenticate.
        logger.debug("JWT rechazado (token malformado o expirado)")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acceso inválido o expirado",
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_active_user(
    current_user: Annotated[dict, Depends(get_current_user)]
) -> dict:
    if not current_user.get("activo"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuario inactivo"
        )
    return current_user
<<<<<<< HEAD
=======


# ------------------------------------------------------------------
# Refresh tokens
# ------------------------------------------------------------------
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))


def create_refresh_token(data: dict) -> str:
    """Crea un token de refresco de larga duración."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    expire = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({
        "exp": expire,
        "iat": now,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "jti": str(uuid.uuid4()),
        "env": ENV,
        "type": "refresh",
    })
    return jwt.encode(to_encode, get_secret_key(), algorithm=ALGORITHM)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def store_refresh_token(db: AsyncSession, user_id: int, token: str) -> None:
    await db.execute(
        sa.text(
            """
            INSERT INTO dbo.refresh_tokens (user_id, token_hash, expires_at)
            VALUES (:user_id, :hash, :expires_at)
            """
        ),
        {
            "user_id": user_id,
            "hash": hash_token(token),
            "expires_at": datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        },
    )
    await db.commit()


async def consume_refresh_token(db: AsyncSession, token: str) -> Optional[int]:
    """Valida y revoca (rotación) un refresh token; devuelve el user_id."""
    hash_val = hash_token(token)
    result = await db.execute(
        sa.text(
            """
            SELECT TOP (1) id, user_id, expires_at
            FROM dbo.refresh_tokens
            WHERE token_hash = :hash AND revoked_at IS NULL
            """
        ),
        {"hash": hash_val},
    )
    fila = result.mappings().first()
    if not fila or fila["expires_at"] < datetime.now(timezone.utc).replace(tzinfo=None):
        return None

    await db.execute(
        sa.text(
            "UPDATE dbo.refresh_tokens SET revoked_at = SYSDATETIME() WHERE id = :id"
        ),
        {"id": fila["id"]},
    )
    await db.commit()
    return int(fila["user_id"])


async def revoke_refresh_token(db: AsyncSession, token: str) -> None:
    await db.execute(
        sa.text(
            """
            UPDATE dbo.refresh_tokens
            SET revoked_at = SYSDATETIME()
            WHERE token_hash = :hash AND revoked_at IS NULL
            """
        ),
        {"hash": hash_token(token)},
    )
    await db.commit()


async def revoke_all_refresh_tokens(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        sa.text(
            """
            UPDATE dbo.refresh_tokens
            SET revoked_at = SYSDATETIME()
            WHERE user_id = :user_id AND revoked_at IS NULL
            """
        ),
        {"user_id": user_id},
    )
    await db.commit()


async def revoke_access_token(db: AsyncSession, jti: str) -> None:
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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
