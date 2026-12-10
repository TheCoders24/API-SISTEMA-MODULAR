from abc import ABC, abstractmethod
<<<<<<< HEAD
from typing import List, Optional
=======
from typing import Any, Dict, List, Optional
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
from datetime import datetime
from .entities import Venta, EstadisticasVentas, ProductoVenta

class VentaRepository(ABC):
    @abstractmethod
    def get_by_id(self, venta_id: int) -> Optional[Venta]:
        pass
    
    @abstractmethod
    def get_all(self, skip: int = 0, limit: int = 100) -> List[Venta]:
        pass
    
    @abstractmethod
    def save(self, venta: Venta) -> Venta:
        pass
<<<<<<< HEAD
=======

    @abstractmethod
    def crear_venta_atomica(
        self,
        detalles: List[Dict[str, Any]],
        usuario_id: Optional[int] = None,
        cliente_id: Optional[int] = None,
        descuento: float = 0,
        impuesto: float = 0,
        forma_pago: Optional[str] = None,
        notas: Optional[str] = None,
    ) -> Optional[Venta]:
        pass

    @abstractmethod
    def eliminar_venta_atomica(self, venta_id: int) -> bool:
        pass
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    
    @abstractmethod
    def delete(self, venta_id: int) -> bool:
        pass
    
    @abstractmethod
    def get_by_fecha_range(self, fecha_inicio: datetime, fecha_fin: datetime) -> List[Venta]:
        pass
    
    @abstractmethod
    def get_by_producto(self, producto_id: int) -> List[Venta]:
        pass
    
    @abstractmethod
    def get_estadisticas(self) -> EstadisticasVentas:
        pass

class ProductoRepository(ABC):
    @abstractmethod
    def get_by_id(self, producto_id: int) -> Optional[ProductoVenta]:
        pass
    
    @abstractmethod
    def update_stock(self, producto_id: int, cantidad: int) -> bool:
        pass