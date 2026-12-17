import base64
import hashlib
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Final, Literal, Optional

import sqlalchemy as sa
from cryptography.hazmat.primitives import serialization
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JOSEError, JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..database.session import get_db

# -------------------------------------------------
# CONFIGURACIÓN GENERAL
# -------------------------------------------------
load_dotenv()
logger = logging.getLogger(__name__)

ENV = settings.ENVIRONMENT.lower()

ALGORITHM = settings.ALGORITHM
JWT_ISSUER = os.getenv("JWT_ISSUER", "inventory-api")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "inventory-client")


# -------------------------------------------------
# SECRETOS (CRÍTICO)
# -------------------------------------------------
def get_secret_key() -> str:
    """Única fuente de verdad: la configuración validada de la aplicación."""
    return settings.SECRET_KEY


# -------------------------------------------------
# CLAVES ASIMÉTRICAS (RS256) Y JWKS
# -------------------------------------------------
def _project_root() -> Path:
    # auth.py vive en <root>/Login/auth.py
    return Path(__file__).resolve().parent.parent


_AuthKeyKind = Literal["private", "public"]

_AUTH_UNAVAILABLE_DETAIL: Final[str] = (
    "El servicio de autenticación no está disponible temporalmente. "
    "Inténtalo de nuevo más tarde."
)


def _resolve_key_path(path_value: str) -> Path:
    """Resuelve rutas relativas contra la raíz del proyecto."""
    path = Path(path_value).expanduser()
    return path if path.is_absolute() else _project_root() / path


def _read_key(path_value: str, *, kind: _AuthKeyKind) -> str:
    """Carga una clave PEM sin filtrar detalles internos al cliente.

    El detalle (ruta, causa) se registra solo en el servidor. Al cliente se
    le devuelve un 503 genérico y reintentable.
    """
    path = _resolve_key_path(path_value)

    try:
        pem = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.critical(
            "JWT %s key not found at %s. Generate it with "
            "`python scripts/generate_jwt_keys.py`.",
            kind,
            path,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_AUTH_UNAVAILABLE_DETAIL,
            headers={"Retry-After": "30"},
        ) from None
    except OSError:
        logger.critical(
            "Cannot read JWT %s key at %s", kind, path, exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_AUTH_UNAVAILABLE_DETAIL,
            headers={"Retry-After": "30"},
        ) from None

    if not pem.lstrip().startswith("-----BEGIN"):
        logger.critical("JWT %s key at %s is not a PEM file", kind, path)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_AUTH_UNAVAILABLE_DETAIL,
            headers={"Retry-After": "30"},
        )

    return pem


def _is_asymmetric() -> bool:
    return ALGORITHM.upper().startswith("RS")


@lru_cache(maxsize=1)
def get_private_key() -> str:
    return _read_key(settings.JWT_PRIVATE_KEY_PATH, kind="private")


@lru_cache(maxsize=1)
def get_public_key() -> str:
    return _read_key(settings.JWT_PUBLIC_KEY_PATH, kind="public")


def validate_jwt_configuration() -> None:
    """Falla al arrancar si el algoritmo o las claves no son coherentes.

    Se invoca desde el ``lifespan`` para no servir tráfico con una
    configuración JWT inválida. Los detalles quedan en los logs del servidor.
    """
    if not _is_asymmetric():
        if len(settings.SECRET_KEY) < 32:
            raise RuntimeError(
                "SECRET_KEY debe tener al menos 32 caracteres para HS*"
            )
        return

    private_path = _resolve_key_path(settings.JWT_PRIVATE_KEY_PATH)
    public_path = _resolve_key_path(settings.JWT_PUBLIC_KEY_PATH)

    for kind, path in (("private", private_path), ("public", public_path)):
        if not path.is_file():
            raise RuntimeError(
                f"JWT {kind} key file is missing: {path}. "
                "Run `python scripts/generate_jwt_keys.py`."
            )

    for previous in _previous_public_key_paths():
        try:
            serialization.load_pem_public_key(previous.read_bytes())
        except (OSError, ValueError) as exc:
            raise RuntimeError(
                f"La clave pública anterior no es un PEM válido: {previous}"
            ) from exc

    try:
        private_key = serialization.load_pem_private_key(
            private_path.read_bytes(), password=None
        )
        public_key = serialization.load_pem_public_key(public_path.read_bytes())
    except (ValueError, TypeError) as exc:
        raise RuntimeError("JWT key files are not valid PEM keys") from exc

    if private_key.public_key().public_numbers() != public_key.public_numbers():
        raise RuntimeError("La clave pública JWT no corresponde a la privada")


def get_signing_key() -> str:
    """Clave para firmar: privada en RS*, simétrica en HS*."""
    return get_private_key() if _is_asymmetric() else get_secret_key()


def get_verification_key() -> str:
    """Clave actual para verificar: pública en RS*, simétrica en HS*."""
    return get_public_key() if _is_asymmetric() else get_secret_key()


def _kid_for_public_key(public_pem: str) -> str:
    digest = hashlib.sha256(public_pem.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")[:16]


def _previous_public_key_paths() -> list[Path]:
    """Claves públicas anteriores para rotación sin cortar sesiones.

    Convención: ``<stem>.previous.<kid>.pem`` junto a la clave pública actual
    (por ejemplo ``keys/jwt_public.previous.ab12cd34ef56gh78.pem``).
    """
    if not _is_asymmetric():
        return []
    actual = _resolve_key_path(settings.JWT_PUBLIC_KEY_PATH)
    if not actual.parent.is_dir():
        return []
    return sorted(actual.parent.glob(f"{actual.stem}.previous.*.pem"))


def get_previous_public_keys() -> list[str]:
    """Contenido PEM de las claves públicas anteriores (rotación)."""
    claves: list[str] = []
    for path in _previous_public_key_paths():
        try:
            claves.append(path.read_text(encoding="utf-8"))
        except OSError:
            logger.warning("No se pudo leer clave pública anterior: %s", path)
    return claves


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@lru_cache(maxsize=1)
def get_kid() -> str:
    """Identificador estable de la clave (para el `kid` del JWT y del JWKS)."""
    if not _is_asymmetric():
        return "hmac"
    return _kid_for_public_key(get_public_key())


def _jwks_entry(public_pem: str) -> dict:
    public_key = serialization.load_pem_public_key(public_pem.encode("utf-8"))
    numbers = public_key.public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": ALGORITHM,
        "kid": _kid_for_public_key(public_pem),
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }


def build_jwks() -> dict:
    """Documento JWKS con la clave actual y las anteriores (rotación)."""
    if not _is_asymmetric():
        return {"keys": []}
    entradas: list[dict] = []
    vistos: set[str] = set()
    for pem in [get_public_key(), *get_previous_public_keys()]:
        entrada = _jwks_entry(pem)
        if entrada["kid"] not in vistos:
            vistos.add(entrada["kid"])
            entradas.append(entrada)
    return {"keys": entradas}


def decode_jwt(token: str) -> dict:
    """Valida firma/claims probando la clave actual y las anteriores (rotación)."""
    if not _is_asymmetric():
        return jwt.decode(
            token,
            get_secret_key(),
            algorithms=[ALGORITHM],
            audience=JWT_AUDIENCE,
            issuer=JWT_ISSUER,
        )

    candidatos: list[tuple[str, str]] = [(get_kid(), get_public_key())]
    candidatos.extend(
        (_kid_for_public_key(pem), pem) for pem in get_previous_public_keys()
    )
    try:
        kid_token = jwt.get_unverified_header(token).get("kid")
    except JOSEError:
        kid_token = None
    if kid_token:
        candidatos.sort(key=lambda par: par[0] != kid_token)

    ultimo_error: JOSEError | None = None
    for _, clave in candidatos:
        try:
            return jwt.decode(
                token,
                clave,
                algorithms=[ALGORITHM],
                audience=JWT_AUDIENCE,
                issuer=JWT_ISSUER,
            )
        except JOSEError as exc:
            ultimo_error = exc
    raise JWTError("Token de acceso inválido o expirado") from ultimo_error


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

    except Exception:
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

    now = datetime.now(timezone.utc).replace(tzinfo=None)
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
        get_signing_key(),
        algorithm=ALGORITHM,
        headers={"kid": get_kid()},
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
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    try:
        payload = decode_jwt(token)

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
    return jwt.encode(
        to_encode,
        get_signing_key(),
        algorithm=ALGORITHM,
        headers={"kid": get_kid()},
    )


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
