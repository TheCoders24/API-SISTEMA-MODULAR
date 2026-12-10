/* ============================================================
   Sistema Modular de Inventario - SQL Server
   06 - Ajustes finales: seguridad y ventas atómicas
   ============================================================ */

USE [db_sistema_inventario];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ------------------------------------------------------------
   Intentos sospechosos (antes en MongoDB)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.suspicious_logs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.suspicious_logs (
        id              BIGINT IDENTITY(1,1) NOT NULL,
        ip              NVARCHAR(45)   NOT NULL,
        route           NVARCHAR(500)  NOT NULL,
        method          NVARCHAR(20)   NOT NULL,
        pattern         NVARCHAR(100)  NOT NULL,
        payload_snippet NVARCHAR(MAX)  NULL,
        created_at      DATETIME2(0)   NOT NULL CONSTRAINT DF_suspicious_logs_created DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_suspicious_logs PRIMARY KEY CLUSTERED (id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_suspicious_logs_ip' AND object_id = OBJECT_ID(N'dbo.suspicious_logs'))
    CREATE INDEX IX_suspicious_logs_ip ON dbo.suspicious_logs(ip, created_at);
GO

/* ------------------------------------------------------------
   Eliminar venta restaurando stock (transacción única)
   ------------------------------------------------------------ */
CREATE OR ALTER PROCEDURE dbo.usp_eliminar_venta
    @venta_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @deleted BIT = 0;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF NOT EXISTS (SELECT 1 FROM dbo.ventas WHERE id = @venta_id)
        BEGIN
            SET @deleted = 0;
            COMMIT TRANSACTION;
            SELECT @deleted AS eliminada;
            RETURN;
        END

        UPDATE p
        SET stock = p.stock + dv.cantidad
        FROM dbo.productos p
        INNER JOIN dbo.detalle_ventas dv ON dv.producto_id = p.id
        WHERE dv.venta_id = @venta_id;

        DELETE FROM dbo.detalle_ventas WHERE venta_id = @venta_id;
        DELETE FROM dbo.ventas WHERE id = @venta_id;

        SET @deleted = 1;
        COMMIT TRANSACTION;
        SELECT @deleted AS eliminada;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO
