/* ============================================================
   Sistema Modular de Inventario - SQL Server
   01 - Esquema de tablas, llaves y restricciones
   ------------------------------------------------------------
   Ejecutar despues de 00_create_database.sql
   ============================================================ */

USE [db_sistema_inventario];
GO
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ------------------------------------------------------------
   Roles
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.roles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.roles (
        id          INT IDENTITY(1,1) NOT NULL,
        nombre      NVARCHAR(50)  NOT NULL,
        descripcion NVARCHAR(255) NULL,
        CONSTRAINT PK_roles PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_roles_nombre UNIQUE (nombre)
    );
END
GO

/* ------------------------------------------------------------
   Usuarios
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.usuarios', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.usuarios (
        id             INT IDENTITY(1,1) NOT NULL,
        nombre         NVARCHAR(100) NOT NULL,
        email          NVARCHAR(150) NOT NULL,
        password       NVARCHAR(512) NOT NULL,
        is_active      BIT           NOT NULL CONSTRAINT DF_usuarios_is_active DEFAULT (1),
        fecha_registro DATETIME2(0)  NOT NULL CONSTRAINT DF_usuarios_fecha_registro DEFAULT (SYSDATETIME()),
        ultimo_login   DATETIME2(0)  NULL,
        CONSTRAINT PK_usuarios PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_usuarios_email UNIQUE (email)
    );
END
GO

/* ------------------------------------------------------------
   Categorias
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.categorias', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.categorias (
        id     INT IDENTITY(1,1) NOT NULL,
        nombre NVARCHAR(100) NOT NULL,
        CONSTRAINT PK_categorias PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_categorias_nombre UNIQUE (nombre)
    );
END
GO

/* ------------------------------------------------------------
   Proveedores
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.proveedores', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.proveedores (
        id       INT IDENTITY(1,1) NOT NULL,
        nombre   NVARCHAR(100) NOT NULL,
        contacto NVARCHAR(100) NULL,
        telefono NVARCHAR(30)  NULL,
        email    NVARCHAR(100) NULL,
        CONSTRAINT PK_proveedores PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_proveedores_nombre UNIQUE (nombre)
    );
END
GO

/* ------------------------------------------------------------
   Productos
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.productos', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.productos (
        id                  INT IDENTITY(1,1) NOT NULL,
        nombre              NVARCHAR(100)  NOT NULL,
        descripcion         NVARCHAR(MAX)  NULL,
        precio              DECIMAL(10,2)  NOT NULL,
        stock               INT            NOT NULL,
        categoria_id        INT            NULL,
        proveedor_id        INT            NULL,
        fecha_creacion      DATETIME2(0)   NOT NULL CONSTRAINT DF_productos_fecha_creacion DEFAULT (SYSDATETIME()),
        fecha_actualizacion DATETIME2(0)   NOT NULL CONSTRAINT DF_productos_fecha_actualizacion DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_productos PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_productos_precio CHECK (precio >= 0),
        CONSTRAINT CK_productos_stock CHECK (stock >= 0),
        CONSTRAINT FK_productos_categorias FOREIGN KEY (categoria_id)
            REFERENCES dbo.categorias(id) ON DELETE SET NULL,
        CONSTRAINT FK_productos_proveedores FOREIGN KEY (proveedor_id)
            REFERENCES dbo.proveedores(id) ON DELETE SET NULL
    );
END
GO

/* ------------------------------------------------------------
   Ventas
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.ventas', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ventas (
        id         INT IDENTITY(1,1) NOT NULL,
        fecha      DATETIME2(0)  NOT NULL CONSTRAINT DF_ventas_fecha DEFAULT (SYSDATETIME()),
        total      DECIMAL(10,2) NOT NULL,
        usuario_id INT           NULL,
        CONSTRAINT PK_ventas PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_ventas_total CHECK (total >= 0),
        CONSTRAINT FK_ventas_usuarios FOREIGN KEY (usuario_id)
            REFERENCES dbo.usuarios(id) ON DELETE SET NULL
    );
END
GO

/* ------------------------------------------------------------
   Detalle de ventas
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.detalle_ventas', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.detalle_ventas (
        id          INT IDENTITY(1,1) NOT NULL,
        venta_id    INT           NOT NULL,
        producto_id INT           NOT NULL,
        cantidad    INT           NOT NULL,
        precio      DECIMAL(10,2) NOT NULL,
        CONSTRAINT PK_detalle_ventas PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_detalle_ventas_cantidad CHECK (cantidad > 0),
        CONSTRAINT CK_detalle_ventas_precio CHECK (precio >= 0),
        CONSTRAINT FK_detalle_ventas_ventas FOREIGN KEY (venta_id)
            REFERENCES dbo.ventas(id) ON DELETE CASCADE,
        CONSTRAINT FK_detalle_ventas_productos FOREIGN KEY (producto_id)
            REFERENCES dbo.productos(id) ON DELETE CASCADE
    );
END
GO

/* ------------------------------------------------------------
   Movimientos de inventario
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.movimientos', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.movimientos (
        id          INT IDENTITY(1,1) NOT NULL,
        producto_id INT          NOT NULL,
        tipo        NVARCHAR(20) NOT NULL,
        cantidad    INT          NOT NULL,
        fecha       DATETIME2(0) NOT NULL CONSTRAINT DF_movimientos_fecha DEFAULT (SYSDATETIME()),
        usuario_id  INT          NULL,
        CONSTRAINT PK_movimientos PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_movimientos_tipo CHECK (tipo IN (N'entrada', N'salida')),
        CONSTRAINT CK_movimientos_cantidad CHECK (cantidad > 0),
        CONSTRAINT FK_movimientos_productos FOREIGN KEY (producto_id)
            REFERENCES dbo.productos(id) ON DELETE CASCADE,
        CONSTRAINT FK_movimientos_usuarios FOREIGN KEY (usuario_id)
            REFERENCES dbo.usuarios(id) ON DELETE SET NULL
    );
END
GO

/* ------------------------------------------------------------
   Pedidos a proveedores
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.pedidos_proveedores', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.pedidos_proveedores (
        id            INT IDENTITY(1,1) NOT NULL,
        proveedor_id  INT           NOT NULL,
        fecha_pedido  DATETIME2(0)  NOT NULL CONSTRAINT DF_pedidos_proveedores_fecha_pedido DEFAULT (SYSDATETIME()),
        fecha_entrega DATETIME2(0)  NULL,
        total         DECIMAL(10,2) NOT NULL,
        CONSTRAINT PK_pedidos_proveedores PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_pedidos_proveedores_total CHECK (total >= 0),
        CONSTRAINT FK_pedidos_proveedores_proveedores FOREIGN KEY (proveedor_id)
            REFERENCES dbo.proveedores(id) ON DELETE CASCADE
    );
END
GO

IF OBJECT_ID(N'dbo.detalle_pedidos_proveedores', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.detalle_pedidos_proveedores (
        id          INT IDENTITY(1,1) NOT NULL,
        pedido_id   INT           NOT NULL,
        producto_id INT           NOT NULL,
        cantidad    INT           NOT NULL,
        precio      DECIMAL(10,2) NOT NULL,
        CONSTRAINT PK_detalle_pedidos_proveedores PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_detalle_pedidos_cantidad CHECK (cantidad > 0),
        CONSTRAINT CK_detalle_pedidos_precio CHECK (precio >= 0),
        CONSTRAINT FK_detalle_pedidos_pedidos FOREIGN KEY (pedido_id)
            REFERENCES dbo.pedidos_proveedores(id) ON DELETE CASCADE,
        CONSTRAINT FK_detalle_pedidos_productos FOREIGN KEY (producto_id)
            REFERENCES dbo.productos(id) ON DELETE CASCADE
    );
END
GO

/* ------------------------------------------------------------
   Devoluciones
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.devoluciones', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.devoluciones (
        id         INT IDENTITY(1,1) NOT NULL,
        venta_id   INT           NOT NULL,
        fecha      DATETIME2(0)  NOT NULL CONSTRAINT DF_devoluciones_fecha DEFAULT (SYSDATETIME()),
        motivo     NVARCHAR(MAX) NULL,
        usuario_id INT           NULL,
        CONSTRAINT PK_devoluciones PRIMARY KEY CLUSTERED (id),
        CONSTRAINT FK_devoluciones_ventas FOREIGN KEY (venta_id)
            REFERENCES dbo.ventas(id) ON DELETE CASCADE,
        CONSTRAINT FK_devoluciones_usuarios FOREIGN KEY (usuario_id)
            REFERENCES dbo.usuarios(id) ON DELETE SET NULL
    );
END
GO

IF OBJECT_ID(N'dbo.detalle_devoluciones', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.detalle_devoluciones (
        id            INT IDENTITY(1,1) NOT NULL,
        devolucion_id INT           NOT NULL,
        producto_id   INT           NOT NULL,
        cantidad      INT           NOT NULL,
        precio        DECIMAL(10,2) NOT NULL,
        CONSTRAINT PK_detalle_devoluciones PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_detalle_devoluciones_cantidad CHECK (cantidad > 0),
        CONSTRAINT CK_detalle_devoluciones_precio CHECK (precio >= 0),
        CONSTRAINT FK_detalle_devoluciones_devoluciones FOREIGN KEY (devolucion_id)
            REFERENCES dbo.devoluciones(id) ON DELETE CASCADE,
        CONSTRAINT FK_detalle_devoluciones_productos FOREIGN KEY (producto_id)
            REFERENCES dbo.productos(id) ON DELETE CASCADE
    );
END
GO

/* ------------------------------------------------------------
   Historial de precios
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.historial_precios', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.historial_precios (
        id             INT IDENTITY(1,1) NOT NULL,
        producto_id    INT           NOT NULL,
        precio_anterior DECIMAL(10,2) NOT NULL,
        precio_nuevo    DECIMAL(10,2) NOT NULL,
        fecha_cambio   DATETIME2(0)  NOT NULL CONSTRAINT DF_historial_precios_fecha DEFAULT (SYSDATETIME()),
        usuario_id     INT           NULL,
        CONSTRAINT PK_historial_precios PRIMARY KEY CLUSTERED (id),
        CONSTRAINT FK_historial_precios_productos FOREIGN KEY (producto_id)
            REFERENCES dbo.productos(id) ON DELETE CASCADE,
        CONSTRAINT FK_historial_precios_usuarios FOREIGN KEY (usuario_id)
            REFERENCES dbo.usuarios(id) ON DELETE SET NULL
    );
END
GO

/* ------------------------------------------------------------
   Sesiones
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.sesiones', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.sesiones (
        id           INT IDENTITY(1,1) NOT NULL,
        usuario_id   INT           NOT NULL,
        token        NVARCHAR(512) NOT NULL,
        fecha_inicio DATETIME2(0)  NOT NULL CONSTRAINT DF_sesiones_fecha_inicio DEFAULT (SYSDATETIME()),
        fecha_fin    DATETIME2(0)  NULL,
        activa       BIT           NOT NULL CONSTRAINT DF_sesiones_activa DEFAULT (1),
        CONSTRAINT PK_sesiones PRIMARY KEY CLUSTERED (id),
        CONSTRAINT FK_sesiones_usuarios FOREIGN KEY (usuario_id)
            REFERENCES dbo.usuarios(id) ON DELETE CASCADE
    );
END
GO

/* ------------------------------------------------------------
   Auditoria
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.auditoria', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.auditoria (
        id              INT IDENTITY(1,1) NOT NULL,
        tabla_afectada  NVARCHAR(100) NOT NULL,
        accion          NVARCHAR(20)  NOT NULL,
        id_registro     INT           NOT NULL,
        usuario_nombre  NVARCHAR(128) NULL,
        fecha           DATETIME2(0)  NOT NULL CONSTRAINT DF_auditoria_fecha DEFAULT (SYSDATETIME()),
        detalles        NVARCHAR(MAX) NULL,
        CONSTRAINT PK_auditoria PRIMARY KEY CLUSTERED (id),
        CONSTRAINT CK_auditoria_accion CHECK (accion IN (N'INSERT', N'UPDATE', N'DELETE'))
    );
END
GO

/* ------------------------------------------------------------
   Configuraciones
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.configuraciones', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.configuraciones (
        id          INT IDENTITY(1,1) NOT NULL,
        clave       NVARCHAR(100) NOT NULL,
        valor       NVARCHAR(MAX) NOT NULL,
        descripcion NVARCHAR(MAX) NULL,
        CONSTRAINT PK_configuraciones PRIMARY KEY CLUSTERED (id),
        CONSTRAINT UQ_configuraciones_clave UNIQUE (clave)
    );
END
GO

/* ------------------------------------------------------------
   Metricas
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.metricas', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.metricas (
        id           INT IDENTITY(1,1) NOT NULL,
        tipo_metrica NVARCHAR(50)  NOT NULL,
        valor        NVARCHAR(MAX) NOT NULL,
        fecha        DATETIME2(0)  NOT NULL CONSTRAINT DF_metricas_fecha DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_metricas PRIMARY KEY CLUSTERED (id)
    );
END
GO

/* ------------------------------------------------------------
   Registro de actividad
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.registro_actividad', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.registro_actividad (
        id     INT IDENTITY(1,1) NOT NULL,
        email  NVARCHAR(255) NOT NULL,
        ip     NVARCHAR(45)  NOT NULL,
        fecha  DATETIME2(0)  NOT NULL CONSTRAINT DF_registro_actividad_fecha DEFAULT (SYSDATETIME()),
        accion NVARCHAR(50)  NOT NULL,
        CONSTRAINT PK_registro_actividad PRIMARY KEY CLUSTERED (id)
    );
END
GO

/* ------------------------------------------------------------
   Relacion Usuarios - Roles (muchos a muchos)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.usuarios_roles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.usuarios_roles (
        usuario_id INT NOT NULL,
        rol_id     INT NOT NULL,
        CONSTRAINT PK_usuarios_roles PRIMARY KEY CLUSTERED (usuario_id, rol_id),
        CONSTRAINT FK_usuarios_roles_usuarios FOREIGN KEY (usuario_id)
            REFERENCES dbo.usuarios(id) ON DELETE CASCADE,
        CONSTRAINT FK_usuarios_roles_roles FOREIGN KEY (rol_id)
            REFERENCES dbo.roles(id) ON DELETE CASCADE
    );
END
GO

/* ------------------------------------------------------------
   Seguridad de RegistroLogs (intentos y bloqueo de IPs)
   ------------------------------------------------------------ */
IF OBJECT_ID(N'dbo.bad_attempts', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.bad_attempts (
        ip                NVARCHAR(45)  NOT NULL,
        route             NVARCHAR(255) NOT NULL,
        attempts          INT           NOT NULL CONSTRAINT DF_bad_attempts_attempts DEFAULT (0),
        window_expires_at DATETIME2(0)  NULL,
        last_attempt      DATETIME2(0)  NULL,
        CONSTRAINT PK_bad_attempts PRIMARY KEY CLUSTERED (ip, route)
    );
END
GO

IF OBJECT_ID(N'dbo.blocked_ips', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.blocked_ips (
        ip            NVARCHAR(45)  NOT NULL,
        blocked_until DATETIME2(0)  NULL,
        reason        NVARCHAR(255) NULL,
        created_at    DATETIME2(0)  NULL,
        CONSTRAINT PK_blocked_ips PRIMARY KEY CLUSTERED (ip)
    );
END
GO

/* ============================================================
   Indices para consultas frecuentes
   ============================================================ */

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_productos_categoria_id' AND object_id = OBJECT_ID(N'dbo.productos'))
    CREATE INDEX IX_productos_categoria_id ON dbo.productos(categoria_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_productos_proveedor_id' AND object_id = OBJECT_ID(N'dbo.productos'))
    CREATE INDEX IX_productos_proveedor_id ON dbo.productos(proveedor_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_productos_nombre' AND object_id = OBJECT_ID(N'dbo.productos'))
    CREATE INDEX IX_productos_nombre ON dbo.productos(nombre);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_ventas_fecha' AND object_id = OBJECT_ID(N'dbo.ventas'))
    CREATE INDEX IX_ventas_fecha ON dbo.ventas(fecha);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_ventas_usuario_id' AND object_id = OBJECT_ID(N'dbo.ventas'))
    CREATE INDEX IX_ventas_usuario_id ON dbo.ventas(usuario_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_detalle_ventas_venta_id' AND object_id = OBJECT_ID(N'dbo.detalle_ventas'))
    CREATE INDEX IX_detalle_ventas_venta_id ON dbo.detalle_ventas(venta_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_detalle_ventas_producto_id' AND object_id = OBJECT_ID(N'dbo.detalle_ventas'))
    CREATE INDEX IX_detalle_ventas_producto_id ON dbo.detalle_ventas(producto_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_movimientos_producto_fecha' AND object_id = OBJECT_ID(N'dbo.movimientos'))
    CREATE INDEX IX_movimientos_producto_fecha ON dbo.movimientos(producto_id, fecha);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_auditoria_fecha' AND object_id = OBJECT_ID(N'dbo.auditoria'))
    CREATE INDEX IX_auditoria_fecha ON dbo.auditoria(fecha);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_auditoria_tabla' AND object_id = OBJECT_ID(N'dbo.auditoria'))
    CREATE INDEX IX_auditoria_tabla ON dbo.auditoria(tabla_afectada);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_sesiones_usuario_activa' AND object_id = OBJECT_ID(N'dbo.sesiones'))
    CREATE INDEX IX_sesiones_usuario_activa ON dbo.sesiones(usuario_id, activa);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_historial_precios_producto' AND object_id = OBJECT_ID(N'dbo.historial_precios'))
    CREATE INDEX IX_historial_precios_producto ON dbo.historial_precios(producto_id, fecha_cambio);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_registro_actividad_email_fecha' AND object_id = OBJECT_ID(N'dbo.registro_actividad'))
    CREATE INDEX IX_registro_actividad_email_fecha ON dbo.registro_actividad(email, fecha);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_metricas_tipo_fecha' AND object_id = OBJECT_ID(N'dbo.metricas'))
    CREATE INDEX IX_metricas_tipo_fecha ON dbo.metricas(tipo_metrica, fecha);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_devoluciones_venta' AND object_id = OBJECT_ID(N'dbo.devoluciones'))
    CREATE INDEX IX_devoluciones_venta ON dbo.devoluciones(venta_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_pedidos_proveedores_proveedor' AND object_id = OBJECT_ID(N'dbo.pedidos_proveedores'))
    CREATE INDEX IX_pedidos_proveedores_proveedor ON dbo.pedidos_proveedores(proveedor_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_detalle_pedidos_pedido' AND object_id = OBJECT_ID(N'dbo.detalle_pedidos_proveedores'))
    CREATE INDEX IX_detalle_pedidos_pedido ON dbo.detalle_pedidos_proveedores(pedido_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_detalle_devoluciones_devolucion' AND object_id = OBJECT_ID(N'dbo.detalle_devoluciones'))
    CREATE INDEX IX_detalle_devoluciones_devolucion ON dbo.detalle_devoluciones(devolucion_id);
GO
