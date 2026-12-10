from typing import Optional, List
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
import logging
from ...productos.models.models import Producto 

_COLUMNS = (
    "id, nombre, descripcion, precio, stock, categoria_id, proveedor_id, "
    "sku, imagen_url, lote, fecha_caducidad, activo"
)


class ProductRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def commit(self) -> None:
        await self.db.commit()

    async def rollback(self) -> None:
        await self.db.rollback()
    
    async def get_by_id(self, product_id: int) -> Optional[Producto]:
        result = await self.db.execute(sa.select(Producto).where(Producto.id == product_id))
        return result.scalar_one_or_none()
    
    async def get_by_name(self, nombre: str):
        result = await self.db.execute(
            sa.text(f"SELECT {_COLUMNS} FROM productos WHERE nombre = :nombre AND activo = 1"),
            {"nombre": nombre}
        )
        return result.fetchone()
    
    async def create(self, data: dict):
        result = await self.db.execute(
            sa.text("""
                SET NOCOUNT ON;

                DECLARE @Inserted TABLE (
                    id                  INT,
                    nombre              NVARCHAR(100),
                    descripcion         NVARCHAR(MAX),
                    precio              DECIMAL(10,2),
                    stock               INT,
                    categoria_id        INT,
                    proveedor_id        INT,
                    fecha_creacion      DATETIME2(0),
                    fecha_actualizacion DATETIME2(0),
                    sku                 NVARCHAR(50),
                    imagen_url          NVARCHAR(500),
                    lote                NVARCHAR(100),
                    fecha_caducidad     DATE,
                    activo              BIT
                );

                INSERT INTO productos
                    (nombre, descripcion, precio, stock, categoria_id, proveedor_id,
                     sku, imagen_url, lote, fecha_caducidad)
                OUTPUT INSERTED.id, INSERTED.nombre, INSERTED.descripcion, INSERTED.precio,
                       INSERTED.stock, INSERTED.categoria_id, INSERTED.proveedor_id,
                       INSERTED.fecha_creacion, INSERTED.fecha_actualizacion,
                       INSERTED.sku, INSERTED.imagen_url, INSERTED.lote,
                       INSERTED.fecha_caducidad, INSERTED.activo
                INTO @Inserted
                VALUES (:nombre, :descripcion, :precio, :stock, :categoria_id, :proveedor_id,
                        :sku, :imagen_url, :lote, :fecha_caducidad);

                SELECT * FROM @Inserted;
            """),
            data
        )
        return result.fetchone()
    
    async def obtener_todos_productos(self, skip: int = 0, limit: int = 100) -> List[dict]:
        try:
            result = await self.db.execute(
                sa.text(
                    f"SELECT {_COLUMNS} FROM productos "
                    "WHERE activo = 1 "
                    "ORDER BY id OFFSET :skip ROWS FETCH NEXT :limit ROWS ONLY"
                ),
                {"skip": skip, "limit": limit},
            )
            rows = result.fetchall()
            return [dict(row._mapping) for row in rows]
        except Exception as e:
            logging.error(f"Error al obtener productos: {str(e)}")
            raise Exception(f"Error al obtener productos: {str(e)}")
        
    async def delete(self, id: int) -> bool:
        """Borrado lógico: conserva el historial de ventas."""
        try:
            result = await self.db.execute(
                sa.text("UPDATE productos SET activo = 0 WHERE id = :id AND activo = 1"),
                {"id": id},
            )
            return result.rowcount > 0
        except Exception as e:
            logging.error(f"Error al eliminar el producto: {str(e)}")
            await self.db.rollback()
            return False


    async def update(self, product_id: int, data: dict) -> Optional[dict]:
        try:
            # Construir la consulta UPDATE dinámicamente
            set_clauses = []
            params = {"product_id": product_id}

            # Whitelist: solo columnas permitidas.
            allowed_fields = {
                "nombre", "descripcion", "precio", "stock",
                "categoria_id", "proveedor_id", "sku", "imagen_url",
                "lote", "fecha_caducidad",
            }

            for key, value in data.items():
                if key in allowed_fields and value is not None:
                    set_clauses.append(f"{key} = :{key}")
                    params[key] = value
            
            if not set_clauses:
                return None  # No hay campos para actualizar
                
            query = f"""
                SET NOCOUNT ON;

                DECLARE @Updated TABLE (
                    id                  INT,
                    nombre              NVARCHAR(100),
                    descripcion         NVARCHAR(MAX),
                    precio              DECIMAL(10,2),
                    stock               INT,
                    categoria_id        INT,
                    proveedor_id        INT,
                    fecha_creacion      DATETIME2(0),
                    fecha_actualizacion DATETIME2(0),
                    sku                 NVARCHAR(50),
                    imagen_url          NVARCHAR(500),
                    lote                NVARCHAR(100),
                    fecha_caducidad     DATE,
                    activo              BIT
                );

                UPDATE productos
                SET {', '.join(set_clauses)}
                OUTPUT INSERTED.id, INSERTED.nombre, INSERTED.descripcion, INSERTED.precio,
                       INSERTED.stock, INSERTED.categoria_id, INSERTED.proveedor_id,
                       INSERTED.fecha_creacion, INSERTED.fecha_actualizacion,
                       INSERTED.sku, INSERTED.imagen_url, INSERTED.lote,
                       INSERTED.fecha_caducidad, INSERTED.activo
                INTO @Updated
                WHERE id = :product_id;

                SELECT * FROM @Updated;
            """
            
            result = await self.db.execute(sa.text(query), params)

            updated_product = result.fetchone()
            return dict(updated_product._mapping) if updated_product else None
            
        except Exception as e:
            logging.error(f"Error al actualizar el producto: {str(e)}")
            await self.db.rollback()
            raise e