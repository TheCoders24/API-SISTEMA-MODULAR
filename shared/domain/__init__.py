"""Dominio compartido: excepciones sin dependencias de FastAPI ni SQLAlchemy."""

from .exceptions import (
    BusinessRuleError,
    DuplicateEntityError,
    EntityNotFoundError,
    PermissionDeniedError,
)

__all__ = [
    "BusinessRuleError",
    "DuplicateEntityError",
    "EntityNotFoundError",
    "PermissionDeniedError",
]
