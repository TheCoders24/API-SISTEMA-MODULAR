/* ============================================================
   Sistema Modular de Inventario - SQL Server
   99 - Verificacion de la instalacion
   ============================================================ */

USE [db_sistema_inventario];
GO

/* Tablas */
SELECT
    TABLE_SCHEMA,
    TABLE_NAME
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_TYPE = 'BASE TABLE'
ORDER BY TABLE_NAME;
GO

/* Conteo de filas por tabla */
SELECT
    t.name AS tabla,
    SUM(p.rows) AS filas
FROM sys.tables t
INNER JOIN sys.partitions p
    ON t.object_id = p.object_id
   AND p.index_id IN (0, 1)
GROUP BY t.name
ORDER BY t.name;
GO

/* Triggers */
SELECT
    name,
    OBJECT_NAME(parent_id) AS tabla,
    is_disabled
FROM sys.triggers
WHERE parent_class = 1
ORDER BY tabla, name;
GO

/* Vistas, funciones y procedimientos */
SELECT
    name,
    type_desc
FROM sys.objects
WHERE type IN ('V', 'P', 'FN', 'IF', 'TF')
  AND is_ms_shipped = 0
ORDER BY type_desc, name;
GO

/* Llaves foraneas */
SELECT
    fk.name AS llave,
    OBJECT_NAME(fk.parent_object_id)     AS tabla,
    OBJECT_NAME(fk.referenced_object_id) AS tabla_referenciada
FROM sys.foreign_keys fk
ORDER BY tabla, llave;
GO

/* Indices */
SELECT
    OBJECT_NAME(i.object_id) AS tabla,
    i.name AS indice,
    i.type_desc,
    i.is_unique
FROM sys.indexes i
WHERE i.object_id IN (SELECT object_id FROM sys.tables)
  AND i.name IS NOT NULL
ORDER BY tabla, indice;
GO

/* Prueba rapida del procedimiento de venta (opcional) */
-- DECLARE @venta_id INT;
-- EXEC dbo.usp_realizar_venta
--     @usuario_id = NULL,
--     @detalles = N'[{"producto_id":1,"cantidad":1}]';
-- SELECT * FROM dbo.ventas WHERE id = @venta_id;
-- GO
