<<<<<<< HEAD
CREATE TRIGGER notify_changes AFTER INSERT ON ventas
FOR EACH ROW EXECUTE FUNCTION pg_notify('data_changes', json_build_object('table', 'ventas', 'data', row_to_json(NEW)));
=======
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
        (message_id, channel, message_type, payload, priority, status,
         created_at, scheduled_for)
    SELECT
        CONCAT('ventas_', CONVERT(NVARCHAR(36), NEWID())),
        N'data_changes',
        N'ventas_insert',
        CONVERT(NVARCHAR(MAX), (
            SELECT i.* FOR JSON PATH, WITHOUT_ARRAY_WRAPPER
        )),
        0,
        N'pending',
        SYSDATETIME(),
        SYSDATETIME()
    FROM inserted AS i;
END;
GO
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
