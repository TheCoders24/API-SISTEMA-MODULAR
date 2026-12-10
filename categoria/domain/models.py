# domain/models.py
<<<<<<< HEAD
# importamos las librerias necesarias para el funcionamiento
from sqlalchemy import Column,Integer,String
from ...database.base import Base
from pydantic import BaseModel
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


    
class Categoria(Base):
    __tablename__ = "categorias"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True, nullable=False)  
=======
from pydantic import BaseModel, ConfigDict

from ...database.models import Categoria

__all__ = ["Categoria", "CategoriaBase", "CategoriaCreate", "CategoriaOut"]

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

class CategoriaBase(BaseModel):
    nombre: str

<<<<<<< HEAD
class CategoriaCreate(CategoriaBase):
    pass

class CategoriaOut(CategoriaBase):
    id: int
    
    class Config:
        from_attributes = True
=======

class CategoriaCreate(CategoriaBase):
    pass


class CategoriaOut(CategoriaBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
