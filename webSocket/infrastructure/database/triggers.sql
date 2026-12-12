-- Equivalente en SQL Server del antiguo trigger de notificación:
-- publica los cambios de dbo.ventas en dbo.message_queue (canal data_changes).
USE [db_sistema_inventario];
GO

CREATE OR ALTER TRIGGER dbo.trg_ventas_data_changes
ON dbo.ventas
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.message_queue
        (message_id, event_id, aggregate_type, aggregate_id, schema_version,
         idempotency_key, channel, message_type, payload, priority, status,
         created_at, scheduled_for)
    SELECT
        CONCAT(N'ventas_', CONVERT(NVARCHAR(36), NEWID())),
        CONCAT(N'venta_', CONVERT(NVARCHAR(100), i.id)),
        N'venta',
        CONVERT(NVARCHAR(100), i.id),
        1,
        CONCAT(N'venta:created:', CONVERT(NVARCHAR(100), i.id)),
        N'data_changes',
        N'ventas_insert',
        CONVERT(NVARCHAR(MAX), (
            SELECT
                CONCAT(N'venta:created:', CONVERT(NVARCHAR(100), i.id)) AS idempotency_key,
                N'ventas_insert' AS event_type,
                N'venta' AS aggregate_type,
                CONVERT(NVARCHAR(100), i.id) AS aggregate_id,
                1 AS schema_version,
                SYSUTCDATETIME() AS occurred_at,
                i.id, i.total, i.fecha, i.usuario_id, i.estado
            FOR JSON PATH, WITHOUT_ARRAY_WRAPPER
        )),
        0,
        N'pending',
        SYSUTCDATETIME(),
        SYSUTCDATETIME()
    FROM inserted AS i
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.message_queue mq
        WHERE mq.idempotency_key = CONCAT(N'venta:created:', CONVERT(NVARCHAR(100), i.id))
    );
END;
GO
