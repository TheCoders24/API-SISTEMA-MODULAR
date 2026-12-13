# Migración al prefijo canónico `/api/v1`

Desde este cambio **todo el negocio** vive bajo `/api/v1`. Las rutas antiguas
sin prefijo se eliminaron y responden `404`.

## Base URLs

| Uso | URL |
|---|---|
| API REST | `https://<host>/api/v1` |
| WebSocket de negocio | `wss://<host>/api/v1/ws/connect/{user_id}/{channel}` |
| Observabilidad WS | `wss://<host>/api/v1/ws/logs`, `wss://<host>/api/v1/ws/dashboard` |
| WebSocket HTTP admin | `https://<host>/api/v1/websocket/*` |
| Seguridad | `https://<host>/api/v1/seguridad/*` |
| Infra (sin versión) | `/health`, `/health/live`, `/health/ready`, `/metrics`, `/docs`, `/openapi.json` |

## Tabla de migración

| Ruta vieja | Ruta nueva |
|---|---|
| `/auth/*` | `/api/v1/auth/*` |
| `/productos/*` | `/api/v1/productos/*` |
| `/categorias/*` | `/api/v1/categorias/*` |
| `/proveedores/*` | `/api/v1/proveedores/*` |
| `/ventas/*` | `/api/v1/ventas/*` |
| `/metricas/*` | `/api/v1/metricas/*` |
| `/inventario/*` | `/api/v1/inventario/*` |
| `/dashboard`, `/realtime`, `/historico`, `/resumen`, `/kpis`, `/alertas/*`, `/reportes/ventas/*` | `/api/v1/...` |
| `/reportes/*` | `/api/v1/reportes/*` |
| `/admin/logs/*` | `/api/v1/admin/logs/*` |
| `/api-keys/*` | `/api/v1/api-keys/*` |
| `/seguridad/*` | `/api/v1/seguridad/*` |
| `/websocket/*` | `/api/v1/websocket/*` |
| `/connect/{user_id}/{channel}` | `/api/v1/ws/connect/{user_id}/{channel}` |
| `/ws/*` | `/api/v1/ws/*` |
| `/monitoring/*` | `/api/v1/monitoring/*` |
| `/v2/test/hello` | Eliminado (era un demo) |

## Notas para frontend y móvil

- Centralizar `API_BASE_URL = "https://<host>/api/v1"` y
  `WS_BASE_URL = "wss://<host>/api/v1/ws/connect"`.
- No hardcodear rutas relativas a la raíz; todas cuelgan de `/api/v1`.
- Regenerar clientes/Postman desde `GET /openapi.json`.

## Notas para DevOps

- Los health checks (`/health*`), el scrape de Prometheus (`/metrics`) y
  `/docs` **no cambian**.
- Si hay proxy/gateway, enrutar `/api/v1/*` hacia la API y mantener `/health`,
  `/metrics`, `/docs` y `/openapi.json` en la raíz.
- Las rutas antiguas devuelven `404`: no hay ventana de redirección.
