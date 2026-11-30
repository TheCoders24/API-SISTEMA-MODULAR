/*
 ============================================================================
  TAREA 1 — Reparación idempotente del login de aplicación (SQL Server)
  Proyecto: API-SISTEMA-MODULAR
  Ejecutar como: sa (o miembro de sysadmin)
  Base de datos real del proyecto: db_sistema_inventario
 ----------------------------------------------------------------------------
  Forma de ejecución SIN hardcodear la contraseña en el repo:

    sqlcmd -S localhost,1433 -U sa -P "<SA_PASSWORD>" -C -b ^
      -v APP_DB_PASSWORD="<APP_DB_PASSWORD>" ^
      -i scripts\fix_sqlserver_login.sql

  En SSMS: consulta > Modo SQLCMD (Ctrl+Shift+M) y usa :setvar, p. ej.:
    :setvar APP_DB_PASSWORD "Inv-App_XXXXXXXXXXXXXXXX"
  La contraseña real NUNCA se guarda en este archivo.
 ============================================================================
*/

SET NOCOUNT ON;
GO

/* ---------------------------------------------------------------------------
   0. Verificación de prerrequisitos: SQL Server debe estar en Mixed Mode.
      Si SERVERPROPERTY('IsIntegratedSecurityOnly') = 1, solo funciona Windows
      Auth y CUALQUIER login SQL dará 18456 State: 9.
   --------------------------------------------------------------------------- */
SELECT
    SERVERPROPERTY('IsIntegratedSecurityOnly') AS [Solo_Windows_Auth],
    SERVERPROPERTY('ProductVersion')          AS [Version_SQLServer];
GO

/* ---------------------------------------------------------------------------
   1. Login de aplicación (server principal).
      IF NOT EXISTS => el script es idempotente: se puede ejecutar 2 veces.
      CHECK_POLICY = ON obliga a una contraseña fuerte (requisito de seguridad).
   --------------------------------------------------------------------------- */
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'inventario_app')
BEGIN
    CREATE LOGIN [inventario_app]
        WITH PASSWORD      = N'$(APP_DB_PASSWORD)',
             CHECK_POLICY  = ON,
             CHECK_EXPIRATION = OFF;
    PRINT 'Login [inventario_app] creado.';
END
ELSE
BEGIN
    -- Si ya existe, se garantiza que esté habilitado y con la contraseña vigente.
    ALTER LOGIN [inventario_app]
        WITH PASSWORD      = N'$(APP_DB_PASSWORD)',
             CHECK_POLICY  = ON,
             CHECK_EXPIRATION = OFF;
    ALTER LOGIN [inventario_app] WITH ENABLE;
    PRINT 'Login [inventario_app] existente: password resincronizada y habilitado.';
END
GO

/* ---------------------------------------------------------------------------
   2. Usuario de base de datos (database principal) mapeado al login.
      Un login SIN usuario en la BD produce 18456 State: 5.
   --------------------------------------------------------------------------- */
USE [db_sistema_inventario];
GO

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'inventario_app')
BEGIN
    CREATE USER [inventario_app] FOR LOGIN [inventario_app] WITH DEFAULT_SCHEMA = dbo;
    PRINT 'Usuario [inventario_app] creado en db_sistema_inventario.';
END
ELSE
BEGIN
    ALTER USER [inventario_app] WITH LOGIN = [inventario_app], DEFAULT_SCHEMA = dbo;
    PRINT 'Usuario [inventario_app] ya existente: mapeo verificado.';
END
GO

/* ---------------------------------------------------------------------------
   3. Permisos MÍNIMOS (principio de menor privilegio):
      - lectura/escritura de tablas
      - EXECUTE en procedures (el lifespan usa usp_cleanup_maintenance y
        el módulo de inventario usa usp_registrar_movimiento)
      NO se concede db_owner ni sysadmin.
   --------------------------------------------------------------------------- */
ALTER ROLE db_datareader ADD MEMBER [inventario_app];
ALTER ROLE db_datawriter ADD MEMBER [inventario_app];
GRANT EXECUTE ON SCHEMA::dbo TO [inventario_app];
GO

/* ---------------------------------------------------------------------------
   4. Verificación final dentro de la propia BD.
   --------------------------------------------------------------------------- */
SELECT
    sp.name        AS [Login],
    sp.is_disabled AS [Deshabilitado],
    dp.name        AS [Usuario_BD],
    dp.default_schema_name AS [Schema]
FROM sys.server_principals AS sp
LEFT JOIN sys.database_principals AS dp
       ON dp.sid = sp.sid
WHERE sp.name = N'inventario_app';
GO

PRINT 'Script finalizado. Ejecutar scripts/verify_db_connection.py para validar SELECT 1.';
GO
