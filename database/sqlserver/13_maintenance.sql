/* Mantenimiento: limpieza completa y permisos de monitoring ámbito-BD */

USE [db_sistema_inventario];
GO

CREATE OR ALTER PROCEDURE dbo.usp_cleanup_maintenance
    @retention_days INT = 90,
    @log_retention_days INT = 90
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DELETE FROM dbo.refresh_tokens
        WHERE expires_at < SYSUTCDATETIME() OR revoked_at IS NOT NULL;

        DELETE FROM dbo.token_revocations
        WHERE revoked_at < DATEADD(DAY, -30, SYSUTCDATETIME());

        DELETE FROM dbo.rate_limits
        WHERE period_end < SYSUTCDATETIME();

        DELETE FROM dbo.blocked_ips
        WHERE blocked_until < SYSUTCDATETIME();

        DELETE FROM dbo.bad_attempts
        WHERE window_expires_at < SYSUTCDATETIME();

        DELETE FROM dbo.suspicious_logs
        WHERE created_at < DATEADD(DAY, -@retention_days, SYSUTCDATETIME());

        DELETE FROM dbo.observability_logs
        WHERE timestamp < DATEADD(DAY, -@log_retention_days, SYSUTCDATETIME());

        DELETE FROM dbo.auditoria
        WHERE fecha < DATEADD(DAY, -@retention_days * 2, SYSUTCDATETIME());

        DELETE FROM dbo.api_key_usage
        WHERE created_at < DATEADD(DAY, -@retention_days, SYSUTCDATETIME());

        DELETE FROM dbo.security_alerts
        WHERE is_resolved = 1
          AND created_at < DATEADD(DAY, -@retention_days, SYSUTCDATETIME());

        DELETE FROM dbo.connection_metrics
        WHERE timestamp < DATEADD(DAY, -7, SYSUTCDATETIME());

        DELETE FROM dbo.message_queue
        WHERE status IN (N'delivered', N'failed')
          AND created_at < DATEADD(DAY, -7, SYSUTCDATETIME());

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* Permisos de monitoring: quitar el permiso de servidor y dejar solo BD. */
USE [master];
GO
REVOKE VIEW SERVER PERFORMANCE STATE FROM [inventario_app];
GO
USE [db_sistema_inventario];
GO
GRANT VIEW DATABASE PERFORMANCE STATE TO [inventario_app];
GO

/* Job de SQL Agent horario (si el servicio está disponible). */
DECLARE @jobId BINARY(16);
IF NOT EXISTS (SELECT 1 FROM msdb.dbo.sysjobs WHERE name = N'Inventario_Cleanup')
BEGIN
    EXEC msdb.dbo.sp_add_job
        @job_name = N'Inventario_Cleanup',
        @enabled = 1,
        @description = N'Limpieza horaria de tablas temporales y logs',
        @job_id = @jobId OUTPUT;

    EXEC msdb.dbo.sp_add_jobstep
        @job_id = @jobId,
        @step_name = N'Ejecutar usp_cleanup_maintenance',
        @subsystem = N'TSQL',
        @command = N'EXEC dbo.usp_cleanup_maintenance @retention_days = 90, @log_retention_days = 90;',
        @database_name = N'db_sistema_inventario';

    EXEC msdb.dbo.sp_add_schedule
        @schedule_name = N'CadaHora',
        @freq_type = 4,
        @freq_interval = 1,
        @freq_subday_type = 8,
        @freq_subday_interval = 1,
        @active_start_time = 0;

    EXEC msdb.dbo.sp_attach_schedule
        @job_id = @jobId,
        @schedule_name = N'CadaHora';

    EXEC msdb.dbo.sp_add_jobserver
        @job_id = @jobId,
        @server_name = N'(LOCAL)';
END
GO
