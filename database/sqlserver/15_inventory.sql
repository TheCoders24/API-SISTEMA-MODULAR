/* Oleada 1 - Inventario operativo: stock mínimo, movimientos y pedidos */

USE [db_sistema_inventario];
GO

IF COL_LENGTH(N'dbo.productos', N'stock_minimo') IS NULL
    ALTER TABLE dbo.productos ADD stock_minimo INT NOT NULL CONSTRAINT DF_productos_stock_minimo DEFAULT (10);
GO

IF COL_LENGTH(N'dbo.movimientos', N'motivo') IS NULL
    ALTER TABLE dbo.movimientos ADD motivo NVARCHAR(200) NULL;
GO

CREATE OR ALTER VIEW dbo.vista_stock_bajo
AS
SELECT
    p.id,
    p.nombre,
    p.stock,
    p.stock_minimo,
    COALESCE(c.nombre, N'Sin categoria') AS categoria,
    COALESCE(pr.nombre, N'Sin proveedor') AS proveedor
FROM dbo.productos p
LEFT JOIN dbo.categorias c ON p.categoria_id = c.id
LEFT JOIN dbo.proveedores pr ON p.proveedor_id = pr.id
WHERE p.activo = 1 AND p.stock < p.stock_minimo;
GO

/* Movimiento atómico: valida stock para salidas y actualiza el inventario. */
CREATE OR ALTER PROCEDURE dbo.usp_registrar_movimiento
    @producto_id INT,
    @tipo NVARCHAR(20),
    @cantidad INT,
    @motivo NVARCHAR(200) = NULL,
    @usuario_id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @tipo NOT IN (N'entrada', N'salida')
        THROW 50010, N'El tipo debe ser entrada o salida', 1;
    IF @cantidad IS NULL OR @cantidad <= 0
        THROW 50011, N'La cantidad debe ser mayor que cero', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF @tipo = N'salida'
        BEGIN
            DECLARE @stock_actual INT;
            SELECT @stock_actual = stock FROM dbo.productos WITH (UPDLOCK, HOLDLOCK) WHERE id = @producto_id;
            IF @stock_actual IS NULL
                THROW 50012, N'Producto no encontrado', 1;
            IF @stock_actual < @cantidad
                THROW 50013, N'Stock insuficiente', 1;
        END

        INSERT INTO dbo.movimientos (producto_id, tipo, cantidad, motivo, usuario_id)
        VALUES (@producto_id, @tipo, @cantidad, @motivo, @usuario_id);

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* Pedido a proveedor con detalle JSON. */
CREATE OR ALTER PROCEDURE dbo.usp_crear_pedido_proveedor
    @proveedor_id INT,
    @detalles NVARCHAR(MAX),
    @usuario_id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF ISJSON(@detalles) = 0
        THROW 50020, N'Detalles JSON inválidos', 1;

    DECLARE @Lineas TABLE (producto_id INT, cantidad INT, precio DECIMAL(10,2));
    INSERT INTO @Lineas (producto_id, cantidad, precio)
    SELECT producto_id, cantidad, precio
    FROM OPENJSON(@detalles)
    WITH (
        producto_id INT '$.producto_id',
        cantidad INT '$.cantidad',
        precio DECIMAL(10,2) '$.precio'
    );

    IF NOT EXISTS (SELECT 1 FROM @Lineas)
        THROW 50021, N'El pedido no contiene productos', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @pedido_id INT;
        INSERT INTO dbo.pedidos_proveedores (proveedor_id, total)
        VALUES (@proveedor_id, 0);
        SET @pedido_id = CAST(SCOPE_IDENTITY() AS INT);

        INSERT INTO dbo.detalle_pedidos_proveedores (pedido_id, producto_id, cantidad, precio)
        SELECT @pedido_id, producto_id, cantidad, precio FROM @Lineas;

        UPDATE p
        SET total = x.total
        FROM dbo.pedidos_proveedores p
        CROSS APPLY (
            SELECT SUM(cantidad * precio) AS total
            FROM dbo.detalle_pedidos_proveedores
            WHERE pedido_id = @pedido_id
        ) x
        WHERE p.id = @pedido_id;

        COMMIT TRANSACTION;
        SELECT @pedido_id AS pedido_id;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* Recepción: marca entrega y genera entradas de stock (el trigger las aplica). */
CREATE OR ALTER PROCEDURE dbo.usp_recepcionar_pedido
    @pedido_id INT,
    @usuario_id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF NOT EXISTS (SELECT 1 FROM dbo.pedidos_proveedores WHERE id = @pedido_id)
            THROW 50022, N'Pedido no encontrado', 1;

        IF EXISTS (SELECT 1 FROM dbo.pedidos_proveedores WHERE id = @pedido_id AND fecha_entrega IS NOT NULL)
            THROW 50023, N'El pedido ya fue recepcionado', 1;

        INSERT INTO dbo.movimientos (producto_id, tipo, cantidad, motivo, usuario_id)
        SELECT producto_id, N'entrada', cantidad, N'Recepcion de pedido', @usuario_id
        FROM dbo.detalle_pedidos_proveedores
        WHERE pedido_id = @pedido_id;

        UPDATE dbo.pedidos_proveedores
        SET fecha_entrega = SYSDATETIME()
        WHERE id = @pedido_id;

        COMMIT TRANSACTION;
        SELECT 1 AS recibido;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO
