/* ============================================================
   Sistema Modular de Inventario - SQL Server
   04 - Consultas utiles (reportes y diagnostico)
   ------------------------------------------------------------
   Ejecutar manualmente en SSMS. No crea objetos.
   ============================================================ */

USE [db_sistema_inventario];
GO

/* ------------------------------------------------------------
   1. Dashboard principal
   ------------------------------------------------------------ */
SELECT
    (SELECT COUNT(*) FROM dbo.productos WHERE stock < 10) AS productos_stock_bajo,
    (SELECT ISNULL(SUM(total), 0)
     FROM dbo.ventas
     WHERE CAST(fecha AS DATE) = CAST(SYSDATETIME() AS DATE)) AS ventas_hoy,
    (SELECT COUNT(*)
     FROM dbo.ventas
     WHERE CAST(fecha AS DATE) = CAST(SYSDATETIME() AS DATE)) AS transacciones_hoy,
    (SELECT ISNULL(SUM(stock * precio), 0) FROM dbo.productos) AS valor_inventario;
GO

/* ------------------------------------------------------------
   2. Ventas del dia con detalle
   ------------------------------------------------------------ */
SELECT
    v.id,
    v.fecha,
    COALESCE(u.nombre, N'Sistema') AS vendedor,
    v.total,
    p.nombre AS producto,
    dv.cantidad,
    dv.precio AS precio_unitario
FROM dbo.ventas v
LEFT JOIN dbo.usuarios u       ON v.usuario_id = u.id
INNER JOIN dbo.detalle_ventas dv ON v.id = dv.venta_id
INNER JOIN dbo.productos p     ON dv.producto_id = p.id
WHERE CAST(v.fecha AS DATE) = CAST(SYSDATETIME() AS DATE)
ORDER BY v.id, p.nombre;
GO

/* ------------------------------------------------------------
   3. Productos mas vendidos (Top 10)
   ------------------------------------------------------------ */
SELECT TOP (10)
    p.nombre,
    SUM(dv.cantidad)               AS total_vendido,
    SUM(dv.cantidad * dv.precio)   AS ingresos_totales
FROM dbo.productos p
INNER JOIN dbo.detalle_ventas dv ON p.id = dv.producto_id
GROUP BY p.id, p.nombre
ORDER BY total_vendido DESC;
GO

/* ------------------------------------------------------------
   4. Tendencias mensuales
   ------------------------------------------------------------ */
SELECT
    YEAR(v.fecha)  AS anio,
    MONTH(v.fecha) AS mes,
    COUNT(*)       AS ventas_totales,
    SUM(v.total)   AS ingresos_totales,
    AVG(v.total)   AS ticket_promedio
FROM dbo.ventas v
GROUP BY YEAR(v.fecha), MONTH(v.fecha)
ORDER BY anio, mes;
GO

/* ------------------------------------------------------------
   5. Rotacion de inventario (ultimos 30 dias)
   ------------------------------------------------------------ */
SELECT
    p.nombre,
    p.stock,
    ISNULL(SUM(dv.cantidad), 0) AS vendidos_30d,
    CASE
        WHEN p.stock > 0 THEN CAST(ISNULL(SUM(dv.cantidad), 0) AS DECIMAL(10,2)) / p.stock
        ELSE 0
    END AS ratio_rotacion
FROM dbo.productos p
LEFT JOIN dbo.detalle_ventas dv ON p.id = dv.producto_id
LEFT JOIN dbo.ventas v          ON dv.venta_id = v.id
     AND v.fecha >= DATEADD(DAY, -30, CAST(SYSDATETIME() AS DATE))
GROUP BY p.id, p.nombre, p.stock
ORDER BY ratio_rotacion DESC;
GO

/* ------------------------------------------------------------
   6. Stock bajo con categoria y proveedor
   ------------------------------------------------------------ */
SELECT * FROM dbo.vista_stock_bajo ORDER BY stock ASC;
GO

/* ------------------------------------------------------------
   7. Ventas por vendedor
   ------------------------------------------------------------ */
SELECT
    COALESCE(u.nombre, N'Sistema') AS vendedor,
    COUNT(v.id)  AS total_ventas,
    SUM(v.total) AS ingresos
FROM dbo.ventas v
LEFT JOIN dbo.usuarios u ON v.usuario_id = u.id
GROUP BY COALESCE(u.nombre, N'Sistema')
ORDER BY ingresos DESC;
GO

/* ------------------------------------------------------------
   8. Reporte por periodo usando la funcion
   ------------------------------------------------------------ */
SELECT *
FROM dbo.fn_reporte_ventas_periodo(
    DATEADD(DAY, -30, CAST(SYSDATETIME() AS DATE)),
    CAST(SYSDATETIME() AS DATE)
)
ORDER BY fecha;
GO

/* ------------------------------------------------------------
   9. Ultimos movimientos de inventario
   ------------------------------------------------------------ */
SELECT TOP (50) *
FROM dbo.vista_movimientos_completo
ORDER BY fecha DESC;
GO

/* ------------------------------------------------------------
   10. Auditoria reciente
   ------------------------------------------------------------ */
SELECT TOP (100)
    id,
    tabla_afectada,
    accion,
    id_registro,
    usuario_nombre,
    fecha,
    detalles
FROM dbo.auditoria
ORDER BY fecha DESC, id DESC;
GO
