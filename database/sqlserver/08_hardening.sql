/* ============================================================
   Fase 0 - Hardening de seguridad y refresh tokens
   ============================================================ */

USE [db_sistema_inventario];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ------------------------------------------------------------
   0.1 Usuario de aplicación con privilegios mínimos
   (ejecutar como sa una sola vez)
   ------------------------------------------------------------ */
USE [master];
GO
/* La contraseña se pasa como variable: sqlcmd -v APP_DB_PASSWORD="<password>" ... */
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'inventario_app')
    CREATE LOGIN [inventario_app]
        WITH PASSWORD = N'$(APP_DB_PASSWORD)',
             CHECK_POLICY = ON,
             CHECK_EXPIRATION = OFF;
GO

USE [db_sistema_inventario];
GO
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'inventario_app')
    CREATE USER [inventario_app] FOR LOGIN [inventario_app];
GO
ALTER ROLE db_datareader ADD MEMBER [inventario_app];
ALTER ROLE db_datawriter ADD MEMBER [inventario_app];
GRANT EXECUTE ON SCHEMA::dbo TO [inventario_app];
GO

/* ------------------------------------------------------------
   0.3 Refresh tokens (hash SHA-256, rotación y logout global)
   ------------------------------------------------------------ */
USE [db_sistema_inventario];
GO
IF OBJECT_ID(N'dbo.refresh_tokens', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.refresh_tokens (
        id          BIGINT IDENTITY(1,1) NOT NULL,
        user_id     INT            NOT NULL,
        token_hash  NVARCHAR(128)  NOT NULL,
        expires_at  DATETIME2(0)   NOT NULL,
        created_at  DATETIME2(0)   NOT NULL CONSTRAINT DF_refresh_tokens_created DEFAULT (SYSDATETIME()),
        revoked_at  DATETIME2(0)   NULL,
        CONSTRAINT PK_refresh_tokens PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_refresh_tokens_hash UNIQUE (token_hash)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_refresh_tokens_user' AND object_id = OBJECT_ID(N'dbo.refresh_tokens'))
    CREATE INDEX IX_refresh_tokens_user ON dbo.refresh_tokens(user_id);
GO

/* ------------------------------------------------------------
   0.5 Limpieza programada de datos temporales
   ------------------------------------------------------------ */
CREATE OR ALTER PROCEDURE dbo.usp_cleanup_maintenance
    @retention_days INT = 90,
    @log_retention_days INT = 90
AS
BEGIN
    SET NOCOUNT ON;

    DELETE FROM dbo.refresh_tokens
    WHERE expires_at < SYSDATETIME() OR revoked_at IS NOT NULL;

    DELETE FROM dbo.token_revocations
    WHERE revoked_at < DATEADD(DAY, -30, SYSDATETIME());

    DELETE FROM dbo.rate_limits
    WHERE period_end < SYSDATETIME();

    DELETE FROM dbo.blocked_ips
    WHERE blocked_until < SYSDATETIME();

    DELETE FROM dbo.bad_attempts
    WHERE window_expires_at < SYSDATETIME();

    DELETE FROM dbo.suspicious_logs
    WHERE created_at < DATEADD(DAY, -@retention_days, SYSDATETIME());

    DELETE FROM dbo.observability_logs
    WHERE timestamp < DATEADD(DAY, -@log_retention_days, SYSDATETIME());
END
GO
