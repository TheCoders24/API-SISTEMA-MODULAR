"""Entidad de dominio para las API Keys."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional


@dataclass
class APIKeyEntity:
    """Representación de dominio de una API Key.

    Las fechas se manejan con ``datetime.now()`` (hora local) para ser
    consistentes con ``SYSDATETIME()`` de SQL Server.
    """

    id: Optional[int] = None
    user_id: str = ""
    hashed_key: str = ""
    permissions: List[str] = field(default_factory=lambda: ["default"])
    created_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime = field(
        default_factory=lambda: datetime.now() + timedelta(days=30)
    )
    is_active: bool = True
    last_used: Optional[datetime] = None
    name: Optional[str] = None
    description: Optional[str] = None

    def is_expired(self) -> bool:
        """Indica si la clave ya venció."""
        return self.expires_at <= datetime.now()

    def is_valid(self) -> bool:
        """Indica si la clave está activa y no ha vencido."""
        return bool(self.is_active) and not self.is_expired()
