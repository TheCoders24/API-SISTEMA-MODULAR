# API Sistema Modular de Inventario — Guía de ejecución

API REST (FastAPI) de inventario, ventas, usuarios y observabilidad.
**Toda la persistencia está en una sola base de datos SQL Server** (`db_sistema_inventario`):
no hay MongoDB ni PostgreSQL.

Para el contexto completo de todos los cambios, ordenado por arquitectura hexagonal, consulta
[`docs/ARQUITECTURA_HEXAGONAL_Y_CAMBIOS.md`](docs/ARQUITECTURA_HEXAGONAL_Y_CAMBIOS.md).

---

## 1. Requisitos previos

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.12 | Ejecutar la API y los scripts |
| SQL Server | 2019+ (local o Docker) | Base de datos |
| ODBC Driver 18 for SQL Server | 18 | Driver usado por `aioodbc` / `pyodbc` |
| Git | cualquiera | Clonar el repositorio |

Instalar ODBC Driver 18:

- Windows: <https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server>
- Ubuntu/Debian:
  ```bash
  curl -sSL https://packages.microsoft.com/keys/microsoft.asc | sudo gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg
  curl -sSL https://packages.microsoft.com/config/ubuntu/22.04/prod.list | sudo tee /etc/apt/sources.list.d/mssql-release.list
  sudo apt-get update
  sudo ACCEPT_EULA=Y apt-get install -y msodbcsql18 unixodbc-dev
  ```

---

## 2. Clonar e instalar dependencias

```powershell
git clone <URL_DEL_REPOSITORIO>
cd API-SISTEMA-MODULAR

python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate

pip install -r requirements-dev.txt   # runtime + pytest/ruff/mypy/alembic
```

> Para producción alcanza con `pip install -r requirements.txt`.

---

## 3. Configurar variables de entorno

Copiar la plantilla y ajustar:

```powershell
copy .env.example .env
```

Contenido mínimo de `.env` (valores de ejemplo para desarrollo local):

```env
# Recomendado: variables atómicas (core/config.py escapa la contraseña).
DB_HOST=localhost
DB_PORT=1433
DB_NAME=db_sistema_inventario
DB_USER=inventario_app
DB_PASSWORD=<contraseña-real-del-login>
DB_DRIVER=ODBC Driver 18 for SQL Server
DB_ENCRYPT=true
DB_TRUST_CERT=true
ENV=development
ENVIRONMENT=development
SECRET_KEY=claveLargaYAleatoriaDeAlMenos32Caracteres2026
CORS_ORIGINS=["http://localhost:3000"]
```

Reglas importantes:

- `SECRET_KEY` debe tener **≥ 32 caracteres** y no contener la palabra `cambia`; si no, la app no arranca.
- `DATABASE_URL` es obligatoria: no hay fallback inseguro.
- Si `ENVIRONMENT` no es `development`, `CORS_ORIGINS` debe ser una lista explícita con HTTPS.
- Para producción cambiar la contraseña del login `inventario_app` y el `SECRET_KEY`.

---

## 4. Crear la base de datos

### Opción A: SQL Server local (recomendado para desarrollo)

La API se conecta con el login de aplicación `inventario_app`, pero para crear
los logins y el esquema hace falta `sa`.

```powershell
$env:MSSQL_SA_PASSWORD = "12345"
python scripts/init_db.py
```

Ese script ejecuta en orden los archivos `database/sqlserver/00_*.sql` … `17_*.sql`
y el trigger de `webSocket/infrastructure/database/triggers.sql`.

Credenciales (NUNCA versionar contraseñas reales):

| Uso | Usuario | Contraseña |
|---|---|---|
| Bootstrap (solo init) | `sa` | en `MSSQL_SA_PASSWORD` (.env, ignorado por Git) |
| Aplicación | `inventario_app` | en `DB_PASSWORD` / `APP_DB_PASSWORD` (.env) |
| Base de datos | — | `db_sistema_inventario` |

> Si rotas la contraseña de `inventario_app`, **actualiza también la BD**
> (`scripts/fix_sqlserver_login.sql`) y el `.env`. Si solo cambias uno de los
> dos, el lifespan hará fail-fast con error 18456 (State 8).

Verificación rápida:

```powershell
sqlcmd -S localhost -U inventario_app -P $env:DB_PASSWORD -C -d db_sistema_inventario -Q "SELECT COUNT(*) AS tablas FROM sys.tables;"
```

Debe devolver un número cercano a 30 tablas.

### Opción B: Docker Compose (levanta SQL Server + BD + API)

```powershell
$env:MSSQL_SA_PASSWORD = "12345"
$env:APP_DB_PASSWORD = "InventarioApp!2026"
$env:SECRET_KEY = "claveLargaYAleatoriaDeAlMenos32Caracteres2026"

docker compose up --build
```

El servicio `db-init` crea la base y espera a `sqlserver`; después arranca `api`
en `http://localhost:8000`. Para ver logs:

```powershell
docker compose logs -f api
```

---

## 5. Arrancar la API (sin Docker)

```powershell
uvicorn run:app --reload --host 0.0.0.0 --port 8000
```

> **Importantísimo:** ejecutar siempre `run:app`, nunca `python main.py`.
> `run.py` crea el paquete sintético `inventario` que hace funcionar los imports relativos.

Respuestas esperadas:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
# {"status":"ok","sql_server":true}

Invoke-RestMethod http://127.0.0.1:8000/health/ready
# {"status":"ready","database":true}
```

Documentación Swagger: <http://127.0.0.1:8000/docs>  
Métricas Prometheus: <http://127.0.0.1:8000/metrics>

---

## 6. Probar el flujo de autenticación

### Registro

```powershell
$reg = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/auth/register" `
  -ContentType "application/json" `
  -Body '{"nombre":"Admin","email":"admin@ejemplo.com","password":"Password123!"}'

$token = $reg.access_token
$refresh = $reg.refresh_token
$apiKey = $reg.user.api_key
$headers = @{ Authorization = "Bearer $token" }
```

### Login, refresh y logout

```powershell
$login = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/auth/login" `
  -ContentType "application/json" `
  -Body '{"email":"admin@ejemplo.com","password":"Password123!"}'

$renovado = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/auth/refresh" `
  -ContentType "application/json" `
  -Body "{`"refresh_token`":`"$refresh`"}"

Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/auth/logout" -Headers $headers
```

El access token se envía en `Authorization: Bearer <token>`. Los tokens
revocados dejan de funcionar inmediatamente (se comprueba en SQL Server).

### Validar una API Key

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/api-keys/validate" `
  -Headers @{ "X-API-KEY" = $apiKey }
```

---

## 7. Dar permisos de administrador

El registro asigna por defecto el rol `vendedor`. Para usar endpoints de
administración (`/api/v1/admin/logs`, `/api/v1/monitoring`, administración de
WebSocket):

```sql
USE [db_sistema_inventario];
GO
DECLARE @usuario_id INT = 1;  -- cambiar por el id real
INSERT INTO dbo.usuarios_roles (usuario_id, rol_id)
SELECT @usuario_id, id FROM dbo.roles WHERE nombre = N'admin';
GO
```

Después **vuelve a hacer login**: los roles viajan dentro del JWT.

---

## 8. Endpoints principales

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health`, `/health/live`, `/health/ready` | Estado de la API y de SQL Server |
| GET | `/metrics` | Métricas Prometheus |
| POST | `/api/v1/auth/register`, `/api/v1/auth/login` | Alta y login |
| POST | `/api/v1/auth/refresh`, `/api/v1/auth/logout`, `/api/v1/auth/logout-all` | Ciclo de vida del token |
| GET/POST/PATCH/DELETE | `/api/v1/productos/` | Catálogo (borrado lógico) |
| GET/POST | `/api/v1/categorias/`, `/api/v1/proveedores/` | Categorías y proveedores |
| POST | `/api/v1/ventas/` | Venta atómica (stock + total) |
| POST | `/api/v1/ventas/{id}/anular` | Anula y repone stock |
| GET/POST | `/api/v1/inventario/movimientos` | Entradas/salidas de stock |
| GET/POST | `/api/v1/inventario/pedidos` | Pedidos a proveedores |
| POST | `/api/v1/inventario/pedidos/{id}/recepcionar` | Recibe pedido y suma stock |
| GET | `/api/v1/inventario/stock-bajo`, `/api/v1/inventario/almacenes` | Alertas y almacenes |
| GET | `/api/v1/metricas/dashboard` | Dashboard real desde SQL |
| GET | `/api/v1/reportes/ventas/export`, `/api/v1/reportes/ventas/pdf` | Export CSV/PDF |
| GET | `/api/v1/admin/logs/`, `/api/v1/admin/logs/auditoria` | Logs y auditoría (admin) |
| GET | `/api/v1/monitoring/...` | Métricas de SQL Server (admin) |
| WS | `/api/v1/ws/connect/{user_id}/{channel}?token=<JWT>` | Notificaciones en tiempo real |

`/api/v1` es el prefijo canónico y único para el negocio. Las rutas antiguas
sin prefijo ya no existen (devuelven `404`). La infraestructura (`/health*`,
`/metrics`, `/docs`, `/openapi.json`) queda fuera del versionado.

---

## 9. Ejecutar pruebas

```powershell
python -m pytest -q
python -m compileall -q .
```

Requieren la base de datos creada y accesible con la `DATABASE_URL` configurada.

---

## 10. Mantenimiento

El procedimiento `dbo.usp_cleanup_maintenance` limpia logs, tokens, rates e
intentos sospechosos. Está programado en el SQL Agent como el job
`Inventario_Cleanup` (cada hora). Si el servicio Agent está apagado:

```powershell
Start-Service SQLSERVERAGENT
```

El proc también se ejecuta automáticamente al arrancar la API.

---

## 11. Problemas frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `Login failed for user 'inventario_app'` | Contraseña desalineada entre `.env` y SQL Server | Ejecutar `scripts/fix_sqlserver_login.sql` con `-v APP_DB_PASSWORD="$env:DB_PASSWORD"` como `sa` |
| `SECRET_KEY debe tener al menos 32 caracteres...` | Placeholder copiado de la plantilla | Generar una clave larga y aleatoria |
| `CORS_ORIGINS no puede ser '*' fuera de desarrollo` | `ENVIRONMENT=production` con CORS abierto | Definir orígenes HTTPS explícitos |
| `The driver 'ODBC Driver 18 for SQL Server' was not found` | Falta el driver | Instalar msodbcsql18 (ver sección 1) |
| `Address already in use :8000` | Puerto ocupado | `uvicorn run:app --port 8001` |
| `ModuleNotFoundError: No module named 'inventario'` | Se ejecutó `python main.py` | Usar `uvicorn run:app` |
| Los cambios de rol no aplican | El JWT conserva los roles del login anterior | Volver a hacer login |

---

## 12. Estructura rápida

```
run.py                  Entrypoint (uvicorn run:app)
main.py                 FastAPI, lifespan, middlewares
wiring.py               Registro centralizado de routers
core/                   Config, seguridad compartida, métricas, BD
database/               Engine, modelos ORM y scripts SQL Server
Login/, api_keys/, Roles_system/
productos/, categoria/, proveedores/, Ventas/, inventario/
reportes/, metricas/
observability_logs/     Logs SQL, alertas, WS de logs
webSocket/, monitoring/ Tiempo real y DMVs
tests/                  Pruebas de integracion, auth, JWT, idempotencia y trazabilidad
scripts/init_db.py      Creador de la base de datos
```

---

## 13. Operación y seguridad

### Rotación de claves JWT

```powershell
.\.venv\Scripts\python.exe scripts\rotate_jwt_keys.py
# reiniciar la API; el JWKS publica la clave nueva y la anterior durante la transición
.\.venv\Scripts\python.exe scripts\rotate_jwt_keys.py --prune
```

Los tokens firmados con la clave anterior siguen validando hasta ejecutar
`--prune` (hacerlo cuando haya expirado el tiempo máximo de vida de los tokens).

### Rate limiting persistente

Con `RATE_LIMIT_BACKEND=sql` los contadores se guardan en `dbo.rate_limits`
(compartidos entre workers). Si SQL falla, se usa el respaldo en memoria.

### Idempotencia de ventas y pedidos

Los `POST /api/v1/ventas/` y `/api/v1/inventario/pedidos/` aceptan la cabecera
opcional `Idempotency-Key`. Un reintento con la misma clave devuelve la respuesta
guardada (`Idempotency-Replayed: true`) sin repetir la operación. Para persistirla
en SQL Server, aplicar una vez `database/sqlserver/18_idempotency.sql`; si la
tabla no existe, se usa un almacén en memoria por proceso.

### Trazabilidad

Todas las respuestas incluyen `X-Request-ID` (se reutiliza el recibido si es
válido) y los errores RFC 7807 lo devuelven como `traceId`.

### Calidad

`.github/workflows/ci.yml` ejecuta Ruff y la suite de pruebas contra SQL Server.
Herramientas locales: `pip install -r requirements-dev.txt`.
