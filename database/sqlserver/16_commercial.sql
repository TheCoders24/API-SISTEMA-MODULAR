/* Oleada 2 - Comercialización y trazabilidad */

USE [db_sistema_inventario];
GO

IF OBJECT_ID(N'dbo.clientes', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.clientes (
        id       INT IDENTITY(1,1) NOT NULL,
        nombre   NVARCHAR(200) NOT NULL,
        email    NVARCHAR(150) NULL,
        telefono NVARCHAR(30) NULL,
        direccion NVARCHAR(300) NULL,
        activo   BIT NOT NULL CONSTRAINT DF_clientes_activo DEFAULT (1),
        created_at DATETIME2(0) NOT NULL CONSTRAINT DF_clientes_created DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT PK_clientes PRIMARY KEY CLUSTERED (id)
    );
END
GO

IF COL_LENGTH(N'dbo.ventas', N'cliente_id') IS NULL
    ALTER TABLE dbo.ventas ADD cliente_id INT NULL;
GO
IF COL_LENGTH(N'dbo.ventas', N'descuento') IS NULL
    ALTER TABLE dbo.ventas ADD descuento DECIMAL(10,2) NOT NULL CONSTRAINT DF_ventas_descuento DEFAULT (0);
GO
IF COL_LENGTH(N'dbo.ventas', N'impuesto') IS NULL
    ALTER TABLE dbo.ventas ADD impuesto DECIMAL(10,2) NOT NULL CONSTRAINT DF_ventas_impuesto DEFAULT (0);
GO
IF COL_LENGTH(N'dbo.ventas', N'estado') IS NULL
    ALTER TABLE dbo.ventas ADD estado NVARCHAR(20) NOT NULL CONSTRAINT DF_ventas_estado DEFAULT (N'confirmada');
GO
IF COL_LENGTH(N'dbo.ventas', N'forma_pago') IS NULL
    ALTER TABLE dbo.ventas ADD forma_pago NVARCHAR(50) NULL;
GO
IF COL_LENGTH(N'dbo.ventas', N'notas') IS NULL
    ALTER TABLE dbo.ventas ADD notas NVARCHAR(MAX) NULL;
GO
IF COL_LENGTH(N'dbo.devoluciones', N'estado') IS NULL
    ALTER TABLE dbo.devoluciones ADD estado NVARCHAR(20) NOT NULL CONSTRAINT DF_devoluciones_estado DEFAULT (N'pendiente');
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_ventas_cliente' AND object_id = OBJECT_ID(N'dbo.ventas'))
    CREATE INDEX IX_ventas_cliente ON dbo.ventas(cliente_id);
GO

/* Anulación: restaura stock con movimientos de entrada y marca la venta. */
CREATE OR ALTER PROCEDURE dbo.usp_anular_venta
    @venta_id INT,
    @usuario_id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF NOT EXISTS (SELECT 1 FROM dbo.ventas WHERE id = @venta_id AND estado <> N'anulada')
            THROW 50030, N'Venta no encontrada o ya anulada', 1;

        INSERT INTO dbo.movimientos (producto_id, tipo, cantidad, motivo, usuario_id)
        SELECT producto_id, N'entrada', cantidad, N'Anulacion de venta', @usuario_id
        FROM dbo.detalle_ventas
        WHERE venta_id = @venta_id;

        UPDATE dbo.ventas SET estado = N'anulada' WHERE id = @venta_id;

        COMMIT TRANSACTION;
        SELECT 1 AS anulada;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* Devolución con reposición de stock. */
CREATE OR ALTER PROCEDURE dbo.usp_crear_devolucion
    @venta_id INT,
    @detalles NVARCHAR(MAX),
    @motivo NVARCHAR(500),
    @usuario_id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF ISJSON(@detalles) = 0
        THROW 50031, N'Detalles JSON inválidos', 1;

    DECLARE @Lineas TABLE (producto_id INT, cantidad INT, precio DECIMAL(10,2));
    INSERT INTO @Lineas (producto_id, cantidad, precio)
    SELECT producto_id, cantidad, precio
    FROM OPENJSON(@detalles)
    WITH (
        producto_id INT '$.producto_id',
        cantidad INT '$.cantidad',
        precio DECIMAL(10,2) '$.precio'
    );

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @devolucion_id INT;
        INSERT INTO dbo.devoluciones (venta_id, motivo, usuario_id, estado)
        VALUES (@venta_id, @motivo, @usuario_id, N'aprobada');
        SET @devolucion_id = CAST(SCOPE_IDENTITY() AS INT);

        INSERT INTO dbo.detalle_devoluciones (devolucion_id, producto_id, cantidad, precio)
        SELECT @devolucion_id, producto_id, cantidad, precio FROM @Lineas;

        INSERT INTO dbo.movimientos (producto_id, tipo, cantidad, motivo, usuario_id)
        SELECT producto_id, N'entrada', cantidad, N'Devolucion', @usuario_id FROM @Lineas;

        COMMIT TRANSACTION;
        SELECT @devolucion_id AS devolucion_id;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO
