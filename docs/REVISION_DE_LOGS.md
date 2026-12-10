# Revisión de logs (2026-11-30)

Fuentes revisadas: salida de `fastapi dev` en `:8011` y tablas SQL Server
`observability_logs` / `suspicious_logs`.

## Hallazgos

### 1. Arranque limpio ✓
```
inventario: SQL Server listo en intento 1/6 (latencia 766.0 ms)
inventario: Application startup complete (uptime 5.8s, BD=True)
```
Sin reintentos ni errores de conexión.

### 2. Tráfico con códigos correctos ✓
| Hora | Endpoint | Código |
|---|---|---|
| 23:47:05 | `POST /productos/CrearProductos` (duplicado) | 409 |
| 23:47:05 | `POST /reportes/generar` | 201 |
| 23:47:05 | `GET /reportes` | 200 |

Todas las líneas llevan `traceId`, correlacionado con `observability_logs.trace_id`.

### 3. `SAWarning: Unrecognized server version info '17.0.1000.7'` — informativo
SQL Server 2025 es más nuevo que la lista de versiones conocida por SQLAlchemy.
No afecta la funcionalidad (`SELECT 1` y las agregaciones funcionan). Se puede
silenciar en `logging` si molesta, pero no es un error.

### 4. Ruido de WatchFiles sobre `.git` — corregido
Cada `git add/commit/push` generaba hasta 150 eventos DEBUG de watchfiles
(`C:\...\.git\objects\tmp_obj_...`), contaminando el log e incrementando el
riesgo de recargas espurias. `fastapi dev` no expone `--reload-exclude`, así que
se añadió `scripts/dev.ps1`, que usa `uvicorn --reload --reload-exclude ".git/*"`
(además de excluir `.venv`, `__pycache__` y `docs`).

### 5. Falsos positivos "SQL Injection / XSS" en `suspicious_logs` — corregido
Los registros 387-394 tenían payloads inocentes (`{"detalles":[]}`,
`{"contacto":"x"}`, o cuerpo vacío). Causa: `LogSecurityMiddleware` llama a
`register_attempt()` tanto por patrones maliciosos como por **cualquier 4xx**,
y `LogRepository.save_suspicious()` escribía siempre el literal
`"SQL Injection / XSS"`.

Corrección:
- `LogRepository.save_suspicious(..., pattern)` acepta el motivo real.
- `LogService.register_attempt(..., motivo)` lo propaga.
- El middleware calcula `motivo = "SQL Injection / XSS" if is_suspicious(payload)
  else f"HTTP_{status}"`.

Ahora un 404/409/422 se registra como `HTTP_404`/`HTTP_409`/`HTTP_422` y solo
un payload con `OR/UNION/SELECT/<script>` se etiqueta como ataque.

### 6. Errores históricos (ya resueltos)
`observability_logs` conserva dos `REQUEST_ERROR` de las pruebas:
- `POST /ventas/` → `ValueError` por detalles vacíos (ahora 422 `business-rule`).
- `POST /productos/CrearProductos` → duplicado (ahora 409 `duplicate-entity`).

No se borraron registros históricos: son evidencia y pertenecen a la BD de desarrollo.

## Cómo verificar
1. `.\scripts\dev.ps1` → el log ya no muestra eventos de `.git`.
2. Provocar un 404 → nueva fila en `suspicious_logs` con `pattern = HTTP_404`.
3. Enviar `{"nombre":"' OR 1=1 --"}` → fila con `pattern = SQL Injection / XSS`.
