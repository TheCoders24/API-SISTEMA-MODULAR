/* Oleada 3 - Escala: SKU, imágenes, lotes, caducidades y almacenes */

USE [db_sistema_inventario];
GO
SET QUOTED_IDENTIFIER ON;
GO

IF COL_LENGTH(N'dbo.productos', N'sku') IS NULL
    ALTER TABLE dbo.productos ADD sku NVARCHAR(50) NULL;
GO
IF COL_LENGTH(N'dbo.productos', N'imagen_url') IS NULL
    ALTER TABLE dbo.productos ADD imagen_url NVARCHAR(500) NULL;
GO
IF COL_LENGTH(N'dbo.productos', N'lote') IS NULL
    ALTER TABLE dbo.productos ADD lote NVARCHAR(100) NULL;
GO
IF COL_LENGTH(N'dbo.productos', N'fecha_caducidad') IS NULL
    ALTER TABLE dbo.productos ADD fecha_caducidad DATE NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_productos_sku' AND object_id = OBJECT_ID(N'dbo.productos'))
    CREATE UNIQUE INDEX IX_productos_sku ON dbo.productos(sku) WHERE sku IS NOT NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_productos_caducidad' AND object_id = OBJECT_ID(N'dbo.productos'))
    CREATE INDEX IX_productos_caducidad ON dbo.productos(fecha_caducidad) WHERE fecha_caducidad IS NOT NULL;
GO

IF OBJECT_ID(N'dbo.almacenes', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.almacenes (
        id       INT IDENTITY(1,1) NOT NULL,
        nombre   NVARCHAR(100) NOT NULL,
        direccion NVARCHAR(300) NULL,
        activo   BIT NOT NULL CONSTRAINT DF_almacenes_activo DEFAULT (1),
        CONSTRAINT PK_almacenes PRIMARY KEY CLUSTERED (id)
    );
END
GO

IF NOT EXISTS (SELECT 1 FROM dbo.almacenes WHERE nombre = N'Principal')
    INSERT INTO dbo.almacenes (nombre, direccion) VALUES (N'Principal', N'Almacén central');
GO

IF OBJECT_ID(N'dbo.producto_almacen', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.producto_almacen (
        producto_id INT NOT NULL,
        almacen_id INT NOT NULL,
        stock INT NOT NULL CONSTRAINT DF_producto_almacen_stock DEFAULT (0),
        CONSTRAINT PK_producto_almacen PRIMARY KEY CLUSTERED (producto_id, almacen_id),
        CONSTRAINT FK_producto_almacen_producto FOREIGN KEY (producto_id)
            REFERENCES dbo.productos(id) ON DELETE CASCADE,
        CONSTRAINT FK_producto_almacen_almacen FOREIGN KEY (almacen_id)
            REFERENCES dbo.almacenes(id) ON DELETE CASCADE
    );
END
GO

/* Sincronizar almacén principal con el stock global de los productos activos. */
INSERT INTO dbo.producto_almacen (producto_id, almacen_id, stock)
SELECT p.id, 1, p.stock
FROM dbo.productos p
WHERE p.activo = 1
  AND NOT EXISTS (
      SELECT 1 FROM dbo.producto_almacen pa
      WHERE pa.producto_id = p.id AND pa.almacen_id = 1
  );
GO
