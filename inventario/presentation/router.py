"""Endpoints de inventario: movimientos, pedidos y recepciones."""

from typing import Any, Dict, List, Optional

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ...database.session import get_db
from ...Login.auth import get_current_active_user
from ...Roles_system.roles_system import require_roles

router = APIRouter(prefix="/inventario", tags=["inventario"])


class MovimientoCreate(BaseModel):
    producto_id: int
    tipo: str = Field(..., pattern="^(entrada|salida)$")
    cantidad: int = Field(..., gt=0)
    motivo: Optional[str] = None


class PedidoDetalle(BaseModel):
    producto_id: int
    cantidad: int = Field(..., gt=0)
    precio: float = Field(..., gt=0)


class PedidoCreate(BaseModel):
    proveedor_id: int
    detalles: List[PedidoDetalle]


@router.post("/movimientos", status_code=status.HTTP_201_CREATED)
async def crear_movimiento(
    datos: MovimientoCreate,
    current_user: dict = Depends(get_current_active_user),
    _: dict = Depends(require_roles("vendedor", "admin")),
    db: AsyncSession = Depends(get_db),
):
    try:
        await db.execute(
            sa.text(
                """
                EXEC dbo.usp_registrar_movimiento
                    @producto_id = :producto_id,
                    @tipo = :tipo,
                    @cantidad = :cantidad,
                    @motivo = :motivo,
                    @usuario_id = :usuario_id
                """
            ),
            {
                "producto_id": datos.producto_id,
                "tipo": datos.tipo,
                "cantidad": datos.cantidad,
                "motivo": datos.motivo,
                "usuario_id": int(current_user["sub"]),
            },
        )
        await db.commit()
    except sa.exc.ProgrammingError as exc:
        await db.rollback()
        mensaje = str(exc)
        if "Stock insuficiente" in mensaje:
            raise HTTPException(status_code=400, detail="Stock insuficiente")
        if "Producto no encontrado" in mensaje:
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        raise HTTPException(status_code=400, detail="No se pudo registrar el movimiento")
    return {"mensaje": "Movimiento registrado", "tipo": datos.tipo}


@router.get("/movimientos")
async def listar_movimientos(
    producto_id: Optional[int] = None,
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    sql = """
        SELECT TOP (200) m.id, m.producto_id, p.nombre AS producto, m.tipo,
               m.cantidad, m.motivo, m.fecha
        FROM dbo.movimientos m
        INNER JOIN dbo.productos p ON p.id = m.producto_id
    """
    params: Dict[str, Any] = {}
    if producto_id is not None:
        sql += " WHERE m.producto_id = :producto_id"
        params["producto_id"] = producto_id
    sql += " ORDER BY m.fecha DESC, m.id DESC"
    resultado = await db.execute(sa.text(sql), params)
    return [dict(fila) for fila in resultado.mappings().all()]


@router.post("/pedidos", status_code=status.HTTP_201_CREATED)
async def crear_pedido(
    datos: PedidoCreate,
    current_user: dict = Depends(get_current_active_user),
    _: dict = Depends(require_roles("vendedor", "admin")),
    db: AsyncSession = Depends(get_db),
):
    import json

    resultado = await db.execute(
        sa.text(
            """
            EXEC dbo.usp_crear_pedido_proveedor
                @proveedor_id = :proveedor_id,
                @detalles = :detalles,
                @usuario_id = :usuario_id
            """
        ),
        {
            "proveedor_id": datos.proveedor_id,
            "detalles": json.dumps([d.model_dump() for d in datos.detalles]),
            "usuario_id": int(current_user["sub"]),
        },
    )
    pedido_id = resultado.scalar_one()
    await db.commit()
    return {"pedido_id": int(pedido_id)}


@router.post("/pedidos/{pedido_id}/recepcionar")
async def recepcionar_pedido(
    pedido_id: int,
    current_user: dict = Depends(get_current_active_user),
    _: dict = Depends(require_roles("vendedor", "admin")),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        sa.text(
            """
            EXEC dbo.usp_recepcionar_pedido
                @pedido_id = :pedido_id,
                @usuario_id = :usuario_id
            """
        ),
        {"pedido_id": pedido_id, "usuario_id": int(current_user["sub"])},
    )
    await db.commit()
    return {"mensaje": "Pedido recepcionado", "pedido_id": pedido_id}


@router.get("/pedidos")
async def listar_pedidos(
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    resultado = await db.execute(
        sa.text(
            """
            SELECT TOP (200) p.id, p.proveedor_id, pr.nombre AS proveedor,
                   p.fecha_pedido, p.fecha_entrega, p.total
            FROM dbo.pedidos_proveedores p
            LEFT JOIN dbo.proveedores pr ON pr.id = p.proveedor_id
            ORDER BY p.fecha_pedido DESC
            """
        )
    )
    return [dict(fila) for fila in resultado.mappings().all()]


class DevolucionCreate(BaseModel):
    venta_id: int
    detalles: List[PedidoDetalle]
    motivo: str = Field(..., min_length=3)


@router.post("/devoluciones", status_code=status.HTTP_201_CREATED)
async def crear_devolucion(
    datos: DevolucionCreate,
    current_user: dict = Depends(get_current_active_user),
    _: dict = Depends(require_roles("vendedor", "admin")),
    db: AsyncSession = Depends(get_db),
):
    import json

    resultado = await db.execute(
        sa.text(
            """
            EXEC dbo.usp_crear_devolucion
                @venta_id = :venta_id,
                @detalles = :detalles,
                @motivo = :motivo,
                @usuario_id = :usuario_id
            """
        ),
        {
            "venta_id": datos.venta_id,
            "detalles": json.dumps([d.model_dump() for d in datos.detalles]),
            "motivo": datos.motivo,
            "usuario_id": int(current_user["sub"]),
        },
    )
    devolucion_id = resultado.scalar_one()
    await db.commit()
    return {"devolucion_id": int(devolucion_id)}


@router.get("/devoluciones")
async def listar_devoluciones(
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    resultado = await db.execute(
        sa.text(
            """
            SELECT TOP (200) d.id, d.venta_id, d.fecha, d.motivo, d.estado
            FROM dbo.devoluciones d ORDER BY d.fecha DESC
            """
        )
    )
    return [dict(fila) for fila in resultado.mappings().all()]


class ClienteCreate(BaseModel):
    nombre: str = Field(..., min_length=1)
    email: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None


@router.post("/clientes", status_code=status.HTTP_201_CREATED)
async def crear_cliente(
    datos: ClienteCreate,
    current_user: dict = Depends(get_current_active_user),
    _: dict = Depends(require_roles("vendedor", "admin")),
    db: AsyncSession = Depends(get_db),
):
    resultado = await db.execute(
        sa.text(
            """
            INSERT INTO dbo.clientes (nombre, email, telefono, direccion)
            OUTPUT INSERTED.id
            VALUES (:nombre, :email, :telefono, :direccion)
            """
        ),
        datos.model_dump(),
    )
    cliente_id = resultado.scalar_one()
    await db.commit()
    return {"cliente_id": int(cliente_id)}


@router.get("/clientes")
async def listar_clientes(
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    resultado = await db.execute(
        sa.text(
            "SELECT id, nombre, email, telefono FROM dbo.clientes "
            "WHERE activo = 1 ORDER BY nombre"
        )
    )
    return [dict(fila) for fila in resultado.mappings().all()]


@router.get("/almacenes")
async def listar_almacenes(
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    resultado = await db.execute(
        sa.text(
            "SELECT id, nombre, direccion FROM dbo.almacenes "
            "WHERE activo = 1 ORDER BY nombre"
        )
    )
    return [dict(fila) for fila in resultado.mappings().all()]


@router.get("/stock-bajo")
async def stock_bajo(
    current_user: dict = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    resultado = await db.execute(
        sa.text("SELECT * FROM dbo.vista_stock_bajo ORDER BY stock ASC")
    )
    return [dict(fila) for fila in resultado.mappings().all()]
