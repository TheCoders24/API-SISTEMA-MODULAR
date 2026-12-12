"""Modelos ORM únicos del sistema.

Antes cada módulo definía su propio ``declarative_base()`` y clases duplicadas
(Producto, Usuario, Categoría...). Ahora todos comparten ``database.base.Base``
y una sola metadata, evitando conflictos de relaciones y tablas duplicadas.
"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .base import Base


class Rol(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(50), nullable=False, unique=True)
    descripcion = Column(String(255))

    usuarios_roles = relationship("UsuarioRol", back_populates="rol")


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(100), nullable=False)
    email = Column(String(150), nullable=False, unique=True)
    password = Column(String(512), nullable=False)
    is_active = Column(Boolean, default=True)
    fecha_registro = Column(DateTime, server_default="SYSDATETIME()")
    ultimo_login = Column(DateTime)

    ventas = relationship("Venta", back_populates="usuario")
    movimientos = relationship("Movimiento", back_populates="usuario")
    devoluciones = relationship("Devolucion", back_populates="usuario")
    usuarios_roles = relationship("UsuarioRol", back_populates="usuario")
    sesiones = relationship("Sesion", back_populates="usuario")
    historial_precios = relationship("HistorialPrecio", back_populates="usuario")


class UsuarioRol(Base):
    __tablename__ = "usuarios_roles"

    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    rol_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)

    usuario = relationship("Usuario", back_populates="usuarios_roles")
    rol = relationship("Rol", back_populates="usuarios_roles")


class Categoria(Base):
    __tablename__ = "categorias"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(100), nullable=False, unique=True)

    productos = relationship("Producto", back_populates="categoria")


class Proveedor(Base):
    __tablename__ = "proveedores"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(100), nullable=False, unique=True)
    contacto = Column(String(100))
    telefono = Column(String(30))
    email = Column(String(100))

    productos = relationship("Producto", back_populates="proveedor")
    pedidos_proveedores = relationship("PedidoProveedor", back_populates="proveedor")


# Alias histórico usado por el módulo proveedores.
Proveedores = Proveedor


class Producto(Base):
    __tablename__ = "productos"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(100), nullable=False)
    descripcion = Column(Text)
    precio = Column(Numeric(10, 2), nullable=False)
    stock = Column(Integer, nullable=False)
    stock_minimo = Column(Integer, nullable=False, default=10, server_default="10")
    categoria_id = Column(Integer, ForeignKey("categorias.id", ondelete="SET NULL"))
    proveedor_id = Column(Integer, ForeignKey("proveedores.id", ondelete="SET NULL"))
    activo = Column(Boolean, default=True, server_default="1")

    categoria = relationship("Categoria", back_populates="productos")
    proveedor = relationship("Proveedor", back_populates="productos")
    detalle_ventas = relationship("DetalleVenta", back_populates="producto")
    movimientos = relationship("Movimiento", back_populates="producto")
    historial_precios = relationship("HistorialPrecio", back_populates="producto")


class Venta(Base):
    __tablename__ = "ventas"

    id = Column(Integer, primary_key=True)
    fecha = Column(DateTime, server_default="SYSDATETIME()")
    total = Column(Numeric(10, 2), nullable=False)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))

    usuario = relationship("Usuario", back_populates="ventas")
    detalles = relationship("DetalleVenta", back_populates="venta", cascade="all, delete-orphan")


class DetalleVenta(Base):
    __tablename__ = "detalle_ventas"

    id = Column(Integer, primary_key=True)
    venta_id = Column(Integer, ForeignKey("ventas.id", ondelete="CASCADE"), nullable=False)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False)
    cantidad = Column(Integer, nullable=False)
    precio = Column(Numeric(10, 2), nullable=False)

    venta = relationship("Venta", back_populates="detalles")
    producto = relationship("Producto", back_populates="detalle_ventas")


class Movimiento(Base):
    __tablename__ = "movimientos"

    id = Column(Integer, primary_key=True)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False)
    tipo = Column(String(20), nullable=False)
    cantidad = Column(Integer, nullable=False)
    fecha = Column(DateTime, server_default="SYSDATETIME()")
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))

    producto = relationship("Producto", back_populates="movimientos")
    usuario = relationship("Usuario", back_populates="movimientos")


class PedidoProveedor(Base):
    __tablename__ = "pedidos_proveedores"

    id = Column(Integer, primary_key=True)
    proveedor_id = Column(Integer, ForeignKey("proveedores.id", ondelete="CASCADE"), nullable=False)
    fecha_pedido = Column(DateTime, server_default="SYSDATETIME()")
    fecha_entrega = Column(DateTime)
    total = Column(Numeric(10, 2), nullable=False)

    proveedor = relationship("Proveedor", back_populates="pedidos_proveedores")
    detalle_pedidos = relationship("DetallePedidoProveedor", back_populates="pedido")


class DetallePedidoProveedor(Base):
    __tablename__ = "detalle_pedidos_proveedores"

    id = Column(Integer, primary_key=True)
    pedido_id = Column(Integer, ForeignKey("pedidos_proveedores.id", ondelete="CASCADE"), nullable=False)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False)
    cantidad = Column(Integer, nullable=False)
    precio = Column(Numeric(10, 2), nullable=False)

    pedido = relationship("PedidoProveedor", back_populates="detalle_pedidos")
    producto = relationship("Producto")


class Devolucion(Base):
    __tablename__ = "devoluciones"

    id = Column(Integer, primary_key=True)
    venta_id = Column(Integer, ForeignKey("ventas.id", ondelete="CASCADE"), nullable=False)
    fecha = Column(DateTime, server_default="SYSDATETIME()")
    motivo = Column(Text)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))

    venta = relationship("Venta")
    usuario = relationship("Usuario", back_populates="devoluciones")
    detalle_devoluciones = relationship("DetalleDevolucion", back_populates="devolucion")


class DetalleDevolucion(Base):
    __tablename__ = "detalle_devoluciones"

    id = Column(Integer, primary_key=True)
    devolucion_id = Column(Integer, ForeignKey("devoluciones.id", ondelete="CASCADE"), nullable=False)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False)
    cantidad = Column(Integer, nullable=False)
    precio = Column(Numeric(10, 2), nullable=False)

    devolucion = relationship("Devolucion", back_populates="detalle_devoluciones")
    producto = relationship("Producto")


class HistorialPrecio(Base):
    __tablename__ = "historial_precios"

    id = Column(Integer, primary_key=True)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False)
    precio_anterior = Column(Numeric(10, 2), nullable=False)
    precio_nuevo = Column(Numeric(10, 2), nullable=False)
    fecha_cambio = Column(DateTime, server_default="SYSDATETIME()")
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"))

    producto = relationship("Producto", back_populates="historial_precios")
    usuario = relationship("Usuario", back_populates="historial_precios")


class Sesion(Base):
    __tablename__ = "sesiones"

    id = Column(Integer, primary_key=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(512), nullable=False)
    fecha_inicio = Column(DateTime, server_default="SYSDATETIME()")
    fecha_fin = Column(DateTime)
    activa = Column(Boolean, default=True)

    usuario = relationship("Usuario", back_populates="sesiones")


class Auditoria(Base):
    __tablename__ = "auditoria"

    id = Column(Integer, primary_key=True)
    tabla_afectada = Column(String(100), nullable=False)
    accion = Column(String(20), nullable=False)
    id_registro = Column(Integer, nullable=False)
    usuario_nombre = Column(String(128))
    fecha = Column(DateTime, server_default="SYSDATETIME()")
    detalles = Column(Text)


class Configuracion(Base):
    __tablename__ = "configuraciones"

    id = Column(Integer, primary_key=True)
    clave = Column(String(100), nullable=False, unique=True)
    valor = Column(Text, nullable=False)
    descripcion = Column(Text)


class Metrica(Base):
    __tablename__ = "metricas"

    id = Column(Integer, primary_key=True)
    tipo_metrica = Column(String(50), nullable=False)
    valor = Column(Text, nullable=False)
    fecha = Column(DateTime, server_default="SYSDATETIME()")


class RegistroActividad(Base):
    __tablename__ = "registro_actividad"

    id = Column(Integer, primary_key=True)
    email = Column(String(255), nullable=False)
    ip = Column(String(45), nullable=False)
    fecha = Column(DateTime, server_default="SYSDATETIME()")
    accion = Column(String(50), nullable=False)


class BadAttemptModel(Base):
    __tablename__ = "bad_attempts"

    ip = Column(String(45), primary_key=True)
    route = Column(String(255), primary_key=True)
    attempts = Column(Integer, default=0)
    window_expires_at = Column(DateTime)
    last_attempt = Column(DateTime)


class BlockedIPModel(Base):
    __tablename__ = "blocked_ips"

    ip = Column(String(45), primary_key=True)
    blocked_until = Column(DateTime)
    reason = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)


class TokenRevocation(Base):
    __tablename__ = "token_revocations"

    jti = Column(String(64), primary_key=True)
    revoked_at = Column(DateTime, server_default="SYSDATETIME()")
    motivo = Column(String(100))
