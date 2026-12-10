/* Índices: quitar duplicados y los que no tenían seeks */

USE [db_sistema_inventario];
GO

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_keys_user' AND object_id = OBJECT_ID(N'dbo.api_keys'))
    DROP INDEX IX_api_keys_user ON dbo.api_keys;
GO
IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_keys_user_id' AND object_id = OBJECT_ID(N'dbo.api_keys'))
    DROP INDEX IX_api_keys_user_id ON dbo.api_keys;
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_keys_user_rec' AND object_id = OBJECT_ID(N'dbo.api_keys'))
    CREATE INDEX IX_api_keys_user_rec ON dbo.api_keys(user_id, created_at DESC, id DESC);
GO

IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_status' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    DROP INDEX IX_obs_logs_status ON dbo.observability_logs;
GO
IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_trace_id' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    DROP INDEX IX_obs_logs_trace_id ON dbo.observability_logs;
GO
IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_path' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    DROP INDEX IX_obs_logs_path ON dbo.observability_logs;
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_cover' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_cover ON dbo.observability_logs(timestamp DESC, id DESC)
        INCLUDE (level, category, action, ip, user_id, method, path, status_code);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_refresh_tokens_expires' AND object_id = OBJECT_ID(N'dbo.refresh_tokens'))
    CREATE INDEX IX_refresh_tokens_expires ON dbo.refresh_tokens(expires_at);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_rate_limits_lookup' AND object_id = OBJECT_ID(N'dbo.rate_limits'))
    CREATE INDEX IX_rate_limits_lookup ON dbo.rate_limits(identifier, event_type, created_at);
GO
