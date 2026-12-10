/* ============================================================
   Sistema Modular de Inventario - SQL Server
   05 - Integracion: API Keys, Observabilidad y WebSocket
   ------------------------------------------------------------
   Reemplaza completamente a MongoDB y a PostgreSQL.
   Ejecutar despues de 03_seed.sql.
   ============================================================ */

USE [db_sistema_inventario];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ------------------------------------------------------------
   API Keys (antes en MongoDB)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.api_keys', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.api_keys (
        id          INT IDENTITY(1,1) NOT NULL,
        user_id     NVARCHAR(100)  NOT NULL,
        hashed_key  NVARCHAR(128)  NOT NULL,
        permissions NVARCHAR(MAX)  NOT NULL CONSTRAINT DF_api_keys_permissions DEFAULT (N'["default"]'),
        name        NVARCHAR(100)  NULL,
        description NVARCHAR(500)  NULL,
        is_active   BIT            NOT NULL CONSTRAINT DF_api_keys_is_active DEFAULT (1),
        created_at  DATETIME2(0)   NOT NULL CONSTRAINT DF_api_keys_created_at DEFAULT (SYSDATETIME()),
        expires_at  DATETIME2(0)   NOT NULL,
        last_used   DATETIME2(0)   NULL,
        CONSTRAINT PK_api_keys PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_api_keys_hashed_key UNIQUE (hashed_key)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_keys_user_id' AND object_id = OBJECT_ID(N'dbo.api_keys'))
    CREATE INDEX IX_api_keys_user_id ON dbo.api_keys(user_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_api_keys_expires_at' AND object_id = OBJECT_ID(N'dbo.api_keys'))
    CREATE INDEX IX_api_keys_expires_at ON dbo.api_keys(expires_at);
GO

/* ------------------------------------------------------------
   Logs de observabilidad (antes en MongoDB)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.observability_logs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.observability_logs (
        id        BIGINT IDENTITY(1,1) NOT NULL,
        trace_id  NVARCHAR(64)   NOT NULL,
        level     NVARCHAR(20)   NOT NULL,
        category  NVARCHAR(50)   NOT NULL,
        action    NVARCHAR(100)  NOT NULL,
        message   NVARCHAR(MAX)  NOT NULL,
        user_id   NVARCHAR(100)  NULL,
        role      NVARCHAR(50)   NULL,
        ip        NVARCHAR(45)   NULL,
        endpoint  NVARCHAR(500)  NULL,
        metadata  NVARCHAR(MAX)  NULL,
        timestamp DATETIME2(0)   NOT NULL CONSTRAINT DF_obs_logs_timestamp DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_observability_logs PRIMARY KEY CLUSTERED (id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_trace_id' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_trace_id ON dbo.observability_logs(trace_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_user_timestamp' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_user_timestamp ON dbo.observability_logs(user_id, timestamp);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_ip_timestamp' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_ip_timestamp ON dbo.observability_logs(ip, timestamp);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_category_timestamp' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_category_timestamp ON dbo.observability_logs(category, timestamp);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_level_timestamp' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_level_timestamp ON dbo.observability_logs(level, timestamp);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_obs_logs_timestamp' AND object_id = OBJECT_ID(N'dbo.observability_logs'))
    CREATE INDEX IX_obs_logs_timestamp ON dbo.observability_logs(timestamp);
GO

/* ------------------------------------------------------------
   Alertas de seguridad (antes solo en consola)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.security_alerts', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.security_alerts (
        id           BIGINT IDENTITY(1,1) NOT NULL,
        alert_type   NVARCHAR(100) NOT NULL,
        severity     NVARCHAR(20)  NOT NULL,
        description  NVARCHAR(500) NULL,
        metadata     NVARCHAR(MAX) NULL,
        is_resolved  BIT           NOT NULL CONSTRAINT DF_security_alerts_resolved DEFAULT (0),
        created_at   DATETIME2(0)  NOT NULL CONSTRAINT DF_security_alerts_created DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_security_alerts PRIMARY KEY CLUSTERED (id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_security_alerts_created' AND object_id = OBJECT_ID(N'dbo.security_alerts'))
    CREATE INDEX IX_security_alerts_created ON dbo.security_alerts(created_at);
GO

/* ------------------------------------------------------------
   WebSocket (antes en PostgreSQL)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.user_sessions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.user_sessions (
        session_id   NVARCHAR(255) NOT NULL,
        user_id      NVARCHAR(255) NOT NULL,
        username     NVARCHAR(255) NULL,
        email        NVARCHAR(255) NULL,
        role         NVARCHAR(50)  NOT NULL,
        login_time   DATETIME2(0)  NOT NULL,
        last_activity DATETIME2(0) NOT NULL,
        ip_address   NVARCHAR(45)  NULL,
        user_agent   NVARCHAR(MAX) NULL,
        is_active    BIT           NOT NULL CONSTRAINT DF_user_sessions_active DEFAULT (1),
        expires_at   DATETIME2(0)  NOT NULL,
        created_at   DATETIME2(0)  NOT NULL CONSTRAINT DF_user_sessions_created DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_user_sessions PRIMARY KEY CLUSTERED (session_id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_user_sessions_user_id' AND object_id = OBJECT_ID(N'dbo.user_sessions'))
    CREATE INDEX IX_user_sessions_user_id ON dbo.user_sessions(user_id);
GO

IF OBJECT_ID(N'dbo.connection_metrics', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.connection_metrics (
        id            BIGINT IDENTITY(1,1) NOT NULL,
        connection_id NVARCHAR(255) NULL,
        user_id       NVARCHAR(255) NULL,
        channel       NVARCHAR(255) NOT NULL,
        event_type    NVARCHAR(50)  NOT NULL,
        success       BIT           NOT NULL CONSTRAINT DF_connection_metrics_success DEFAULT (1),
        error_message NVARCHAR(MAX) NULL,
        timestamp     DATETIME2(0)  NOT NULL CONSTRAINT DF_connection_metrics_timestamp DEFAULT (SYSDATETIME()),
        duration_ms   INT           NULL,
        message_count INT           NOT NULL CONSTRAINT DF_connection_metrics_msgs DEFAULT (0),
        CONSTRAINT PK_connection_metrics PRIMARY KEY CLUSTERED (id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_connection_metrics_timestamp' AND object_id = OBJECT_ID(N'dbo.connection_metrics'))
    CREATE INDEX IX_connection_metrics_timestamp ON dbo.connection_metrics(timestamp);
GO

IF OBJECT_ID(N'dbo.message_queue', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.message_queue (
        id            BIGINT IDENTITY(1,1) NOT NULL,
        message_id    NVARCHAR(255) NOT NULL,
        channel       NVARCHAR(255) NOT NULL,
        user_id       NVARCHAR(255) NULL,
        message_type  NVARCHAR(50)  NOT NULL,
        payload       NVARCHAR(MAX) NOT NULL,
        priority      INT           NOT NULL CONSTRAINT DF_message_queue_priority DEFAULT (0),
        status        NVARCHAR(20)  NOT NULL CONSTRAINT DF_message_queue_status DEFAULT (N'pending'),
        retry_count   INT           NOT NULL CONSTRAINT DF_message_queue_retry DEFAULT (0),
        created_at    DATETIME2(0)  NOT NULL CONSTRAINT DF_message_queue_created DEFAULT (SYSDATETIME()),
        scheduled_for DATETIME2(0)  NOT NULL CONSTRAINT DF_message_queue_scheduled DEFAULT (SYSDATETIME()),
        delivered_at  DATETIME2(0)  NULL,
        expires_at    DATETIME2(0)  NULL,
        CONSTRAINT PK_message_queue PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_message_queue_message_id UNIQUE (message_id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_message_queue_status' AND object_id = OBJECT_ID(N'dbo.message_queue'))
    CREATE INDEX IX_message_queue_status ON dbo.message_queue(status);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_message_queue_channel' AND object_id = OBJECT_ID(N'dbo.message_queue'))
    CREATE INDEX IX_message_queue_channel ON dbo.message_queue(channel);
GO

IF OBJECT_ID(N'dbo.rate_limits', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.rate_limits (
        id           BIGINT IDENTITY(1,1) NOT NULL,
        identifier   NVARCHAR(255) NOT NULL,
        event_type   NVARCHAR(50)  NOT NULL,
        count        INT           NOT NULL CONSTRAINT DF_rate_limits_count DEFAULT (1),
        period_start DATETIME2(0)  NOT NULL,
        period_end   DATETIME2(0)  NOT NULL,
        created_at   DATETIME2(0)  NOT NULL CONSTRAINT DF_rate_limits_created DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_rate_limits PRIMARY KEY CLUSTERED (id)
    );
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_rate_limits_identifier' AND object_id = OBJECT_ID(N'dbo.rate_limits'))
    CREATE INDEX IX_rate_limits_identifier ON dbo.rate_limits(identifier, period_end);
GO

/* ------------------------------------------------------------
   Procedimientos de limpieza (reemplazan al TTL de MongoDB)
   ------------------------------------------------------------ */
CREATE OR ALTER PROCEDURE dbo.usp_cleanup_expired_api_keys
    @deleted_count INT OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DELETE FROM dbo.api_keys WHERE expires_at < SYSDATETIME();
    SET @deleted_count = @@ROWCOUNT;
END
GO

CREATE OR ALTER PROCEDURE dbo.usp_cleanup_old_logs
    @retention_days INT,
    @deleted_count  INT OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DELETE FROM dbo.observability_logs
    WHERE timestamp < DATEADD(DAY, -@retention_days, SYSDATETIME());
    SET @deleted_count = @@ROWCOUNT;
END
GO

/* ------------------------------------------------------------
   Vistas de observabilidad
   ------------------------------------------------------------ */
CREATE OR ALTER VIEW dbo.vista_logs_resumen
AS
SELECT
    level,
    category,
    COUNT(*) AS total,
    MIN(timestamp) AS primer_registro,
    MAX(timestamp) AS ultimo_registro
FROM dbo.observability_logs
GROUP BY level, category;
GO
