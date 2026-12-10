/* ============================================================
   Sistema Modular de Inventario - SQL Server
   02 - Vistas, funciones, procedimientos y triggers
   ------------------------------------------------------------
   Ejecutar despues de 01_schema.sql
   Requiere SQL Server 2017+ por STRING_AGG.
   ============================================================ */

USE [db_sistema_inventario];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ============================================================
   VISTAS
   ============================================================ */

CREATE OR ALTER VIEW dbo.vista_ventas_detalladas
AS
SELECT
    v.id,
    v.fecha,
    COALESCE(u.nombre, N'Sistema') AS vendedor,
    v.total,
    COUNT(dv.id)                   AS cantidad_productos,
    STRING_AGG(p.nombre, N', ')    AS productos
FROM dbo.ventas v
LEFT JOIN dbo.usuarios u       ON v.usuario_id = u.id
INNER JOIN dbo.detalle_ventas dv ON v.id = dv.venta_id
INNER JOIN dbo.productos p     ON dv.producto_id = p.id
GROUP BY v.id, v.fecha, COALESCE(u.nombre, N'Sistema'), v.total;
GO

CREATE OR ALTER VIEW dbo.vista_stock_bajo
AS
SELECT
    p.id,
    p.nombre,
    p.stock,
    COALESCE(c.nombre, N'Sin categoria')  AS categoria,
    COALESCE(pr.nombre, N'Sin proveedor') AS proveedor
FROM dbo.productos p
LEFT JOIN dbo.categorias c   ON p.categoria_id = c.id
LEFT JOIN dbo.proveedores pr ON p.proveedor_id = pr.id
WHERE p.stock < 10;
GO

CREATE OR ALTER VIEW dbo.vista_movimientos_completo
AS
SELECT
    m.fecha,
    p.nombre                            AS producto,
    COALESCE(c.nombre, N'Sin categoria') AS categoria,
    m.tipo,
    m.cantidad,
    COALESCE(u.nombre, N'Sistema')      AS usuario,
    CASE WHEN m.tipo = N'entrada' THEN N'+' ELSE N'-' END AS simbolo
FROM dbo.movimientos m
INNER JOIN dbo.productos p    ON m.producto_id = p.id
LEFT JOIN dbo.categorias c    ON p.categoria_id = c.id
LEFT JOIN dbo.usuarios u      ON m.usuario_id = u.id;
GO

CREATE OR ALTER VIEW dbo.vista_analisis_proveedores
AS
SELECT
    pr.id,
    pr.nombre AS proveedor,
    ISNULL(pp.total_pedidos, 0)          AS total_pedidos,
    ISNULL(pp.total_comprado, 0)         AS total_comprado,
    ISNULL(prod.productos_suministrados, 0) AS productos_suministrados,
    dpp.precio_promedio
FROM dbo.proveedores pr
OUTER APPLY (
    SELECT COUNT(*) AS total_pedidos, SUM(total) AS total_comprado
    FROM dbo.pedidos_proveedores pp2
    WHERE pp2.proveedor_id = pr.id
) pp
OUTER APPLY (
    SELECT COUNT(*) AS productos_suministrados
    FROM dbo.productos p2
    WHERE p2.proveedor_id = pr.id
) prod
OUTER APPLY (
    SELECT AVG(dpp2.precio) AS precio_promedio
    FROM dbo.detalle_pedidos_proveedores dpp2
    INNER JOIN dbo.pedidos_proveedores pp3 ON dpp2.pedido_id = pp3.id
    WHERE pp3.proveedor_id = pr.id
) dpp;
GO

/* ============================================================
   FUNCION: reporte de ventas por periodo
   Uso: SELECT * FROM dbo.fn_reporte_ventas_periodo('2026-01-01','2026-12-31');
   ============================================================ */

CREATE OR ALTER FUNCTION dbo.fn_reporte_ventas_periodo
(
    @fecha_inicio DATE,
    @fecha_fin    DATE
)
RETURNS TABLE
AS
RETURN
(
    SELECT
        CAST(v.fecha AS DATE) AS fecha,
        SUM(v.total)          AS total_ventas,
        COUNT(v.id)           AS cantidad_ventas,
        AVG(v.total)          AS promedio_venta
    FROM dbo.ventas v
    WHERE CAST(v.fecha AS DATE) BETWEEN @fecha_inicio AND @fecha_fin
    GROUP BY CAST(v.fecha AS DATE)
);
GO

/* ============================================================
   PROCEDIMIENTOS
   ============================================================ */

CREATE OR ALTER PROCEDURE dbo.usp_reporte_ventas_periodo
    @fecha_inicio DATE,
    @fecha_fin    DATE
AS
BEGIN
    SET NOCOUNT ON;

    SELECT *
    FROM dbo.fn_reporte_ventas_periodo(@fecha_inicio, @fecha_fin)
    ORDER BY fecha;
END
GO

CREATE OR ALTER PROCEDURE dbo.usp_dashboard_metricas
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        (SELECT COUNT(*) FROM dbo.productos WHERE stock < 10) AS productos_stock_bajo,
        (SELECT ISNULL(SUM(total), 0)
         FROM dbo.ventas
         WHERE CAST(fecha AS DATE) = CAST(SYSDATETIME() AS DATE)) AS ventas_hoy,
        (SELECT COUNT(*)
         FROM dbo.ventas
         WHERE CAST(fecha AS DATE) = CAST(SYSDATETIME() AS DATE)) AS transacciones_hoy,
        (SELECT ISNULL(SUM(stock * precio), 0) FROM dbo.productos) AS valor_inventario;
END
GO

/*
   Realiza una venta de forma atomica:
   - Valida stock de todos los productos.
   - Crea la venta y sus detalles.
   - Calcula el total.
   - Descuenta el stock.

   Parametro @detalles: JSON con formato
       [{"producto_id":1,"cantidad":2},{"producto_id":5,"cantidad":1}]

   IMPORTANTE: si usas este procedimiento, NO descuentes el stock tambien
   desde la aplicacion, o se descontara dos veces.
*/

/* 16_commercial.sql agrega estas columnas. Se garantizan aqui para que el
   script funcione en una base recien creada (el README ejecuta 02 antes que 16).
   Son idempotentes: 16_commercial las omitira al encontrarlas ya creadas. */
IF COL_LENGTH(N'dbo.ventas', N'cliente_id') IS NULL
    ALTER TABLE dbo.ventas ADD cliente_id INT NULL;
GO
IF COL_LENGTH(N'dbo.ventas', N'descuento') IS NULL
    ALTER TABLE dbo.ventas ADD descuento DECIMAL(10,2) NOT NULL
        CONSTRAINT DF_ventas_descuento DEFAULT (0);
GO
IF COL_LENGTH(N'dbo.ventas', N'impuesto') IS NULL
    ALTER TABLE dbo.ventas ADD impuesto DECIMAL(10,2) NOT NULL
        CONSTRAINT DF_ventas_impuesto DEFAULT (0);
GO
IF COL_LENGTH(N'dbo.ventas', N'forma_pago') IS NULL
    ALTER TABLE dbo.ventas ADD forma_pago NVARCHAR(50) NULL;
GO
IF COL_LENGTH(N'dbo.ventas', N'notas') IS NULL
    ALTER TABLE dbo.ventas ADD notas NVARCHAR(MAX) NULL;
GO

CREATE OR ALTER PROCEDURE dbo.usp_realizar_venta
    @usuario_id INT = NULL,
    @detalles   NVARCHAR(MAX),
    @cliente_id INT = NULL,
    @descuento  DECIMAL(10,2) = 0,
    @impuesto   DECIMAL(10,2) = 0,
    @forma_pago NVARCHAR(50) = NULL,
    @notas      NVARCHAR(MAX) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        IF @detalles IS NULL
           OR ISJSON(@detalles) = 0
           OR LEFT(LTRIM(@detalles), 1) <> N'['
            THROW 50001, N'El parametro @detalles debe ser un arreglo JSON valido.', 1;

        DECLARE @Lineas TABLE (
            producto_id INT NOT NULL PRIMARY KEY,
            cantidad    INT NOT NULL
        );

        INSERT INTO @Lineas (producto_id, cantidad)
        SELECT producto_id, SUM(cantidad)
        FROM OPENJSON(@detalles)
             WITH (
                 producto_id INT '$.producto_id',
                 cantidad    INT '$.cantidad'
             )
        GROUP BY producto_id;

        IF NOT EXISTS (SELECT 1 FROM @Lineas)
            THROW 50002, N'La venta no contiene productos.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Lineas d
            LEFT JOIN dbo.productos AS p WITH (UPDLOCK, HOLDLOCK) ON p.id = d.producto_id
            WHERE p.id IS NULL
               OR d.cantidad IS NULL
               OR d.cantidad <= 0
               OR p.stock < d.cantidad
        )
            THROW 50003, N'Stock insuficiente o producto inexistente.', 1;

        BEGIN TRANSACTION;

        DECLARE @venta_id INT;

        INSERT INTO dbo.ventas
            (usuario_id, total, cliente_id, descuento, impuesto, forma_pago, notas)
        VALUES
            (@usuario_id, 0, @cliente_id, @descuento, @impuesto, @forma_pago, @notas);

        SET @venta_id = CAST(SCOPE_IDENTITY() AS INT);

        INSERT INTO dbo.detalle_ventas (venta_id, producto_id, cantidad, precio)
        SELECT @venta_id, d.producto_id, d.cantidad, p.precio
        FROM @Lineas d
        INNER JOIN dbo.productos p ON p.id = d.producto_id;

        UPDATE v
        SET total = x.total
        FROM dbo.ventas v
        CROSS APPLY (
            SELECT SUM(cantidad * precio) - @descuento + @impuesto AS total
            FROM dbo.detalle_ventas
            WHERE venta_id = @venta_id
        ) x
        WHERE v.id = @venta_id;

        UPDATE p
        SET stock = p.stock - d.cantidad
        FROM dbo.productos p
        INNER JOIN @Lineas d ON d.producto_id = p.id;

        COMMIT TRANSACTION;

        SELECT @venta_id AS venta_id;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* ============================================================
   TRIGGERS
   ============================================================ */

/* Actualiza fecha_actualizacion en productos */
CREATE OR ALTER TRIGGER dbo.trg_productos_updated_at
ON dbo.productos
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    -- Evita recursion cuando el trigger se dispara por si mismo.
    IF TRIGGER_NESTLEVEL() > 1
        RETURN;

    UPDATE p
    SET fecha_actualizacion = SYSDATETIME()
    FROM dbo.productos p
    INNER JOIN inserted i ON i.id = p.id;
END
GO

/* Auditoria de productos */
CREATE OR ALTER TRIGGER dbo.trg_auditoria_productos
ON dbo.productos
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF TRIGGER_NESTLEVEL() > 1
        RETURN;

    IF EXISTS (SELECT 1 FROM inserted) AND NOT EXISTS (SELECT 1 FROM deleted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'productos', N'INSERT', i.id, SUSER_SNAME(),
               CONCAT(N'Nombre: ', i.nombre, N' | Precio: ', i.precio, N' | Stock: ', i.stock)
        FROM inserted i;
    END
    ELSE IF EXISTS (SELECT 1 FROM inserted) AND EXISTS (SELECT 1 FROM deleted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'productos', N'UPDATE', i.id, SUSER_SNAME(),
               CONCAT(N'ANTES -> Nombre: ', d.nombre, N', Precio: ', d.precio, N', Stock: ', d.stock,
                      N' | DESPUES -> Nombre: ', i.nombre, N', Precio: ', i.precio, N', Stock: ', i.stock)
        FROM inserted i
        INNER JOIN deleted d ON i.id = d.id;
    END
    ELSE IF EXISTS (SELECT 1 FROM deleted) AND NOT EXISTS (SELECT 1 FROM inserted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'productos', N'DELETE', d.id, SUSER_SNAME(),
               CONCAT(N'Nombre: ', d.nombre, N' | Precio: ', d.precio, N' | Stock: ', d.stock)
        FROM deleted d;
    END
END
GO

/* Auditoria de ventas */
CREATE OR ALTER TRIGGER dbo.trg_auditoria_ventas
ON dbo.ventas
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF TRIGGER_NESTLEVEL() > 1
        RETURN;

    IF EXISTS (SELECT 1 FROM inserted) AND NOT EXISTS (SELECT 1 FROM deleted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'ventas', N'INSERT', i.id, SUSER_SNAME(),
               CONCAT(N'Total: ', i.total, N' | Usuario: ', ISNULL(CAST(i.usuario_id AS NVARCHAR(20)), N'Sistema'))
        FROM inserted i;
    END
    ELSE IF EXISTS (SELECT 1 FROM inserted) AND EXISTS (SELECT 1 FROM deleted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'ventas', N'UPDATE', i.id, SUSER_SNAME(),
               CONCAT(N'ANTES -> Total: ', d.total, N' | DESPUES -> Total: ', i.total)
        FROM inserted i
        INNER JOIN deleted d ON i.id = d.id;
    END
    ELSE IF EXISTS (SELECT 1 FROM deleted) AND NOT EXISTS (SELECT 1 FROM inserted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'ventas', N'DELETE', d.id, SUSER_SNAME(),
               CONCAT(N'Total: ', d.total, N' | Usuario: ', ISNULL(CAST(d.usuario_id AS NVARCHAR(20)), N'Sistema'))
        FROM deleted d;
    END
END
GO

/* Auditoria de usuarios (sin guardar el hash de password) */
CREATE OR ALTER TRIGGER dbo.trg_auditoria_usuarios
ON dbo.usuarios
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF TRIGGER_NESTLEVEL() > 1
        RETURN;

    IF EXISTS (SELECT 1 FROM inserted) AND NOT EXISTS (SELECT 1 FROM deleted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'usuarios', N'INSERT', i.id, SUSER_SNAME(),
               CONCAT(N'Nombre: ', i.nombre, N' | Email: ', i.email, N' | Activo: ', i.is_active)
        FROM inserted i;
    END
    ELSE IF EXISTS (SELECT 1 FROM inserted) AND EXISTS (SELECT 1 FROM deleted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'usuarios', N'UPDATE', i.id, SUSER_SNAME(),
               CONCAT(N'ANTES -> Nombre: ', d.nombre, N', Email: ', d.email, N', Activo: ', d.is_active,
                      N' | DESPUES -> Nombre: ', i.nombre, N', Email: ', i.email, N', Activo: ', i.is_active)
        FROM inserted i
        INNER JOIN deleted d ON i.id = d.id;
    END
    ELSE IF EXISTS (SELECT 1 FROM deleted) AND NOT EXISTS (SELECT 1 FROM inserted)
    BEGIN
        INSERT INTO dbo.auditoria (tabla_afectada, accion, id_registro, usuario_nombre, detalles)
        SELECT N'usuarios', N'DELETE', d.id, SUSER_SNAME(),
               CONCAT(N'Nombre: ', d.nombre, N' | Email: ', d.email)
        FROM deleted d;
    END
END
GO

/*
   Mantiene el stock cuando se insertan/actualizan/eliminan movimientos.
   - entrada: suma stock
   - salida : resta stock

   Nota: la aplicacion actual descuenta stock al crear una venta.
   Este trigger solo actua sobre dbo.movimientos, no sobre detalle_ventas,
   por lo que no interfiere con la logica de Ventas.
*/
CREATE OR ALTER TRIGGER dbo.trg_movimientos_stock
ON dbo.movimientos
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF TRIGGER_NESTLEVEL() > 1
        RETURN;

    -- Revertir el efecto anterior (DELETE o UPDATE)
    UPDATE p
    SET stock = p.stock - CASE WHEN d.tipo = N'entrada' THEN d.cantidad ELSE -d.cantidad END
    FROM dbo.productos p
    INNER JOIN deleted d ON d.producto_id = p.id;

    -- Aplicar el nuevo efecto (INSERT o UPDATE)
    UPDATE p
    SET stock = p.stock + CASE WHEN i.tipo = N'entrada' THEN i.cantidad ELSE -i.cantidad END
    FROM dbo.productos p
    INNER JOIN inserted i ON i.producto_id = p.id;
END
GO

/*
   ADVERTENCIA - Trigger de stock para detalle_ventas.
   La aplicacion (Ventas/application/service.py) ya descuenta el stock.
   Si habilitas este trigger, el stock se descontaria DOS VECES.
   Descomentalo solo si mueves toda la logica de stock a la base de datos.

CREATE OR ALTER TRIGGER dbo.trg_detalle_ventas_stock
ON dbo.detalle_ventas
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF TRIGGER_NESTLEVEL() > 1
        RETURN;

    UPDATE p
    SET stock = p.stock + CASE WHEN d.cantidad IS NULL THEN 0 ELSE d.cantidad END
    FROM dbo.productos p
    INNER JOIN deleted d ON d.producto_id = p.id;

    UPDATE p
    SET stock = p.stock - CASE WHEN i.cantidad IS NULL THEN 0 ELSE i.cantidad END
    FROM dbo.productos p
    INNER JOIN inserted i ON i.producto_id = p.id;
END
GO
*/
