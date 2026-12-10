/* ============================================================
   Sistema Modular de Inventario - SQL Server
   03 - Datos iniciales (idempotente)
   ------------------------------------------------------------
   Ejecutar despues de 02_programmability.sql.
   No crea usuarios con contrasena: usa /auth/register para el
   primer administrador y luego asigna el rol con dbo.usuarios_roles.
   ============================================================ */

USE [db_sistema_inventario];
GO
SET NOCOUNT ON;
GO

/* ------------------------------------------------------------
   Roles
   ------------------------------------------------------------ */
IF NOT EXISTS (SELECT 1 FROM dbo.roles WHERE nombre = N'admin')
    INSERT INTO dbo.roles (nombre, descripcion)
    VALUES (N'admin', N'Administrador completo del sistema');

IF NOT EXISTS (SELECT 1 FROM dbo.roles WHERE nombre = N'vendedor')
    INSERT INTO dbo.roles (nombre, descripcion)
    VALUES (N'vendedor', N'Puede realizar ventas y consultar reportes');

IF NOT EXISTS (SELECT 1 FROM dbo.roles WHERE nombre = N'inventario')
    INSERT INTO dbo.roles (nombre, descripcion)
    VALUES (N'inventario', N'Gestiona productos, categorias y proveedores');
GO

/* ------------------------------------------------------------
   Categorias
   ------------------------------------------------------------ */
IF NOT EXISTS (SELECT 1 FROM dbo.categorias WHERE nombre = N'Electrónica')
    INSERT INTO dbo.categorias (nombre) VALUES (N'Electrónica');
IF NOT EXISTS (SELECT 1 FROM dbo.categorias WHERE nombre = N'Ropa')
    INSERT INTO dbo.categorias (nombre) VALUES (N'Ropa');
IF NOT EXISTS (SELECT 1 FROM dbo.categorias WHERE nombre = N'Alimentos')
    INSERT INTO dbo.categorias (nombre) VALUES (N'Alimentos');
IF NOT EXISTS (SELECT 1 FROM dbo.categorias WHERE nombre = N'Muebles')
    INSERT INTO dbo.categorias (nombre) VALUES (N'Muebles');
IF NOT EXISTS (SELECT 1 FROM dbo.categorias WHERE nombre = N'Libros')
    INSERT INTO dbo.categorias (nombre) VALUES (N'Libros');
GO

/* ------------------------------------------------------------
   Proveedores de ejemplo
   ------------------------------------------------------------ */
IF NOT EXISTS (SELECT 1 FROM dbo.proveedores WHERE nombre = N'Distribuidora del Norte')
    INSERT INTO dbo.proveedores (nombre, contacto, telefono, email)
    VALUES (N'Distribuidora del Norte', N'Laura Méndez', N'81-1234-5678', N'contacto@delnorte.example');

IF NOT EXISTS (SELECT 1 FROM dbo.proveedores WHERE nombre = N'Textiles del Valle')
    INSERT INTO dbo.proveedores (nombre, contacto, telefono, email)
    VALUES (N'Textiles del Valle', N'Carlos Ruiz', N'33-8765-4321', N'ventas@textilesvalle.example');

IF NOT EXISTS (SELECT 1 FROM dbo.proveedores WHERE nombre = N'Alimentos Centrales')
    INSERT INTO dbo.proveedores (nombre, contacto, telefono, email)
    VALUES (N'Alimentos Centrales', N'Ana Torres', N'55-2468-1357', N'pedidos@centrales.example');
GO

/* ------------------------------------------------------------
   Productos de ejemplo
   ------------------------------------------------------------ */
IF NOT EXISTS (SELECT 1 FROM dbo.productos WHERE nombre = N'Laptop 14"')
    INSERT INTO dbo.productos (nombre, descripcion, precio, stock, categoria_id, proveedor_id)
    SELECT N'Laptop 14"', N'Laptop de 14 pulgadas, 16 GB RAM, 512 GB SSD', 15999.00, 12,
           (SELECT id FROM dbo.categorias WHERE nombre = N'Electrónica'),
           (SELECT id FROM dbo.proveedores WHERE nombre = N'Distribuidora del Norte');

IF NOT EXISTS (SELECT 1 FROM dbo.productos WHERE nombre = N'Mouse inalámbrico')
    INSERT INTO dbo.productos (nombre, descripcion, precio, stock, categoria_id, proveedor_id)
    SELECT N'Mouse inalámbrico', N'Mouse ergonómico con receptor USB', 349.90, 40,
           (SELECT id FROM dbo.categorias WHERE nombre = N'Electrónica'),
           (SELECT id FROM dbo.proveedores WHERE nombre = N'Distribuidora del Norte');

IF NOT EXISTS (SELECT 1 FROM dbo.productos WHERE nombre = N'Camiseta de algodón')
    INSERT INTO dbo.productos (nombre, descripcion, precio, stock, categoria_id, proveedor_id)
    SELECT N'Camiseta de algodón', N'Camiseta 100% algodón, talla M', 249.00, 75,
           (SELECT id FROM dbo.categorias WHERE nombre = N'Ropa'),
           (SELECT id FROM dbo.proveedores WHERE nombre = N'Textiles del Valle');

IF NOT EXISTS (SELECT 1 FROM dbo.productos WHERE nombre = N'Café molido 1 kg')
    INSERT INTO dbo.productos (nombre, descripcion, precio, stock, categoria_id, proveedor_id)
    SELECT N'Café molido 1 kg', N'Café de altura tostado y molido', 189.50, 30,
           (SELECT id FROM dbo.categorias WHERE nombre = N'Alimentos'),
           (SELECT id FROM dbo.proveedores WHERE nombre = N'Alimentos Centrales');

IF NOT EXISTS (SELECT 1 FROM dbo.productos WHERE nombre = N'Silla de oficina')
    INSERT INTO dbo.productos (nombre, descripcion, precio, stock, categoria_id, proveedor_id)
    SELECT N'Silla de oficina', N'Silla ergonómica con soporte lumbar', 2899.00, 8,
           (SELECT id FROM dbo.categorias WHERE nombre = N'Muebles'),
           (SELECT id FROM dbo.proveedores WHERE nombre = N'Distribuidora del Norte');

IF NOT EXISTS (SELECT 1 FROM dbo.productos WHERE nombre = N'Libro de programación')
    INSERT INTO dbo.productos (nombre, descripcion, precio, stock, categoria_id, proveedor_id)
    SELECT N'Libro de programación', N'Guía práctica de desarrollo de software', 599.00, 15,
           (SELECT id FROM dbo.categorias WHERE nombre = N'Libros'),
           NULL;
GO

/* ------------------------------------------------------------
   Configuraciones del sistema
   ------------------------------------------------------------ */
IF NOT EXISTS (SELECT 1 FROM dbo.configuraciones WHERE clave = N'stock_minimo')
    INSERT INTO dbo.configuraciones (clave, valor, descripcion)
    VALUES (N'stock_minimo', N'10', N'Umbral para alertas de stock bajo');

IF NOT EXISTS (SELECT 1 FROM dbo.configuraciones WHERE clave = N'moneda')
    INSERT INTO dbo.configuraciones (clave, valor, descripcion)
    VALUES (N'moneda', N'MXN', N'Moneda usada en la interfaz');

IF NOT EXISTS (SELECT 1 FROM dbo.configuraciones WHERE clave = N'nombre_empresa')
    INSERT INTO dbo.configuraciones (clave, valor, descripcion)
    VALUES (N'nombre_empresa', N'Sistema Modular de Inventario', N'Nombre mostrado en reportes');
GO
