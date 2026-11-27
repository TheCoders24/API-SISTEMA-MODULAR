/* ============================================================
   Sistema Modular de Inventario - SQL Server
   00 - Creacion de la base de datos
   ------------------------------------------------------------
   Requisitos : SQL Server 2017+ (recomendado 2019/2022)
   Ejecutar   : SSMS / Azure Data Studio como sysadmin o dbcreator
   ============================================================ */

USE [master];
GO

IF DB_ID(N'db_sistema_inventario') IS NULL
BEGIN
    PRINT N'Creando base de datos db_sistema_inventario...';
    CREATE DATABASE [db_sistema_inventario];
END
ELSE
    PRINT N'La base de datos db_sistema_inventario ya existe.';
GO

USE [db_sistema_inventario];
GO

-- Recuperacion simple para desarrollo. En produccion usar FULL + backups.
ALTER DATABASE [db_sistema_inventario] SET RECOVERY SIMPLE;
GO

-- Opcional: mejora la concurrencia (lectores no bloquean escritores).
-- Requiere que no haya conexiones activas.
-- ALTER DATABASE [db_sistema_inventario] SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE;
-- GO

/* ------------------------------------------------------------
   Usuario de aplicacion (opcional, recomendado en produccion).
   No usar 'sa' para la API: crear un login con privilegios minimos.
   Cambia la contrasena antes de ejecutar.
   ------------------------------------------------------------
USE [master];
GO
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'inventario_app')
    CREATE LOGIN [inventario_app]
        WITH PASSWORD = N'CambiaEstaClave!2026',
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
*/
