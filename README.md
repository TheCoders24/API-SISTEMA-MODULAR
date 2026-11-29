# API Sistema Modular de Inventario

API REST (FastAPI) de inventario, ventas y observabilidad, con **SQL Server**
como único almacén (no hay MongoDB ni PostgreSQL).

## Arranque rápido

```powershell
pip install -r requirements-dev.txt
uvicorn run:app --reload
```

- Swagger: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>
- Métricas Prometheus: <http://127.0.0.1:8000/metrics>

`run.py` instala un paquete sintético (`inventario`) para que los imports
relativos funcionen; no ejecutar `python main.py` directamente.

Con Docker (requiere variables de entorno):

```powershell
$env:MSSQL_SA_PASSWORD = "tu-password-sa"
$env:APP_DB_PASSWORD = "password-del-login-inventario_app"
$env:SECRET_KEY = "clave-larga-y-aleatoria-de-al-menos-32-caracteres"
docker compose up --build
```

## Base de datos

Scripts T-SQL en `database/sqlserver/` (`00` a `17`) y guía completa en
[`database/sqlserver/README.md`](database/sqlserver/README.md).
Para recrear la BD desde cero:

```powershell
$env:MSSQL_SA_PASSWORD = "12345"
python scripts/init_db.py
```

## Módulos

| Módulo | Funcción |
|---|---|
| `Login/` | Registro, login, JWT, refresh/logout y revocación. |
| `api_keys/` | API Keys hasheadas con scopes. |
| `productos/`, `categoria/`, `proveedores/` | Catálogo (borrado lógico de productos). |
| `Ventas/` | Ventas atómicas, anulación y devoluciones. |
| `inventario/` | Movimientos, stock mínimo, pedidos, recepciones, almacenes, clientes. |
| `reportes/`, `metricas/` | Dashboards reales, export CSV y PDF. |
| `observability_logs/` | Logs estructurados, alertas y auditoría. |
| `webSocket/`, `monitoring/` | Notificaciones en tiempo real y DMVs ámbito-BD. |
| `Roles_system/` | RBAC por roles y scopes de API Key. |

## Seguridad

- Login de aplicación `inventario_app` (nunca `sa` desde la API).
- JWT con `iss`/`aud`/`jti`, refresh rotatorio y revocación en SQL Server.
- RBAC: los endpoints de administración exigen rol `admin`.
- Rate limit de login por IP+cuenta y bloqueo de IPs sospechosas.
- Secretos configurados por entorno; ver `.env.example`.

## Calidad

```powershell
python -m compileall -q .
python -m pytest -q
ruff check .
mypy .
```

CI (`.github/workflows/ci.yml`) ejecuta compileall y pytest con cobertura
mínima del 40% (bloqueante). `ruff`, `mypy` y `alembic check` son informativos:
el esquema base es propiedad de los scripts T-SQL y Alembic solo versiona
cambios futuros.

## Estado

Plan de mejoras ejecutado en oleadas: seguridad, arquitectura, observabilidad,
tests/DevOps, operación de inventario, comercialización y escala. Los commits
están en la rama `main`.
