/* Borrado lógico de productos: evita destruir el historial de ventas */

USE [db_sistema_inventario];
GO

IF COL_LENGTH(N'dbo.productos', N'activo') IS NULL
    ALTER TABLE dbo.productos ADD activo BIT NOT NULL CONSTRAINT DF_productos_activo DEFAULT (1);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_productos_activo' AND object_id = OBJECT_ID(N'dbo.productos'))
    CREATE INDEX IX_productos_activo ON dbo.productos(activo, id);
GO
