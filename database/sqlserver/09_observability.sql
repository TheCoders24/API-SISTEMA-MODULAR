/* ============================================================
   Fase 2 - Columnas estructuradas de logs e índices de FK
   ============================================================ */

USE [db_sistema_inventario];
GO

/* Columnas estructuradas (el JSON metadata se conserva) */
IF COL_LENGTH(N'dbo.observability_logs', N'status_code') IS NULL
    ALTER TABLE dbo.observability_logs ADD status_code INT NULL;
GO
IF COL_LENGTH(N'dbo.observability_logs', N'duration_ms') IS NULL
    ALTER TABLE dbo.observability_logs ADD duration_ms DECIMAL(10,2) NULL;
GO
IF COL_LENGTH(N'dbo.observability_logs', N'method') IS NULL
    ALTER TABLE dbo.observability_logs ADD method NVARCHAR(20) NULL;
GO
IF COL_LENGTH(N'dbo.observability_logs', N'path') IS NULL
    ALTER TABLE dbo.observability_logs ADD path NVARCHAR(500) NULL;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_status' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_status ON dbo.observability_logs(status_code, timestamp);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_path' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_path ON dbo.observability_logs(path, timestamp);
GO

/* Índices de llaves foráneas que aún no tenían índice propio */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_detalle_devoluciones_producto' AND object_id = OBJECT_ID(N'dbo.detalle_devoluciones'))
    CREATE INDEX IX_detalle_devoluciones_producto ON dbo.detalle_devoluciones(producto_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_detalle_pedidos_producto' AND object_id = OBJECT_ID(N'dbo.detalle_pedidos_proveedores'))
    CREATE INDEX IX_detalle_pedidos_producto ON dbo.detalle_pedidos_proveedores(producto_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_devoluciones_usuario' AND object_id = OBJECT_ID(N'dbo.devoluciones'))
    CREATE INDEX IX_devoluciones_usuario ON dbo.devoluciones(usuario_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_historial_precios_usuario' AND object_id = OBJECT_ID(N'dbo.historial_precios'))
    CREATE INDEX IX_historial_precios_usuario ON dbo.historial_precios(usuario_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_movimientos_usuario' AND object_id = OBJECT_ID(N'dbo.movimientos'))
    CREATE INDEX IX_movimientos_usuario ON dbo.movimientos(usuario_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_usuarios_roles_rol' AND object_id = OBJECT_ID(N'dbo.usuarios_roles'))
    CREATE INDEX IX_usuarios_roles_rol ON dbo.usuarios_roles(rol_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_keys_user' AND object_id = OBJECT_ID(N'dbo.api_keys'))
    CREATE INDEX IX_api_keys_user ON dbo.api_keys(user_id);
GO
