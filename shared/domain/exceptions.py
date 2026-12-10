"""Excepciones de dominio reutilizables.

REGLAS DE ARQUITECTURA:
- Este archivo NO importa FastAPI ni SQLAlchemy.
- El dominio lanza estas excepciones; la capa de presentación las traduce a
  respuestas HTTP mediante los handlers de ``shared/presentation``.
- Principio aplicado: **Dependency Inversion** (la capa interna define el
  contrato; la externa depende de él).
"""

from __future__ import annotations


class DominioError(Exception):
    """Base común para todos los errores de negocio del proyecto."""

    codigo: str = "domain-error"
    titulo: str = "Error de dominio"

    def __init__(self, detalle: str) -> None:
        self.detalle: str = detalle
        super().__init__(detalle)


class EntityNotFoundError(DominioError):
    """La entidad solicitada no existe -> HTTP 404."""

    codigo = "entity-not-found"
    titulo = "Recurso no encontrado"

    def __init__(self, entidad: str, identificador: object) -> None:
        self.entidad: str = entidad
        self.identificador: object = identificador
        super().__init__(f"{entidad} con ID {identificador} no encontrado")


class DuplicateEntityError(DominioError):
    """Violación de unicidad -> HTTP 409."""

    codigo = "duplicate-entity"
    titulo = "Recurso duplicado"

    def __init__(self, entidad: str, valor: str) -> None:
        self.entidad: str = entidad
        self.valor: str = valor
        super().__init__(f"Ya existe {entidad} con '{valor}'")


class BusinessRuleError(DominioError):
    """Regla de negocio incumplida (stock, fechas, estados) -> HTTP 422."""

    codigo = "business-rule"
    titulo = "Regla de negocio incumplida"


class PermissionDeniedError(DominioError):
    """El usuario autenticado no tiene permisos -> HTTP 403."""

    codigo = "permission-denied"
    titulo = "Permisos insuficientes"
