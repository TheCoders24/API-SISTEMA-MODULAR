# Backend — 6 tareas ejecutadas (2026-11-30)

Proyecto: `API-SISTEMA-MODULAR` (FastAPI, SQLAlchemy 2.0 async, SQL Server, ODBC 18).

## TAREA 1 — Error 18456

**Causa real:** `.env` tenía la contraseña antigua de `inventario_app` (`InventarioApp!2026`) mientras el login de SQL Server tenía la rotada. ERRORLOG: `State: 8` (password incorrecta). El mensaje `Invalid connection string attribute (0)` es un artefacto secundario de ODBC Driver 18 al abortar `SQLDriverConnect`, no un atributo inválido.

**Cambios:** `core/config.py` construye la URL con `sqlalchemy.engine.URL.create` desde variables atómicas (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`), escapando caracteres especiales; `database/session.py` usa `settings.database_url`; `.env`/`.env.example` corregidos; `scripts/fix_sqlserver_login.sql` idempotente; `scripts/verify_db_connection.py` (pyodbc `SELECT 1`).

**Verificado:** `SELECT 1 => 1 [OK]`; el script T-SQL se ejecutó dos veces sin fallar.

## TAREA 2 — Lifespan + health

**Cambios:** `core/health.py` (`DatabaseProbe`, `ping_database(timeout)`, detectores de error auth/transitorio); `main.py` con `_esperar_base_de_datos()` (backoff exponencial + jitter, fail-fast en 18456, logs por intento); limpieza `usp_cleanup_maintenance` no bloqueante; `health/router.py` con `/health` (200/503 con latencia y uptime), `/health/ready`, `/health/live`.

**Verificado en vivo:** `SQL Server listo en intento 1/6` → `Application startup complete`; 25 × `/health` → 200 sin 429.

## TAREA 3 — RFC 7807 y semántica HTTP

**Cambios:** `shared/domain/exceptions.py` (sin FastAPI ni SQLAlchemy); `shared/presentation/exception_handlers.py` con `registrar_handlers(app)` mapeando 404/409/422/403/401 (`WWW-Authenticate`)/500 genérico con `traceId` de `contextvars`; `main.py` genera el traceId por request. Ventas `POST /` → 201 sin catch-all y errores de negocio como excepciones de dominio. Proveedores `DELETE` → 204/404.

**Verificado en vivo:** duplicado de producto → `409 duplicate-entity`; PATCH inexistente → `404`; `POST /ventas/` con detalles vacíos → `422 business-rule`; JWT malformado → `401` con `WWW-Authenticate: Bearer`.

## TAREA 4 — PATCH proveedores (4 capas)

**Cambios:** `proveedores/application/proveedores_service.py` (busca → 404 si no existe → `model_dump(exclude_unset=True)` → `guardar()` → nunca `None`); `proveedores/infrastructure/proveedores_repository.py` con commit/rollback; ruta con `response_model`, 200, sin lógica de negocio. `exclude_unset=True` evita borrar campos no enviados en un PATCH parcial.

**Verificado:** `PATCH /proveedores/actualizar/999999 => 404`; `PATCH /proveedores/actualizar/1 {"contacto":"Live OK"} => 200` conservando los demás campos.

## TAREA 5 — Módulo reportes

**Cambios:** `modulo_reportes/` con dominio (entidades + interfaz), aplicación (DTO con validación de fechas + servicio), infraestructura (agregaciones async parametrizadas y persistencia) y presentación. Registrado en `wiring.py` con autenticación JWT. Nueva tabla `dbo.reportes_generados` (`database/sqlserver/15_reportes_generados.sql`). Export CSV con `csv` de stdlib.

**Verificado:** `GET /reportes => 200`, `POST /reportes/generar => 201` con `id` real persistido, `GET /reportes/{id}/export?formato=csv => 200 text/csv`.

## TAREA 6 — Seguridad y observabilidad

**Cambios:** `core/rate_limit.py` (ventana deslizante por tiers; excluye `/health`, `/docs`, `/openapi.json`, `/metrics`); `_detect_port_scan` cuenta solo rutas desconocidas/404; JWT malformado logging en DEBUG; `FastAPI(redirect_slashes=False)` con aliases sin slash en productos/proveedores.

**Verificado:** 25 × `/health` → 200; `GET /productos` y `/productos/` → 200 sin 307; logs sin WARNING de JWT ni falsos `PORT_SCAN_DETECTED`.

## Notas

- `SAWarning: Unrecognized server version info '17.0.1000.7'` es informativo (SQL Server 2025 más nuevo que la versión conocida por SQLAlchemy).
- Para producción multi-instancia, sustituir el diccionario de `core/rate_limit.py` por Redis manteniendo el mismo contrato.
- Los Excel/PDF de reportes requieren `openpyxl`/`reportlab`; se rechazan explícitamente con 422 en lugar de generar archivos vacíos.
