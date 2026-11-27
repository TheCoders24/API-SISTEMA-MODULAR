"""Esquemas Pydantic del módulo de API Keys."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class APIKeyCreate(BaseModel):
    user_id: str = Field(..., description="ID del usuario propietario de la clave")
    permissions: List[str] = Field(
        default_factory=lambda: ["default"], description="Permisos de la clave"
    )
    expires_in_days: int = Field(default=30, ge=1, le=365)
    name: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)


class APIKeyResponse(BaseModel):
    """Respuesta de creación: única vez que se expone la clave en bruto."""

    key_id: int
    user_id: str
    raw_key: str
    permissions: List[str]
    expires_at: datetime
    is_active: bool = True


class APIKeyInfo(BaseModel):
    """Información pública de una clave (nunca incluye el hash)."""

    id: int
    user_id: str
    permissions: List[str]
    created_at: datetime
    expires_at: datetime
    is_active: bool
    last_used: Optional[datetime] = None
    name: Optional[str] = None
    description: Optional[str] = None
