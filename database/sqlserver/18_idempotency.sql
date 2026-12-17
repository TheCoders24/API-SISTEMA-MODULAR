-- Tabla de idempotencia HTTP para POST críticos (ventas y pedidos).
-- Ejecutar una vez con un usuario con permisos DDL sobre la base de datos.
IF OBJECT_ID(N'dbo.idempotency_keys', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.idempotency_keys (
        key_hash      CHAR(64)      NOT NULL,
        method        NVARCHAR(10)  NOT NULL,
        path          NVARCHAR(255) NOT NULL,
        status_code   INT           NOT NULL,
        content_type  NVARCHAR(100) NULL,
        response_body NVARCHAR(MAX) NOT NULL,
        created_at    DATETIME2(0)  NOT NULL CONSTRAINT DF_idempotency_created DEFAULT (SYSDATETIME()),
        expires_at    DATETIME2(0)  NOT NULL,
        CONSTRAINT PK_idempotency_keys PRIMARY KEY CLUSTERED (key_hash)
    );
END
GO
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_idempotency_keys_expires_at'
      AND object_id = OBJECT_ID(N'dbo.idempotency_keys')
)
BEGIN
    CREATE INDEX IX_idempotency_keys_expires_at
        ON dbo.idempotency_keys (expires_at);
END
GO
