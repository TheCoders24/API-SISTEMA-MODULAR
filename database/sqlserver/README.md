

# Base de datos SQL Server — Sistema Modular de Inventario

Toda la persistencia del proyecto está en **una sola base de datos SQL Server**:
`db_sistema_inventario`. **No se usa MongoDB ni PostgreSQL** (ni para logs,
ni para API Keys, ni para WebSocket).

Credenciales (nunca escribirlas en el repo):

- Bootstrap (solo para crear la BD): `sa`, contraseña en la variable de entorno
  `MSSQL_SA_PASSWORD` (ver `.env`, que está ignorado por Git).
- Aplicación: login `inventario_app`, contraseña en `APP_DB_PASSWORD`, con
  permisos mínimos. La API usa este login, nunca `sa`.

## Requisitos

- SQL Server 2017+ (recomendado 2019/2022). Instalado aquí: SQL Server 2025.
- ODBC Driver 18 for SQL Server.
- Python 3.12 con `pip install -r requirements.txt`.

## Orden de ejecución

| Orden | Script | Qué hace |
|---|---|---|
| 1 | `00_create_database.sql` | Crea la base y (opcional) el login de la app. |
| 2 | `01_schema.sql` | 21 tablas de negocio + `bad_attempts`/`blocked_ips`, llaves, checks e índices. |
| 3 | `02_programmability.sql` | Vistas, función, procedimientos y triggers de negocio. |
| 4 | `03_seed.sql` | Roles, categorías, proveedores y productos de ejemplo. |
| 5 | `05_integration.sql` | API Keys, logs de observabilidad, alertas y tablas WebSocket. |
| 6 | `06_fixes.sql` | `suspicious_logs` y `usp_eliminar_venta`. |
| 7 | `07_security.sql` | `token_revocations` y procedimientos de revocación. |
| 8 | `08_hardening.sql` | Login de aplicación, `refresh_tokens` y limpieza. |
| 9 | `09_observability.sql` | Columnas estructuradas de logs e índices de FK. |
| 10 | `10_monitoring.sql` | Permiso `VIEW SERVER PERFORMANCE STATE` para DMVs. |
| 11 | `11_features.sql` | `api_key_usage` (auditoría de claves). |
| 12 | `12_soft_delete.sql` | `productos.activo` (borrado lógico). |
| 13 | `13_maintenance.sql` | Limpieza completa + job de SQL Agent + permisos BD. |
| 14 | `14_indexes.sql` | Quitar índices duplicados/sin seeks. |
| 15 | `15_inventory.sql` | `stock_minimo`, movimientos y pedidos atómicos. |
| 16 | `16_commercial.sql` | Clientes, anulación de ventas y devoluciones. |
| 17 | `17_scale.sql` | SKU, imagen, lote, caducidad y almacenes. |
| 15 | `..\webSocket\infrastructure\database\triggers.sql` | Trigger que publica ventas en `message_queue`. |
| 16 | `15_reportes_generados.sql` | Tabla `dbo.reportes_generados` (módulo reportes). |
| 17 | `99_verify.sql` | Verificación final. |

`04_queries.sql` contiene consultas de reportes (no crea objetos).

```powershell
$scripts = @(
  '00_create_database.sql','01_schema.sql','02_programmability.sql',
  '03_seed.sql','05_integration.sql','06_fixes.sql','99_verify.sql'
)
foreach ($s in $scripts) {
  sqlcmd -S localhost -U sa -P $env:MSSQL_SA_PASSWORD -C -f 65001 -b -i "database\sqlserver\$s"
}
```

## Conexión desde la API

En `.env`:

```env
DATABASE_URL = mssql+aioodbc://inventario_app:<APP_DB_PASSWORD>@localhost:1433/db_sistema_inventario?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=yes
```

También funciona autenticación integrada de Windows:

```env
DATABASE_URL = mssql+aioodbc://localhost:1433/db_sistema_inventario?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes&Trusted_Connection=yes
```

> En producción no uses `sa`: crea un login con `db_datareader`,
> `db_datawriter` y `EXECUTE` sobre `dbo`.

## Modelo completo

**Negocio:** `roles`, `usuarios`, `categorias`, `proveedores`, `productos`,
`ventas`, `detalle_ventas`, `movimientos`, `pedidos_proveedores`,
`detalle_pedidos_proveedores`, `devoluciones`, `detalle_devoluciones`,
`historial_precios`, `sesiones`, `auditoria`, `configuraciones`, `metricas`,
`registro_actividad`, `usuarios_roles`.

**Seguridad:** `bad_attempts`, `blocked_ips`, `suspicious_logs`,
`api_keys`, `security_alerts`, `token_revocations`, `rate_limits`.

**Observabilidad:** `observability_logs`, `vista_logs_resumen`.

**WebSocket:** `user_sessions`, `connection_metrics`, `message_queue`,
`rate_limits`.

**Procedimientos principales:** `usp_realizar_venta` (venta atómica),
`usp_eliminar_venta` (restaura stock), `usp_reporte_ventas_periodo`,
`usp_dashboard_metricas`, `usp_cleanup_expired_api_keys`,
`usp_cleanup_old_logs`, `usp_revoke_token`, `usp_cleanup_revoked_tokens`.

## Cambios en la aplicación

- `run.py` es el entrypoint: `uvicorn run:app` (corrige los imports relativos).
- Las rutas de negocio, API Keys, logs y monitoreo requieren JWT.
- WebSocket exige `?token=<JWT>`.
- Las métricas de `metricas/` y `reportes/` se calculan con SQL real (no `random`).
- La venta y la restauración de stock son transaccionales mediante procedimientos.
- `main.py` usa `lifespan` y cierra el pool con `engine.dispose()`.
- Los logs se escriben de forma asíncrona en `dbo.observability_logs` con
  `trace_id`, `user_id` verificado del JWT y duración de la petición.
- Las API Keys se guardan hasheadas (SHA-256) en `dbo.api_keys`.
- Rutas de logs: `GET /api/v1/admin/logs/`, `GET /api/v1/admin/logs/stats`, `GET /api/v1/admin/logs/alerts`.
- `GET /metrics` (Prometheus), `/health/live` y `/health/ready` con `SELECT 1` real.
- Prefijo canónico `/api/v1` para todo el negocio (sin alias raíz); cada uso de
  scopes de API Key se registra en `dbo.api_key_usage`.
- `POST /api/v1/auth/refresh` rota el JWT y `POST /api/v1/auth/logout` revoca el
  `jti` en `dbo.token_revocations`; los tokens revocados dejan de funcionar.
- Rate limit de 10 intentos de login por IP y minuto en `dbo.rate_limits`.
- Middleware de `RegistroLogs` bloquea IPs con 10 intentos sospechosos y guarda
  los payloads en `dbo.suspicious_logs`.
- RBAC mínimo: todo usuario nuevo recibe el rol `vendedor`;
  `Roles_system/roles_system.py` expone `require_roles(...)` para endpoints
  administrativos (`/api/v1/api-keys/stats`, `/api/v1/admin/logs/stats`).
- Un solo modelo ORM (`database/models.py`) con `database.base.Base`: se
  eliminaron los `declarative_base()` duplicados de cada módulo.

## Verificación realizada

- Scripts ejecutados con `sa` y la contraseña de `MSSQL_SA_PASSWORD`.
- Si se recrea el login de la app, pasar la contraseña por variable:
  `sqlcmd -S localhost -U sa -P $env:MSSQL_SA_PASSWORD -C -v APP_DB_PASSWORD="$env:APP_DB_PASSWORD" -i database\sqlserver\08_hardening.sql`
- `usp_realizar_venta`: venta creada, stock 12→10, total 31,998.00; prueba
  hecha con `ROLLBACK` (BD limpia).
- Stock insuficiente → error 50003 con rollback.
- Conexión Python (`mssql+aioodbc`) → `SELECT DB_NAME()` correcto.

## QA / DevOps

```powershell
pip install -r requirements-dev.txt
python -m pytest -q          # 19 pruebas (auth, API keys, ventas, endpoints)
python -m compileall -q .
docker compose up --build    # SQL Server + init de BD + API en :8000
```

Hay workflow de CI en `.github/workflows/ci.yml` (levanta SQL Server, crea la
base con `scripts/init_db.py` y ejecuta compileall + pytest).

Migraciones posteriores con Alembic (el esquema inicial lo crean los scripts):

```powershell
alembic upgrade head
alembic revision -m "descripcion"
```

## Seguridad recomendada

1. Rotar la contraseña `sa` y no versionar `.env` con secretos reales.
2. Usar un login de aplicación con privilegios mínimos.
3. TLS/certificado válido en producción (`Encrypt=yes`).
4. Backups y prueba de restauración.
