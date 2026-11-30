/* ============================================================
   TAREA 5 — Tabla para reportes generados (idempotente)
   ============================================================ */
USE [db_sistema_inventario];
GO

IF OBJECT_ID(N'dbo.reportes_generados', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.reportes_generados (
        id             INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        nombre         NVARCHAR(100) NOT NULL,
        tipo           NVARCHAR(20)  NOT NULL,
        descripcion    NVARCHAR(500) NULL,
        estado         NVARCHAR(20)  NOT NULL DEFAULT(N'Completado'),
        fecha_creacion DATETIME2(0)  NOT NULL DEFAULT(SYSUTCDATETIME())
    );
    PRINT 'Tabla dbo.reportes_generados creada.';
END
ELSE
BEGIN
    PRINT 'Tabla dbo.reportes_generados ya existe.';
END
GO
