# domain/models.py
from pydantic import BaseModel, ConfigDict

from ...database.models import Categoria

__all__ = ["Categoria", "CategoriaBase", "CategoriaCreate", "CategoriaOut"]


class CategoriaBase(BaseModel):
    nombre: str


class CategoriaCreate(CategoriaBase):
    pass


class CategoriaOut(CategoriaBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
