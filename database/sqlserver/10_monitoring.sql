/* Permiso necesario para las DMVs de /monitoring.
   Se ejecuta como sa; es server-scoped. */

USE [master];
GO

GRANT VIEW SERVER PERFORMANCE STATE TO [inventario_app];
GO
