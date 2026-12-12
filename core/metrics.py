"""Métricas Prometheus de la API."""

from typing import Optional

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

REQUESTS = Counter(
    "api_requests_total", "Peticiones HTTP totales", ["method", "status"]
)
LATENCY = Histogram(
    "api_request_duration_seconds", "Duración de peticiones", ["method"]
)

WS_CONNECTIONS_ACTIVE = Gauge(
    "ws_connections_active", "Conexiones WebSocket activas"
)
WS_MESSAGES_SENT = Counter(
    "ws_messages_sent_total", "Mensajes WebSocket enviados", ["channel", "status"]
)
WS_EVENTS = Counter(
    "ws_events_total", "Eventos WebSocket", ["event"]
)

# Event-driven / queue
MESSAGE_QUEUE_PENDING = Gauge("message_queue_pending_count", "Mensajes pendientes en message_queue")
MESSAGE_QUEUE_PROCESSED = Counter("message_queue_processed_total", "Mensajes procesados de message_queue", ["status"])
MESSAGE_QUEUE_FAILED = Counter("message_queue_failed_total", "Mensajes fallidos de message_queue")
MESSAGE_QUEUE_OLDEST_AGE = Gauge("message_queue_oldest_age_seconds", "Edad del mensaje pendiente más antiguo")
EVENT_PROCESSING_DURATION = Histogram("event_processing_duration_seconds", "Duración de procesamiento de eventos", ["event_type"])

# Worker
WORKER_RUNS = Counter("worker_runs_total", "Ejecuciones de worker", ["worker"])
WORKER_ERRORS = Counter("worker_errors_total", "Errores de worker", ["worker"])
WORKER_BATCH_SIZE = Histogram("worker_batch_size", "Tamaño de lote procesado", ["worker"])
WORKER_LAST_SUCCESS = Gauge("worker_last_success_timestamp", "Último éxito de worker", ["worker"])

# Cache
CACHE_HITS = Counter("cache_hits_total", "Cache hits", ["cache"])
CACHE_MISSES = Counter("cache_misses_total", "Cache misses", ["cache"])
CACHE_ERRORS = Counter("cache_errors_total", "Errores de cache", ["cache"])
CACHE_LATENCY = Histogram("cache_latency_seconds", "Latencia de operaciones cache", ["cache", "op"])

# Cleanup / retención
CLEANUP_LAST_RUN = Gauge("cleanup_last_run_timestamp", "Último run de limpieza")
CLEANUP_LAST_STATUS = Gauge("cleanup_last_status", "Último estado de limpieza (1 ok, 0 fail)")
CLEANUP_LAST_STATUS_INFO = Gauge(
    "cleanup_last_status_info",
    "Estado del último cleanup como one-hot (ok|failed|skipped)",
    ["status"],
)
CLEANUP_ERROR_CODE = Gauge(
    "cleanup_error_code", "Código de error SQL Server del último cleanup (0 = sin error)"
)
CLEANUP_ROWS_DELETED = Gauge("cleanup_rows_deleted", "Filas borradas por limpieza", ["table"])
CLEANUP_DURATION = Gauge("cleanup_duration_seconds", "Duración de limpieza")
CONNECTION_METRICS_ROWS = Gauge("connection_metrics_row_count", "Filas en connection_metrics")
MESSAGE_QUEUE_ROWS = Gauge("message_queue_row_count", "Filas en message_queue")

# Dispatcher
DISPATCHER_POLLING = Counter("dispatcher_polling_runs_total", "Ciclos de polling del dispatcher", ["dispatcher"])
DISPATCHER_POLLING_DURATION = Histogram("dispatcher_polling_duration_seconds", "Duración de polling", ["dispatcher"])
DISPATCHER_DISABLED = Gauge("dispatcher_polling_disabled", "Polling deshabilitado por flag", ["dispatcher"])


def observe_request(method: str, status_code: int, duracion: float) -> None:
    REQUESTS.labels(method=method, status=str(status_code)).inc()
    LATENCY.labels(method=method).observe(duracion)


def ws_connections_set(value: int) -> None:
    WS_CONNECTIONS_ACTIVE.set(max(0, value))


def ws_message_sent(channel: str, ok: bool) -> None:
    WS_MESSAGES_SENT.labels(channel=channel, status="ok" if ok else "error").inc()


def ws_event(event: str) -> None:
    WS_EVENTS.labels(event=event).inc()


def observe_cache(cache: str, hit: bool, duration: float) -> None:
    (CACHE_HITS if hit else CACHE_MISSES).labels(cache=cache).inc()
    CACHE_LATENCY.labels(cache=cache, op="get").observe(duration)


def observe_cache_error(cache: str) -> None:
    CACHE_ERRORS.labels(cache=cache).inc()


def record_cleanup_result(
    status: str,
    error_code: Optional[str] = None,
    duration_s: float = 0.0,
    timestamp: Optional[float] = None,
) -> None:
    """Publica el resultado del cleanup de arranque para ``/metrics``.

    ``status`` es ``ok`` | ``failed`` | ``skipped``. Se expone además el código
    de error de SQL Server (p. ej. 8144) para diagnóstico.
    """
    import time as _time

    CLEANUP_LAST_RUN.set(timestamp if timestamp is not None else _time.time())
    CLEANUP_LAST_STATUS.set(1 if status == "ok" else 0)
    for label in ("ok", "failed", "skipped"):
        CLEANUP_LAST_STATUS_INFO.labels(status=label).set(1 if status == label else 0)
    try:
        CLEANUP_ERROR_CODE.set(int(error_code) if error_code else 0)
    except (TypeError, ValueError):
        CLEANUP_ERROR_CODE.set(0)
    CLEANUP_DURATION.set(max(0.0, float(duration_s)))


async def refresh_runtime_gauges() -> None:
    """Actualiza gauges de BD en best-effort (para /metrics)."""
    try:
        import sqlalchemy as sa

        from ..database.session import async_session

        async with async_session() as session:
            row = (await session.execute(sa.text(
                """
                SELECT
                    (SELECT COUNT(*) FROM dbo.message_queue) AS mq_total,
                    (SELECT COUNT(*) FROM dbo.message_queue WHERE status='pending') AS mq_pending,
                    (SELECT COUNT(*) FROM dbo.connection_metrics) AS cm_total,
                    (SELECT DATEDIFF(SECOND, MIN(created_at), SYSUTCDATETIME())
                     FROM dbo.message_queue WHERE status='pending') AS oldest_pending_sec
                """
            ))).mappings().first()
            if row:
                MESSAGE_QUEUE_ROWS.set(int(row["mq_total"] or 0))
                MESSAGE_QUEUE_PENDING.set(int(row["mq_pending"] or 0))
                CONNECTION_METRICS_ROWS.set(int(row["cm_total"] or 0))
                MESSAGE_QUEUE_OLDEST_AGE.set(max(0, int(row["oldest_pending_sec"] or 0)))

            try:
                mr = (await session.execute(sa.text(
                    """
                    SELECT TOP 1 started_at, status, details,
                           DATEDIFF(SECOND, started_at, finished_at) AS duration_sec
                    FROM dbo.maintenance_runs
                    ORDER BY id DESC
                    """
                ))).mappings().first()
                if mr:
                    CLEANUP_LAST_STATUS.set(1 if mr["status"] in ("ok", "dry_run") else 0)
                    if mr["started_at"]:
                        CLEANUP_LAST_RUN.set(mr["started_at"].timestamp())
                    if mr["duration_sec"] is not None:
                        CLEANUP_DURATION.set(max(0, int(mr["duration_sec"])))
            except Exception:
                pass
    except Exception:
        # /metrics no debe fallar por esto
        return


def prometheus_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
