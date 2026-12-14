# Backend `API-SISTEMA-MODULAR`: arquitectura hexagonal y contexto de todos los cambios

Fecha: 2026-12-14
Repositorio: `C:\Users\ALEXIS\Desktop\API-SISTEMA-MODULAR`
Rama: `main`
Frontend relacionado: `C:\Users\ALEXIS\Desktop\sistema-modular`

---

## 0. Cómo leer este documento

Este documento explica el backend en **orden de arquitectura hexagonal**, de adentro hacia afuera:

```text
   ┌──────────────────────────────────────────────┐
   │ DOMINIO                                      │
   │ entidades, value objects, reglas, excepciones│
   └───────────────────┬──────────────────────────┘
                       │
   ┌───────────────────▼──────────────────────────┐
   │ APLICACIÓN                                   │
   │ servicios / casos de uso / DTOs              │
   └───────────────────┬──────────────────────────┘
                       │
   ┌───────────────────▼──────────────────────────┐
   │ PUERTOS                                      │
   │ interfaces de repositorio y servicios        │
   └───────────────────┬──────────────────────────┘
                       │
 ┌─────────────────────▼────────────────────────────┐
 │ INFRAESTRUCTURA                                  │
 │ SQL Server, JWT, caché, métricas, rate limit, WS │
 └─────────────────────┬────────────────────────────┘
                       │
 ┌─────────────────────▼────────────────────────────┐
 │ PRESENTACIÓN                                     │
 │ routers FastAPI, middleware, handlers, esquemas  │
 └─────────────────────┬────────────────────────────┘
                       │
 ┌─────────────────────▼────────────────────────────┐
 │ COMPOSICIÓN ROOT                                 │
 │ main.py + wiring.py + lifespan                   │
 └──────────────────────────────────────────────────┘
```

**Regla de dependencia:** dominio y aplicación no importan FastAPI, SQLAlchemy ni detalles de SQL Server. La infraestructura y la presentación son adaptadores que implementan los puertos.

---

## 1. Contexto de los dos proyectos

| Proyecto | Tecnología | Papel |
|---|---|---|
| `API-SISTEMA-MODULAR` | FastAPI, SQLAlchemy 2.0 async, SQL Server, ODBC 18, JWT RS256, WebSocket | API del dominio, persistencia, seguridad, observabilidad |
| `sistema-modular` | Next.js 15, React 19, TypeScript, Tailwind, shadcn/ui | Frontend web que consume la API mediante proxy `/api/*` |

Contrato actual entre proyectos:

```text
Frontend /api/*  -> Backend /api/v1/*
Frontend WS      -> Backend /api/v1/ws/connect/{user_id}/{channel}
Infraestructura  -> /health, /health/live, /health/ready, /metrics, /docs
```

El backend ya no expone alias en la raíz para rutas de negocio.

---

## 2. Cronología de cambios

### 2.1 Hardening e historial

- `.env` eliminado del historial y protegido por `.gitignore`.
- Secretos rotados y movidos a variables de entorno.
- Credenciales quemadas removidas de Alembic, tests, CI y scripts SQL.
- Frontend y backend sincronizados para evitar secretos compartidos en código.

### 2.2 TAREA 1 — Error 18456 de SQL Server

**Problema:** `.env` tenía contraseña antigua de `inventario_app`; el login real tenía la rotada. El error `Invalid connection string attribute` era un artefacto del Driver 18 al abortar la conexión.

**Cambios:**

- `core/config.py` construye la URL con `sqlalchemy.engine.URL.create` desde variables atómicas.
- `database/session.py` usa `settings.database_url`.
- `.env` y `.env.example` corregidos.
- `scripts/fix_sqlserver_login.sql` idempotente.
- `scripts/verify_db_connection.py` para `SELECT 1`.

**Validación:** `SELECT 1 => 1 [OK]`.

### 2.3 TAREA 2 — Lifespan y health checks

**Cambios:**

- `core/health.py`: `DatabaseProbe`, `ping_database(timeout)`, detección de error de autenticación y errores transitorios.
- `main.py`: `_esperar_base_de_datos()` con backoff exponencial + jitter.
- Fail-fast en errores 18456.
- Limpieza `usp_cleanup_maintenance` no bloqueante.
- `health/router.py`: `/health`, `/health/ready`, `/health/live`.

**Resultado:** arranque tolerante a caídas transitorias pero rápido ante credenciales inválidas.

### 2.4 TAREA 3 — RFC 7807 y semántica HTTP

**Cambios:**

- `shared/domain/exceptions.py`: excepciones de dominio sin FastAPI ni SQLAlchemy.
- `shared/presentation/exception_handlers.py`: `registrar_handlers(app)`.
- Errores mapeados a 401, 403, 404, 409, 422 y 500 con `traceId`.
- Ventas `POST /` devuelve 201 y deja de usar catch-all.
- Proveedores `DELETE` devuelve 204/404.

**Resultado:** respuestas consistentes y semánticamente correctas.

### 2.5 TAREA 4 — PATCH de proveedores en 4 capas

**Cambios:**

- Aplicación: buscar entidad, 404 si no existe, `model_dump(exclude_unset=True)` para PATCH parcial.
- Infraestructura: repositorio con commit/rollback.
- Presentación: ruta con `response_model`, 200 y sin lógica de negocio.

**Resultado:** PATCH parcial no borra campos no enviados.

### 2.6 TAREA 5 — Módulo de reportes

**Cambios:**

- `modulo_reportes/domain`: entidades e interfaz.
- `modulo_reportes/application`: DTO con validación de fechas y servicio.
- `modulo_reportes/infrastructure`: agregaciones async parametrizadas y persistencia.
- `modulo_reportes/presentation`: routers.
- Tabla `dbo.reportes_generados` con migración SQL.
- Export CSV con `csv` de stdlib.

**Resultado:** generación real de reportes y export funcional.

### 2.7 TAREA 6 — Seguridad y observabilidad

**Cambios:**

- `core/rate_limit.py`: ventana deslizante por tiers.
- Exclusión de `/health`, `/docs`, `/openapi.json` y `/metrics`.
- Detección de port scan solo para rutas desconocidas/404.
- JWT malformado registrado en DEBUG, sin ruido de WARNING.
- `FastAPI(redirect_slashes=False)` y aliases sin slash en productos/proveedores.

**Resultado:** menos falsos positivos, sin 307 innecesarios y métricas limpias.

### 2.8 Consolidación `/api/v1`

Commit relevante: `917293a`.

- Todo el negocio se monta bajo `/api/v1`.
- Se eliminan alias raíz.
- Auth, JWKS, productos, ventas, proveedores, reportes, WebSocket y seguridad viven bajo el prefijo.
- `/health`, `/metrics`, `/docs` y `/openapi.json` permanecen en la raíz.

### 2.9 Pull final y estado actual

Se ejecutaron:

```bash
git fetch --all --prune
git pull --ff-only
```

El repositorio quedó en `main...origin/main`.

---

## 3. Mapa hexagonal de carpetas

| Capa | Carpetas/archivos | Responsabilidad |
|---|---|---|
| Dominio | `*/domain`, `shared/domain/exceptions.py`, modelos de valor | Reglas puras de negocio y errores |
| Aplicación | `*/application`, servicios, DTOs | Casos de uso: crear, listar, actualizar, generar reporte |
| Puertos | Interfaces en dominio/aplicación | Contratos para repositorios y servicios externos |
| Infraestructura | `*/infrastructure`, `database`, `core`, `webSocket/infrastructure`, `observability_logs/infrastructure` | SQL Server, JWT, caché, métricas, rate limit, WS, logs |
| Presentación | `*/presentation`, `Login/routes.py`, `main.py`, `health/router.py` | HTTP, FastAPI, middleware, esquemas Pydantic |
| Composición | `main.py`, `wiring.py`, lifespan | Montar adapters, middlewares, routers y workers |

---

## 4. Cambios detallados por capa

## 4.1 Dominio

**Ubicación:** `productos/domain`, `proveedores/domain`, `Ventas/domain`, `modulo_reportes/domain`, `webSocket/models`, `shared/domain`.

### Responsabilidad

- Entidades de negocio.
- Value objects.
- Reglas invariantes.
- Excepciones de dominio.

### Cambios importantes

- `shared/domain/exceptions.py` independiente de FastAPI y SQLAlchemy.
- Excepciones específicas para:
  - entidad duplicada;
  - no encontrada;
  - regla de negocio violada;
  - pago/venta inválida.
- Módulo de reportes incorpora entidad de dominio e interfaz de repositorio.
- WebSocket modela eventos y canales sin depender del manager concreto.

### Validación

```bash
pytest -q
```

Los tests de dominio/aplicación no deberían necesitar base de datos real.

---

## 4.2 Aplicación

**Ubicación:** `*/application`.

### Responsabilidad

Orquestar casos de uso sin conocer detalles HTTP ni SQL.

### Cambios importantes

- `proveedores/application/proveedores_service.py`: PATCH parcial correcto.
- `modulo_reportes/application`: DTO con validación de rango de fechas y servicio de generación.
- `webSocket/application`: `notification_service`, `message_worker`, reglas de alertas.
- `Ventas/application`: creación de venta con reglas de negocio y excepciones de dominio.
- `RegistroLogs/application`: servicios de registros de seguridad.
- `observability_logs/application`: servicios de logs y alertas.

### Flujo típico

```text
Router -> Service -> Puerto repositorio -> Infraestructura
```

El router no contiene reglas de negocio.

---

## 4.3 Puertos

**Ubicación:** interfaces dentro de `domain` y `application`.

### Responsabilidad

Definir contratos que la infraestructura debe cumplir:

- repositorios de productos, proveedores, ventas, reportes;
- servicios de notificación WebSocket;
- repositorio de logs;
- servicios de seguridad.

### Beneficio

Si mañana se cambia SQL Server por otro store, el caso de uso no cambia. Solo cambia el adaptador que implementa el puerto.

---

## 4.4 Infraestructura

**Ubicación:** `database`, `core`, `*/infrastructure`, `webSocket/infrastructure`, `observability_logs/infrastructure`.

### 4.4.1 Base de datos y configuración

- `core/config.py`: settings desde variables de entorno, URL SQLAlchemy segura.
- `database/session.py`: engine y `get_db` async.
- `database/sqlserver/*`: migraciones y scripts.
- Fail-fast en errores de autenticación de SQL Server.
- Reintentos con backoff+jitter para caídas transitorias.

### 4.4.2 Seguridad JWT

- `Login/auth.py`:
  - RS256 con clave privada/pública;
  - `JWT_ISSUER`, `JWT_AUDIENCE`;
  - `build_jwks()`;
  - `create_access_token()` con `kid`, `jti`, `env`;
  - validación de payload y expiración;
  - `validate_jwt_configuration()` en lifespan.
- Claves ausentes → 503 y validación en arranque.
- JWKS público en `/api/v1/auth/.well-known/jwks.json`.

### 4.4.3 Caché, métricas y rate limit

- `core/cache.py`: caché desacoplada.
- `core/metrics.py`: observación de requests y respuesta Prometheus.
- `core/rate_limit.py`: tiers por ruta y exclusiones de infra.
- Proceso multi-instancia: sustituir el diccionario por Redis manteniendo el contrato.

### 4.4.4 WebSocket

- `webSocket/infrastructure/websocket/manager.py`: conexiones y canales.
- `webSocket/infrastructure/security/websocket_auth.py`: autenticación por subprotocolo, query param o cookie.
- `webSocket/infrastructure/database`: persistencia de eventos, scheduled messages y alert rules.
- `webSocket/presentation/websocket/routes.py`: endpoint `/ws/connect/{user_id}/{channel}`.

### 4.4.5 Observabilidad

- `observability_logs/infrastructure/sqlserver`: repositorio de logs en SQL Server.
- `observability_logs/infrastructure/websocket`: publicación de logs por WS.
- `RegistroLogs/infrastructure/repositories.py`: registros de seguridad.
- Middleware de logs y alertas de seguridad.

---

## 4.5 Presentación

**Ubicación:** `*/presentation`, `Login/routes.py`, `health/router.py`, `main.py`.

### Responsabilidad

- Exponer HTTP/WebSocket.
- Validar entrada con Pydantic.
- Convertir excepciones de dominio a respuestas HTTP.
- Registrar rutas con prefijos y dependencias.

### Cambios importantes

- `Login/routes.py`: `/login`, `/register`, `/users`, `/me`, refresh/logout y JWKS.
- `wiring.py`: monta routers con `prefix="/api/v1"`.
- `shared/presentation/exception_handlers.py`: RFC 7807.
- `RegistroLogs/presentation/middleware.py`: seguridad y trazas.
- `health/router.py`: health checks reales.
- `redirect_slashes=False`: elimina 307.

### Middlewares en orden aproximado

```text
CORSMiddleware
ObservabilityMiddleware
LogSecurityMiddleware
RateLimitMiddleware
trace_logging (request -> call_next -> metrics)
```

---

## 4.6 Composición root

**Archivos:** `main.py`, `wiring.py`.

### `main.py`

- Crea `FastAPI(... lifespan=lifespan, redirect_slashes=False)`.
- Registra middlewares.
- Registra routers con `register_routers(app)`.
- Registra exception handlers.
- Expone `/health`, `/metrics`, `/`.

### `lifespan`

Orden real:

1. `validate_jwt_configuration()`.
2. Esperar base de datos con reintentos.
3. Inicializar conexión de observabilidad.
4. Ejecutar limpieza no bloqueante.
5. Configurar repositorio de logs.
6. Crear worker de alertas si está habilitado.
7. Crear `message_worker`.
8. Al apagar: cancelar tareas, cerrar WS/DB.

### `wiring.py`

- Define `API_V1 = "/api/v1"`.
- Monta `login_router` públicamente bajo `/api/v1/auth`.
- Monta routers protegidos con `Depends(get_current_active_user)`.
- Monta routers admin con `require_roles("admin")`.
- Monta WS de negocio y observabilidad bajo el prefijo.

---

## 5. Flujos completos en orden

### 5.1 Arranque

```text
python run.py
  -> FastAPI lifespan
  -> validar JWT keys
  -> ping SQL Server con backoff
  -> verificar observabilidad
  -> limpieza no bloqueante
  -> workers WS/alertas
  -> Application startup complete
```

### 5.2 Login

```text
POST /api/v1/auth/login
  -> Login/routes.py
  -> rate limit
  -> authenticate_user
  -> bcrypt verify
  -> get_user_roles
  -> create_access_token RS256
  -> store_refresh_token
  -> devuelve access_token/refresh_token
```

Frontend guarda el `access_token` en cookie HttpOnly mediante `/api/auth/login`.

### 5.3 Verificación de token

```text
Request con Authorization: Bearer <token>
  -> get_current_user
  -> jwt.decode con clave pública
  -> validate_token_payload
  -> comprobar env, iss, aud, jti y usuario activo
  -> inyectar current_user al router
```

### 5.4 CRUD protegido

```text
Router presentation
  -> dependencia get_current_active_user
  -> Service application
  -> Repository interface/port
  -> Repository infrastructure SQLServer
  -> response_model
```

### 5.5 Reporte

```text
POST /api/v1/reportes/generar
  -> DTO application valida fechas
  -> servicio construye agregación parametrizada
  -> repositorio ejecuta SQL async
  -> persiste dbo.reportes_generados
  -> response 201 con id real
```

### 5.6 WebSocket

```text
WS /api/v1/ws/connect/{user_id}/{channel}
  -> websocket_auth.authenticate_websocket
  -> valida JWT y sesión en SQL Server
  -> ws_manager.connect
  -> welcome message
  -> loop ping/broadcast/subscribe/unsubscribe
  -> message_worker publica eventos de negocio
```

---

## 6. Rutas canónicas

| Tipo | Ruta |
|---|---|
| Auth | `/api/v1/auth/login`, `/register`, `/users`, `/me`, `/logout` |
| JWKS | `/api/v1/auth/.well-known/jwks.json` |
| Productos | `/api/v1/productos/*` |
| Proveedores | `/api/v1/proveedores/*` |
| Ventas | `/api/v1/ventas/*` |
| Inventario | `/api/v1/inventario/*` |
| Métricas | `/api/v1/metricas/*` |
| Reportes | `/api/v1/reportes/*` |
| Seguridad | `/api/v1/seguridad/*` |
| WebSocket negocio | `/api/v1/ws/connect/{user_id}/{channel}` |
| WebSocket admin HTTP | `/api/v1/websocket/*` |
| Infra | `/health`, `/health/live`, `/health/ready`, `/metrics`, `/docs`, `/openapi.json` |

---

## 7. Configuración y ejecución

Archivo local: `.env` (**no versionado**).

Variables principales:

```env
DB_HOST=localhost
DB_PORT=1433
DB_NAME=db_sistema_inventario
DB_USER=inventario_app
DB_PASSWORD=<valor local>
DB_DRIVER=ODBC Driver 18 for SQL Server
DB_ENCRYPT=true
DB_TRUST_CERT=true

ENVIRONMENT=development
SECRET_KEY=<valor local>
ACCESS_TOKEN_EXPIRE_MINUTES=30
CORS_ORIGINS=["http://localhost:3000"]

JWT_ISSUER=inventory-api
JWT_AUDIENCE=inventory-client
```

Comandos:

```bash
cd C:\Users\ALEXIS\Desktop\API-SISTEMA-MODULAR
python run.py
```

Verificación:

```bash
pytest -q
ruff check .
mypy .
```

---

## 8. Control de versiones

### Commits relevantes

| Commit | Significado |
|---|---|
| `917293a` | Consolidación total bajo `/api/v1` y eliminación de alias raíz |
| `cf65c76` | JWKS ausente → 503 y validación en lifespan |
| `67772c1` | WebSocket y seguridad conservados sobre el último main |
| `257cfa7` | JWT RS256 y JWKS |

### Comandos usados

```bash
git fetch --all --prune
git pull --ff-only
git status --short --branch
```

Estado tras el pull:

```text
## main...origin/main
```

Nota: existen cambios locales en archivos `.pyc` de `database/__pycache__`, generados automáticamente por Python. No son código fuente y no se incluyen en la documentación ni en commits funcionales.

---

## 9. Relación con el frontend

El frontend tiene su documento equivalente:

```text
C:\Users\ALEXIS\Desktop\sistema-modular\docs\ARQUITECTURA_HEXAGONAL_Y_CAMBIOS.md
```

Contrato entre capas:

```text
Frontend UI
  -> hooks/application
  -> api client
  -> Next.js API Route proxy
  -> backend presentation router
  -> backend application service
  -> backend infrastructure repository
  -> SQL Server
```

El backend nunca debe depender del frontend. El frontend nunca debe conocer tablas SQL ni repositorios.
