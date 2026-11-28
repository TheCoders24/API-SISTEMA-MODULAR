/* Fase 4 - Auditoría de uso de API Keys */

USE [db_sistema_inventario];
GO

IF OBJECT_ID(N'dbo.api_key_usage', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.api_key_usage (
        id          BIGINT IDENTITY(1,1) NOT NULL,
        key_id      INT           NOT NULL,
        user_id     NVARCHAR(100) NULL,
        endpoint    NVARCHAR(300) NULL,
        status_code INT           NULL,
        created_at  DATETIME2(0)  NOT NULL CONSTRAINT DF_api_key_usage_created DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_api_key_usage PRIMARY KEY CLUSTERED (id)
    );
END
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_key_usage_key' AND object_id = OBJECT_ID(N'dbo.api_key_usage'))
    CREATE INDEX IX_api_key_usage_key ON dbo.api_key_usage(key_id, created_at);
GO
