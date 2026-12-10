<<<<<<< HEAD
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from ...database.base import Base

class Proveedores(Base):
    __tablename__ = "proveedores"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True, nullable=False)
    contacto = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    email = Column(String, nullable=True)
=======
from ...database.models import Proveedores

__all__ = ["Proveedores"]
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
