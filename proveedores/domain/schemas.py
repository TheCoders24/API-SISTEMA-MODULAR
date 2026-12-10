<<<<<<< HEAD
from pydantic import BaseModel, EmailStr, Field
=======
from pydantic import BaseModel, ConfigDict, EmailStr, Field
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
from typing import Optional
from datetime import datetime

class ProveedorBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100, description="Nombre del proveedor")
    contacto: Optional[str] = Field(None, max_length=100, description="Persona de contacto")
    telefono: Optional[str] = Field(None, max_length=20, description="Teléfono de contacto")
    email: Optional[EmailStr] = Field(None, description="Email de contacto")

class ProveedorCreate(ProveedorBase):
    pass

class ProveedorUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
    contacto: Optional[str] = Field(None, max_length=100)
    telefono: Optional[str] = Field(None, max_length=20)
    email: Optional[EmailStr] = Field(None)

class ProveedorOut(ProveedorBase):
    id: int
    
<<<<<<< HEAD
    class Config:
        from_attributes = True
=======
    model_config = ConfigDict(from_attributes=True)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
