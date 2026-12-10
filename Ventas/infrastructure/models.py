"""Modelos de ventas.

Los modelos ORM viven en ``database.models`` (una sola Base). Aquí se
re-exportan por compatibilidad y se mantienen los esquemas Pydantic de
respuesta del módulo.
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from ...database.models import (
    Auditoria,
    Categoria,
    Configuracion,
    Devolucion,
    DetalleDevolucion,
    DetallePedidoProveedor,
    DetalleVenta,
    HistorialPrecio,
    Metrica,
    Movimiento,
    PedidoProveedor,
    Producto,
    Proveedor,
    RegistroActividad,
    Rol,
    Sesion,
    Usuario,
    UsuarioRol,
    Venta,
)

__all__ = [
    "Venta", "DetalleVenta", "Producto", "Usuario", "Categoria", "Proveedor",
    "Movimiento", "Rol", "UsuarioRol", "PedidoProveedor",
    "DetallePedidoProveedor", "Devolucion", "DetalleDevolucion",
    "HistorialPrecio", "Sesion", "Auditoria", "Configuracion", "Metrica",
    "RegistroActividad",
]


class DetalleVentaResponse(BaseModel):
    id: int
    producto_id: int
    cantidad: int
    precio: float
    producto_nombre: str

    model_config = ConfigDict(from_attributes=True)


class VentaResponse(BaseModel):
    id: int
    fecha: datetime
    total: float
    usuario_id: Optional[int] = None
    detalles: List[DetalleVentaResponse]

    model_config = ConfigDict(from_attributes=True)
