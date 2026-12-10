<<<<<<< HEAD
from pydantic import BaseModel, Field, validator
from typing import Optional

class ProductoBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100, example="Teclado mecánico", description="Nombre del producto")
    descripcion: Optional[str] = Field(None, max_length=500, example="Teclado con switches azules", description="Descripción detallada del producto")
    precio: float = Field(..., gt=0, example=59.99, description="Precio en dólares")
    stock: int = Field(..., ge=0, example=10, description="Cantidad disponible en inventario")
    categoria_id: int = Field(..., example=1, description="ID de la categoría asociada")
    proveedor_id: int = Field(..., example=1, description="ID del proveedor asociado")

    @validator('nombre')
    def validar_nombre(cls, value):
        if value.strip() == '':
            raise ValueError("El nombre no puede estar vacío")
        return value.strip()

class ProductoCreate(ProductoBase):
    pass

class ProductoUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100, example="EJ: Teclado Mecanico")
=======
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductoBase(BaseModel):
    nombre: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Nombre del producto",
        json_schema_extra={"example": "Teclado mecánico"},
    )
    descripcion: Optional[str] = Field(
        None,
        max_length=500,
        description="Descripción detallada del producto",
        json_schema_extra={"example": "Teclado con switches azules"},
    )
    precio: float = Field(
        ..., gt=0, description="Precio en dólares", json_schema_extra={"example": 59.99}
    )
    stock: int = Field(
        ..., ge=0,
        description="Cantidad disponible en inventario",
        json_schema_extra={"example": 10},
    )
    categoria_id: Optional[int] = Field(
        None, description="ID de la categoría asociada",
        json_schema_extra={"example": 1},
    )
    proveedor_id: Optional[int] = Field(
        None, description="ID del proveedor asociado",
        json_schema_extra={"example": 1},
    )
    sku: Optional[str] = Field(None, max_length=50, description="SKU del producto")
    imagen_url: Optional[str] = Field(None, max_length=500)
    lote: Optional[str] = Field(None, max_length=100)
    fecha_caducidad: Optional[str] = Field(None, description="AAAA-MM-DD")

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El nombre no puede estar vacío")
        return value.strip()


class ProductoCreate(ProductoBase):
    pass


class ProductoUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    descripcion: Optional[str] = Field(None, max_length=500)
    precio: Optional[float] = Field(None, gt=0)
    stock: Optional[int] = Field(None, ge=0)
    categoria_id: Optional[int] = None
    proveedor_id: Optional[int] = None
<<<<<<< HEAD

class Producto(ProductoBase):
    id: int = Field(..., example=1, description="ID único del producto")

    class Config:
        orm_mode = True
        schema_extra = {
=======
    sku: Optional[str] = Field(None, max_length=50)
    imagen_url: Optional[str] = Field(None, max_length=500)
    lote: Optional[str] = Field(None, max_length=100)
    fecha_caducidad: Optional[str] = None


class Producto(ProductoBase):
    id: int = Field(..., description="ID único del producto")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
            "example": {
                "id": 1,
                "nombre": "Teclado mecánico",
                "descripcion": "Teclado con switches azules",
                "precio": 59.99,
                "stock": 10,
                "categoria_id": 1,
<<<<<<< HEAD
                "proveedor_id": 1
            }
        }
=======
                "proveedor_id": 1,
            }
        },
    )
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
