/*
    25_ws_optimizations.sql
    Índices para optimizar el drenaje de message_queue por el worker WS.
*/

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_message_queue_pending_schedule'
      AND object_id = OBJECT_ID(N'dbo.message_queue')
)
BEGIN
    CREATE INDEX IX_message_queue_pending_schedule
        ON dbo.message_queue(status, scheduled_for, priority DESC, created_at ASC)
        INCLUDE (message_id, channel, payload);
END
GO