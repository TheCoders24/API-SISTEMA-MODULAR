"""Repositorio de métricas con datos REALES de SQL Server.

Antes este archivo generaba datos aleatorios en memoria. Ahora todas las
cifras se calculan con consultas T-SQL sobre la misma base del sistema.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import sqlalchemy as sa

from ...database.session import async_session
from ..models.models import (
    Periodo,
    Tendencia,
    TipoGrafico,
    MetricaResumen,
    MetricaDetalle,
    GraficoMetrica,
    KPIDashboard,
    SerieGrafico,
    PuntoGrafico,
    AlertaMetrica,
)

_DIAS = {
    Periodo.DIARIO: 1,
    Periodo.SEMANAL: 7,
    Periodo.MENSUAL: 30,
    Periodo.ANUAL: 365,
    Periodo.PERSONALIZADO: 30,
}


class MetricasRepository:
    def __init__(self):
        self._cache: Dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _dias(periodo: Periodo) -> int:
        return _DIAS.get(periodo, 30)

    async def _uno(self, sql: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        async with async_session() as session:
            result = await session.execute(sa.text(sql), params or {})
            row = result.mappings().first()
            return dict(row) if row else {}

    async def _todos(self, sql: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        async with async_session() as session:
            result = await session.execute(sa.text(sql), params or {})
            return [dict(row) for row in result.mappings()]

    @staticmethod
    def _tendencia(actual: float, anterior: float) -> Tendencia:
        if anterior == 0:
            return Tendencia.ESTABLE if actual == 0 else Tendencia.ASCENDENTE
        cambio = (actual - anterior) / abs(anterior)
        if cambio > 0.02:
            return Tendencia.ASCENDENTE
        if cambio < -0.02:
            return Tendencia.DESCENDENTE
        return Tendencia.ESTABLE

    @staticmethod
    def _cambio(actual: float, anterior: float) -> str:
        if anterior == 0:
            return "Nuevo" if actual else "0%"
        pct = ((actual - anterior) / abs(anterior)) * 100
        return f"{pct:+.1f}%"

    async def _indicadores(self, periodo: Periodo) -> Dict[str, float]:
        dias = self._dias(periodo)
        hasta = datetime.now(timezone.utc).replace(tzinfo=None)
        desde = hasta - timedelta(days=dias)
        antes = desde - timedelta(days=dias)

        sql = """
            SELECT
                (SELECT COUNT(*) FROM dbo.ventas
                  WHERE fecha >= :desde AND fecha < :hasta) AS ventas_actuales,
                (SELECT COUNT(*) FROM dbo.ventas
                  WHERE fecha >= :antes AND fecha < :desde) AS ventas_anteriores,
                (SELECT ISNULL(SUM(total), 0) FROM dbo.ventas
                  WHERE fecha >= :desde AND fecha < :hasta) AS ingresos_actuales,
                (SELECT ISNULL(SUM(total), 0) FROM dbo.ventas
                  WHERE fecha >= :antes AND fecha < :desde) AS ingresos_anteriores,
                (SELECT ISNULL(AVG(total), 0) FROM dbo.ventas
                  WHERE fecha >= :desde AND fecha < :hasta) AS ticket_actual,
                (SELECT ISNULL(AVG(total), 0) FROM dbo.ventas
                  WHERE fecha >= :antes AND fecha < :desde) AS ticket_anterior,
                (SELECT COUNT(*) FROM dbo.usuarios WHERE is_active = 1) AS usuarios_activos,
                (SELECT COUNT(*) FROM dbo.usuarios) AS usuarios_totales,
                (SELECT COUNT(*) FROM dbo.productos) AS productos_totales,
                (SELECT COUNT(*) FROM dbo.productos WHERE stock < stock_minimo) AS stock_bajo,
                (SELECT ISNULL(SUM(stock * precio), 0) FROM dbo.productos) AS valor_inventario,
                (SELECT COUNT(DISTINCT categoria_id) FROM dbo.productos
                  WHERE categoria_id IS NOT NULL) AS categorias,
                (SELECT COUNT(DISTINCT proveedor_id) FROM dbo.productos
                  WHERE proveedor_id IS NOT NULL) AS proveedores
        """
        fila = await self._uno(
            sql,
            {"desde": desde, "hasta": hasta, "antes": antes},
        )
        return {k: float(v or 0) for k, v in fila.items()}

    # ------------------------------------------------------------------
    # API pública usada por MetricasService
    # ------------------------------------------------------------------
    async def obtener_dashboard(self, periodo: Periodo = Periodo.MENSUAL) -> Dict[str, Any]:
        i = await self._indicadores(periodo)

        resumen = [
            MetricaResumen(
                id="ventas",
                nombre="Ventas",
                valor=f"{int(i['ventas_actuales'])}",
                cambio=self._cambio(i["ventas_actuales"], i["ventas_anteriores"]),
                tendencia=self._tendencia(i["ventas_actuales"], i["ventas_anteriores"]),
                icono="shopping_cart",
                color="#3B82F6",
                categoria="ventas",
                descripcion="Ventas registradas en el periodo",
            ),
            MetricaResumen(
                id="ingresos",
                nombre="Ingresos",
                valor=f"${i['ingresos_actuales']:,.2f}",
                cambio=self._cambio(i["ingresos_actuales"], i["ingresos_anteriores"]),
                tendencia=self._tendencia(i["ingresos_actuales"], i["ingresos_anteriores"]),
                icono="attach_money",
                color="#10B981",
                categoria="ingresos",
                descripcion="Total de ventas del periodo",
            ),
            MetricaResumen(
                id="usuarios",
                nombre="Usuarios activos",
                valor=f"{int(i['usuarios_activos'])}",
                cambio=self._cambio(i["usuarios_activos"], 0),
                tendencia=Tendencia.ESTABLE,
                icono="people",
                color="#8B5CF6",
                categoria="usuarios",
                descripcion="Usuarios con cuenta activa",
            ),
            MetricaResumen(
                id="ticket_promedio",
                nombre="Ticket promedio",
                valor=f"${i['ticket_actual']:,.2f}",
                cambio=self._cambio(i["ticket_actual"], i["ticket_anterior"]),
                tendencia=self._tendencia(i["ticket_actual"], i["ticket_anterior"]),
                icono="receipt",
                color="#F59E0B",
                categoria="ventas",
                descripcion="Promedio por venta",
            ),
            MetricaResumen(
                id="stock_bajo",
                nombre="Productos con stock bajo",
                valor=f"{int(i['stock_bajo'])}",
                cambio="Actual",
                tendencia=Tendencia.ESTABLE,
                icono="warning",
                color="#EF4444",
                categoria="inventario",
                descripcion="Productos con menos de 10 unidades",
            ),
        ]

        resumen_por_id = {m.id: m for m in resumen}
        detalle = [
            self._detalle_desde_resumen(resumen_por_id["ventas"], i["ventas_actuales"], i["ventas_anteriores"], "ventas"),
            self._detalle_desde_resumen(resumen_por_id["ingresos"], i["ingresos_actuales"], i["ingresos_anteriores"], "$"),
            self._detalle_desde_resumen(resumen_por_id["ticket_promedio"], i["ticket_actual"], i["ticket_anterior"], "$"),
        ]

        dias = self._dias(periodo)
        primeros = [m for m in resumen[:4]]

        serie_ventas = await self._todos(
            """
            SELECT CAST(fecha AS DATE) AS dia,
                   COUNT(*) AS ventas,
                   ISNULL(SUM(total), 0) AS ingresos
            FROM dbo.ventas
            WHERE fecha >= DATEADD(DAY, -:dias, SYSDATETIME())
            GROUP BY CAST(fecha AS DATE)
            ORDER BY dia
            """,
            {"dias": dias},
        )
        grafico_ventas = GraficoMetrica(
            id="grafico_ventas_tiempo",
            titulo="Ventas e ingresos por día",
            subtitulo=f"Últimos {dias} días",
            series=[
                SerieGrafico(
                    nombre="Ventas",
                    datos=[PuntoGrafico(x=str(r["dia"]), y=float(r["ventas"])) for r in serie_ventas],
                    color="#3B82F6",
                ),
                SerieGrafico(
                    nombre="Ingresos",
                    datos=[PuntoGrafico(x=str(r["dia"]), y=float(r["ingresos"])) for r in serie_ventas],
                    color="#10B981",
                    tipo=TipoGrafico.AREA,
                ),
            ],
            tipo=TipoGrafico.LINEA,
        )

        por_categoria = await self._todos(
            """
            SELECT ISNULL(c.nombre, N'Sin categoría') AS categoria,
                   COUNT(*) AS unidades,
                   ISNULL(SUM(dv.cantidad * dv.precio), 0) AS ingresos
            FROM dbo.detalle_ventas dv
            INNER JOIN dbo.productos p ON dv.producto_id = p.id
            LEFT JOIN dbo.categorias c ON p.categoria_id = c.id
            GROUP BY ISNULL(c.nombre, N'Sin categoría')
            ORDER BY ingresos DESC
            """
        )
        grafico_categorias = GraficoMetrica(
            id="grafico_ventas_categoria",
            titulo="Ingresos por categoría",
            series=[
                SerieGrafico(
                    nombre="Ingresos",
                    datos=[
                        PuntoGrafico(x=r["categoria"], y=float(r["ingresos"]))
                        for r in por_categoria
                    ],
                    color="#8B5CF6",
                )
            ],
            tipo=TipoGrafico.BARRA,
        )

        kpis = [
            KPIDashboard(
                id="kpi_ingresos",
                nombre="Ingresos",
                valor=i["ingresos_actuales"],
                unidad="$",
                objetivo=max(i["ingresos_anteriores"] * 1.1, 1),
                progreso=round(min(i["ingresos_actuales"] / max(i["ingresos_anteriores"] * 1.1, 1), 1) * 100, 2),
                estado="excelente" if i["ingresos_actuales"] >= i["ingresos_anteriores"] else "regular",
                tendencia=self._tendencia(i["ingresos_actuales"], i["ingresos_anteriores"]),
            ),
            KPIDashboard(
                id="kpi_inventario",
                nombre="Valor de inventario",
                valor=i["valor_inventario"],
                unidad="$",
                objetivo=max(i["valor_inventario"], 1),
                progreso=100.0,
                estado="bueno",
                tendencia=Tendencia.ESTABLE,
            ),
        ]

        return {
            "id": f"dashboard-{periodo.value}",
            "nombre": "Dashboard de inventario",
            "descripcion": "Métricas calculadas desde SQL Server",
            "metricas_resumen": primeros,
            "metricas_detalle": detalle,
            "graficos": [grafico_ventas, grafico_categorias],
            "kpis": kpis,
            "periodo": periodo,
            "fecha_actualizacion": datetime.now(timezone.utc).replace(tzinfo=None),
            "configuracion": {
                "layout": {},
                "metricas_visibles": [m.id for m in primeros],
                "tema": "claro",
                "actualizacion_automatica": True,
                "intervalo_actualizacion": 300,
            },
            "analisis_insights": [
                {
                    "tipo": "inventario",
                    "mensaje": f"{int(i['stock_bajo'])} productos tienen stock bajo",
                    "severidad": "advertencia" if i["stock_bajo"] else "info",
                }
            ],
        }

    @staticmethod
    def _detalle_desde_resumen(
        resumen: MetricaResumen, actual: float, anterior: float, unidad: str
    ) -> MetricaDetalle:
        return MetricaDetalle(
            id=resumen.id,
            nombre=resumen.nombre,
            valor_actual=actual,
            valor_anterior=anterior,
            cambio_porcentual=((actual - anterior) / abs(anterior) * 100) if anterior else 0,
            tendencia=resumen.tendencia,
            unidad=unidad,
            meta=None,
            progreso_meta=None,
            periodo_comparacion="periodo anterior",
            datos_historicos=[],
        )

    async def obtener_metrica_detalle(self, metrica_id: str) -> Optional[MetricaDetalle]:
        dashboard = await self.obtener_dashboard()
        for detalle in dashboard["metricas_detalle"]:
            if detalle.id == metrica_id:
                return detalle
        return None

    async def obtener_grafico(self, grafico_id: str) -> Optional[GraficoMetrica]:
        dashboard = await self.obtener_dashboard()
        for grafico in dashboard["graficos"]:
            if grafico.id == grafico_id:
                return grafico
        return None

    async def generar_serie_temporal(
        self,
        metrica_id: str,
        fecha_inicio: datetime,
        fecha_fin: datetime,
    ) -> Dict[str, Any]:
        columna = "SUM(total)" if metrica_id in {"ingresos", "ticket_promedio"} else "COUNT(*)"
        filas = await self._todos(
            f"""
            SELECT CAST(fecha AS DATE) AS dia, {columna} AS valor
            FROM dbo.ventas
            WHERE fecha >= :inicio AND fecha <= :fin
            GROUP BY CAST(fecha AS DATE)
            ORDER BY dia
            """,
            {"inicio": fecha_inicio, "fin": fecha_fin},
        )
        datos = [PuntoGrafico(x=str(r["dia"]), y=float(r["valor"] or 0)) for r in filas]
        valores = [p.y for p in datos]
        promedio = sum(valores) / len(valores) if valores else 0.0
        return {
            "nombre": metrica_id,
            "datos": datos,
            "estadisticas": {
                "min": min(valores) if valores else 0.0,
                "max": max(valores) if valores else 0.0,
                "promedio": promedio,
                "total": sum(valores),
            },
            "tendencia": self._tendencia(valores[-1] if valores else 0, valores[0] if valores else 0).value,
        }

    async def obtener_analisis_comparativo(
        self, periodo1: Periodo, periodo2: Periodo
    ) -> Dict[str, Any]:
        actual = await self._indicadores(periodo1)
        anterior = await self._indicadores(periodo2)
        claves = [
            ("ventas", "ventas_actuales", "ventas_anteriores"),
            ("ingresos", "ingresos_actuales", "ingresos_anteriores"),
            ("ticket", "ticket_actual", "ticket_anterior"),
        ]
        comparativa: Dict[str, Dict[str, float]] = {}
        mejoradas: List[str] = []
        empeoradas: List[str] = []
        for nombre, ka, kb in claves:
            a, b = actual.get(ka, 0), anterior.get(kb, 0)
            comparativa[nombre] = {
                "actual": a,
                "anterior": b,
                "cambio_porcentual": ((a - b) / abs(b) * 100) if b else 0,
            }
            (mejoradas if a >= b else empeoradas).append(nombre)
        return {
            "periodo_actual": {k: v for k, v in actual.items() if k.endswith("_actuales") or k == "ticket_actual"},
            "periodo_anterior": {k: v for k, v in anterior.items() if k.endswith("_anteriores") or k == "ticket_anterior"},
            "comparativa": comparativa,
            "metricas_mejoradas": mejoradas,
            "metricas_empeoradas": empeoradas,
            "recomendaciones": [
                {
                    "metrica": "stock_bajo",
                    "mensaje": "Revisar productos con stock menor a 10 unidades",
                }
            ],
        }

    async def obtener_alertas(self) -> List[Dict[str, Any]]:
        filas = await self._todos(
            """
            SELECT TOP (20) p.id AS producto_id, p.nombre, p.stock
            FROM dbo.productos p
            WHERE p.stock < stock_minimo
            ORDER BY p.stock ASC
            """
        )
        return [
            {
                "id": f"alerta-stock-{r['producto_id']}",
                "tipo": "advertencia",
                "titulo": f"Stock bajo: {r['nombre']}",
                "descripcion": f"Quedan {int(r['stock'])} unidades",
                "metrica_id": "stock_bajo",
                "valor_actual": float(r["stock"]),
                "valor_umbral": 10.0,
                "severidad": "alta" if r["stock"] < 5 else "media",
                "fecha_deteccion": datetime.now(timezone.utc).replace(tzinfo=None),
                "fecha_resolucion": None,
                "estado": "activa",
                "accion_recomendada": "Realizar pedido al proveedor",
            }
            for r in filas
        ]
