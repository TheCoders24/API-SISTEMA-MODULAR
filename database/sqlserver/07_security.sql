/* ============================================================
   Sistema Modular de Inventario - SQL Server
   07 - Revocación de tokens JWT (logout / refresh)
   ============================================================ */

USE [db_sistema_inventario];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

IF OBJECT_ID(N'dbo.token_revocations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.token_revocations (
        jti         NVARCHAR(64)  NOT NULL,
        revoked_at  DATETIME2(0)  NOT NULL CONSTRAINT DF_token_revocations_fecha DEFAULT (SYSDATETIME()),
        motivo      NVARCHAR(100) NULL,
        CONSTRAINT PK_token_revocations PRIMARY KEY CLUSTERED (jti)
    );
END
GO

CREATE OR ALTER PROCEDURE dbo.usp_revoke_token
    @jti    NVARCHAR(64),
    @motivo NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM dbo.token_revocations WHERE jti = @jti)
        INSERT INTO dbo.token_revocations (jti, motivo)
        VALUES (@jti, @motivo);
END
GO

/* Limpieza de revocaciones con más de 30 días (se ejecuta con la de logs). */
CREATE OR ALTER PROCEDURE dbo.usp_cleanup_revoked_tokens
    @deleted_count INT OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DELETE FROM dbo.token_revocations
    WHERE revoked_at < DATEADD(DAY, -30, SYSDATETIME());
    SET @deleted_count = @@ROWCOUNT;
END
GO
