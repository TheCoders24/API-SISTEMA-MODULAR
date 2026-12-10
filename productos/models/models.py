"""Modelos de productos (re-exportados desde ``database.models``)."""

from ...database.base import Base
from ...database.models import Categoria, Producto, Proveedor

__all__ = ["Base", "Categoria", "Proveedor", "Producto"]
