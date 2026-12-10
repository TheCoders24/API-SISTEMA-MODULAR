# login/schemas.py

from pydantic import BaseModel, EmailStr, Field, SecretStr
from typing import Optional


# ───────────────────────────────────────────────
<<<<<<< HEAD
# API KEY (alineado con Api_keys_Session)
=======
# API KEY (legacy: el paquete canónico es api_keys/)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
# ───────────────────────────────────────────────

class APIKeyCreate(BaseModel):
    user_id: str


class APIKeyResponse(BaseModel):
    raw_key: str
    user_id: str


# ─────────────────────────────
# USUARIO BASE / REGISTRO
# ─────────────────────────────

class UsuarioBase(BaseModel):
    nombre: str = Field(
        ...,
        max_length=100,
        examples=["Juan Pérez"]
    )
    email: EmailStr = Field(
        ...,
        examples=["ejemplo@example.com"]
    )


class UsuarioCreate(UsuarioBase):
    password: SecretStr = Field(
        ...,
        min_length=8,
        examples=["PasswordSegura123"]
    )


# ─────────────────────────────
# LOGIN
# ─────────────────────────────

class UsuarioLogin(BaseModel):
    email: EmailStr = Field(
        ...,
        examples=["juan@example.com"]
    )
    password: SecretStr = Field(
        ...,
        examples=["PasswordSegura123"]
    )


# ─────────────────────────────
# RESPUESTAS DE USUARIO
# ─────────────────────────────

class UsuarioResponse(UsuarioBase):
    id: int
    activo: bool

    model_config = {
        "from_attributes": True
    }


class UsuarioResponseWithAPIKey(UsuarioResponse):
    api_key: str


# ─────────────────────────────
# JWT
# ─────────────────────────────

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
<<<<<<< HEAD
=======
    refresh_token: Optional[str] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class TokenWithUser(Token):
    """Respuesta de registro: incluye la API Key en bruto del nuevo usuario."""

    user: UsuarioResponseWithAPIKey
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0


# ─────────────────────────────
# ACTUALIZACIÓN DE USUARIO
# ─────────────────────────────

class UsuarioUpdate(BaseModel):
    nombre: Optional[str] = Field(
        None,
        max_length=100,
        examples=["Juan Pérez Modificado"]
    )
    password: Optional[SecretStr] = Field(
        None,
        min_length=8,
        examples=["NuevaPassword123"]
    )
