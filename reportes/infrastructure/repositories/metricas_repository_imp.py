"""Métricas de reportes calculadas desde SQL Server (sin datos random)."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import sqlalchemy as sa

from ....database.session import async_session
from ...domain.entities.metricas import (
    Dashboard,
    MetricaResumen,
    MetricaDetalle,
    Grafico,
    SerieGrafico,
    KPI,
    Insight,
    MetricasRealtime,
    DatoHistorico,
    Periodo,
    Tendencia,
)
from ...domain.repositories.metricas_repository import MetricasRepository

_DIAS = {
    Periodo.DIARIO: 1,
    Periodo.SEMANAL: 7,
    Periodo.MENSUAL: 30,
    Periodo.ANUAL: 365,
}


class MetricasRepositoryImpl(MetricasRepository):
    async def _todos(self, sql: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        async with async_session() as session:
            result = await session.execute(sa.text(sql), params or {})
            return [dict(row) for row in result.mappings()]

    async def _uno(self, sql: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        filas = await self._todos(sql, params)
        return filas[0] if filas else {}

    @staticmethod
    def _tendencia(actual: float, anterior: float) -> Tendencia:
        if anterior == 0:
            return Tendencia.ESTABLE if actual == 0 else Tendencia.ASCENDENTE
        if actual > anterior * 1.02:
            return Tendencia.ASCENDENTE
        if actual < anterior * 0.98:
            return Tendencia.DESCENDENTE
        return Tendencia.ESTABLE

    @staticmethod
    def _cambio(actual: float, anterior: float) -> str:
        if anterior == 0:
            return "Nuevo" if actual else "0%"
        return f"{((actual - anterior) / abs(anterior)) * 100:+.1f}%"

    async def obtener_dashboard(
        self, periodo: Periodo, usuario_id: Optional[str] = None
    ) -> Dashboard:
        dias = _DIAS.get(periodo, 30)
        hasta = datetime.now(timezone.utc).replace(tzinfo=None)
        desde = hasta - timedelta(days=dias)
        antes = desde - timedelta(days=dias)

        i = await self._uno(
            """
            SELECT
                (SELECT COUNT(*) FROM dbo.ventas WHERE fecha >= :desde AND fecha < :hasta) AS ventas,
                (SELECT COUNT(*) FROM dbo.ventas WHERE fecha >= :antes AND fecha < :desde) AS ventas_ant,
                (SELECT ISNULL(SUM(total),0) FROM dbo.ventas WHERE fecha >= :desde AND fecha < :hasta) AS ingresos,
                (SELECT ISNULL(SUM(total),0) FROM dbo.ventas WHERE fecha >= :antes AND fecha < :desde) AS ingresos_ant,
                (SELECT COUNT(*) FROM dbo.usuarios WHERE is_active = 1) AS usuarios,
                (SELECT COUNT(*) FROM dbo.pedidos_proveedores) AS pedidos,
                (SELECT COUNT(*) FROM dbo.productos WHERE stock < stock_minimo) AS stock_bajo
            """,
            {"desde": desde, "hasta": hasta, "antes": antes},
        )
        ventas = float(i.get("ventas") or 0)
        ventas_ant = float(i.get("ventas_ant") or 0)
        ingresos = float(i.get("ingresos") or 0)
        ingresos_ant = float(i.get("ingresos_ant") or 0)
        usuarios = float(i.get("usuarios") or 0)
        pedidos = float(i.get("pedidos") or 0)
        stock_bajo = float(i.get("stock_bajo") or 0)

        resumen = [
            MetricaResumen("ventas_totales", "Ventas Totales", f"${ingresos:,.2f}",
                           self._cambio(ingresos, ingresos_ant),
                           self._tendencia(ingresos, ingresos_ant), "dollar-sign", "blue", "finanzas"),
            MetricaResumen("usuarios_activos", "Usuarios Activos", f"{int(usuarios):,}",
                           "Actual", Tendencia.ESTABLE, "users", "green", "usuarios"),
            MetricaResumen("pedidos_totales", "Pedidos Totales", f"{int(pedidos):,}",
                           "Actual", Tendencia.ESTABLE, "shopping-cart", "orange", "operaciones"),
            MetricaResumen("stock_bajo", "Stock Bajo", f"{int(stock_bajo):,}",
                           "Actual", Tendencia.ESTABLE, "alert-triangle", "red", "inventario"),
        ]

        detalle = [
            MetricaDetalle("ventas_totales", "Ventas Totales", ingresos,
                           ((ingresos - ingresos_ant) / abs(ingresos_ant) * 100) if ingresos_ant else 0,
                           "USD", max(ingresos_ant * 1.1, 1),
                           min(ingresos / max(ingresos_ant * 1.1, 1), 1) * 100),
            MetricaDetalle("pedidos_totales", "Pedidos Totales", ventas,
                           ((ventas - ventas_ant) / abs(ventas_ant) * 100) if ventas_ant else 0,
                           "pedidos", max(ventas_ant * 1.1, 1),
                           min(ventas / max(ventas_ant * 1.1, 1), 1) * 100),
        ]

        serie = await self._todos(
            """
            SELECT CAST(fecha AS DATE) AS dia, COUNT(*) AS ventas,
                   ISNULL(SUM(total),0) AS ingresos
            FROM dbo.ventas
            WHERE fecha >= DATEADD(DAY, -:dias, SYSDATETIME())
            GROUP BY CAST(fecha AS DATE)
            ORDER BY dia
            """,
            {"dias": dias},
        )
        grafico_ventas = Grafico(
            id="grafico_ventas",
            titulo=f"Ventas diarias - últimos {dias} días",
            tipo="linea",
            series=[
                SerieGrafico(
                    nombre="Ingresos",
                    datos=[{"x": str(r["dia"]), "y": float(r["ingresos"])} for r in serie],
                    color="#3B82F6",
                )
            ],
        )

        categorias = await self._todos(
            """
            SELECT ISNULL(c.nombre, N'Sin categoría') AS categoria,
                   ISNULL(SUM(dv.cantidad * dv.precio),0) AS ingresos
            FROM dbo.detalle_ventas dv
            INNER JOIN dbo.productos p ON dv.producto_id = p.id
            LEFT JOIN dbo.categorias c ON p.categoria_id = c.id
            GROUP BY ISNULL(c.nombre, N'Sin categoría')
            ORDER BY ingresos DESC
            """
        )
        grafico_categorias = Grafico(
            id="grafico_categorias",
            titulo="Ingresos por categoría",
            tipo="pastel",
            series=[
                SerieGrafico(
                    nombre="Ingresos",
                    datos=[
                        {"x": r["categoria"], "y": float(r["ingresos"]),
                         "etiqueta": r["categoria"]}
                        for r in categorias
                    ],
                    color="#8B5CF6",
                )
            ],
        )

        kpis = [
            KPI("kpi_ventas", "Ventas por usuario", float(ventas / max(usuarios, 1)),
                "USD", 35.0,
                min((ventas / max(usuarios, 1)) / 35.0, 1) * 100, "bueno"),
        ]
        insights = []
        if stock_bajo:
            insights.append(
                Insight("advertencia", "Stock bajo",
                        f"{int(stock_bajo)} productos requieren reposición", "medio")
            )
        if ingresos >= ingresos_ant and ingresos_ant:
            insights.append(
                Insight("positivo", "Crecimiento",
                        f"Ingresos {self._cambio(ingresos, ingresos_ant)} vs periodo anterior", "alto")
            )

        return Dashboard(
            id="dashboard_principal",
            nombre="Dashboard Principal",
            metricas_resumen=resumen,
            metricas_detalle=detalle,
            graficos=[grafico_ventas, grafico_categorias],
            kpis=kpis,
            fecha_actualizacion=datetime.now(timezone.utc).replace(tzinfo=None),
            analisis_insights=insights,
        )

    async def obtener_metricas_realtime(self) -> MetricasRealtime:
        fila = await self._uno(
            """
            SELECT
                (SELECT COUNT(*) FROM dbo.user_sessions WHERE is_active = 1) AS conectados,
                (SELECT COUNT(*) FROM dbo.pedidos_proveedores WHERE fecha_entrega IS NULL) AS pendientes,
                (SELECT COUNT(*) FROM dbo.suspicious_logs
                  WHERE created_at >= CAST(SYSDATETIME() AS DATE)) AS incidentes
            """
        )
        return MetricasRealtime(
            usuarios_conectados=int(fila.get("conectados") or 0),
            pedidos_pendientes=int(fila.get("pendientes") or 0),
            tickets_soporte=int(fila.get("incidentes") or 0),
            tiempo_respuesta=0.0,
            timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
        )

    async def obtener_metricas_historicas(
        self, metrica_id: str, dias: int = 7
    ) -> List[DatoHistorico]:
        columna = "SUM(total)" if "ingreso" in metrica_id.lower() else "COUNT(*)"
        filas = await self._todos(
            f"""
            SELECT CAST(fecha AS DATE) AS dia, {columna} AS valor
            FROM dbo.ventas
            WHERE fecha >= DATEADD(DAY, -:dias, SYSDATETIME())
            GROUP BY CAST(fecha AS DATE)
            ORDER BY dia
            """,
            {"dias": dias},
        )
        valores = [float(r["valor"] or 0) for r in filas]
        resultado = []
        for idx, r in enumerate(filas):
            valor = float(r["valor"] or 0)
            anterior = valores[idx - 1] if idx else valor
            resultado.append(
                DatoHistorico(
                    fecha=str(r["dia"]),
                    valor=valor,
                    cambio=((valor - anterior) / abs(anterior) * 100) if anterior else 0,
                    meta=None,
                )
            )
        return resultado

    async def crear_kpi_config(
        self, nombre: str, metrica_id: str, objetivo: float, unidad: str
    ) -> Dict[str, Any]:
        clave = f"kpi_{metrica_id}_{nombre}"
        async with async_session() as session:
            await session.execute(
                sa.text(
                    """
                    MERGE dbo.configuraciones AS t
                    USING (SELECT :clave AS clave) AS s ON t.clave = s.clave
                    WHEN MATCHED THEN UPDATE SET valor = :valor
                    WHEN NOT MATCHED THEN INSERT (clave, valor, descripcion)
                        VALUES (:clave, :valor, :descripcion);
                    """
                ),
                {"clave": clave, "valor": str(objetivo),
                 "descripcion": f"{nombre} ({unidad})"},
            )
            await session.commit()
        return {"id": clave, "nombre": nombre, "metrica_id": metrica_id,
                "objetivo": objetivo, "unidad": unidad,
                "created_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()}

    async def guardar_metrica_historica(
        self,
        metrica_id: str,
        valor: float,
        cambio: float = 0.0,
        meta: Optional[float] = None,
    ) -> None:
        async with async_session() as session:
            await session.execute(
                sa.text(
                    """
                    INSERT INTO dbo.metricas (tipo_metrica, valor, fecha)
                    VALUES (:tipo, :valor, SYSDATETIME())
                    """
                ),
                {"tipo": metrica_id, "valor": f"{valor}|{cambio}|{meta or ''}"},
            )
            await session.commit()
